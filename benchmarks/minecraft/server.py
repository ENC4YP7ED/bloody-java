"""Run one Mojang dedicated server at a time in a private Linux namespace."""
import os
from pathlib import Path
import re
import selectors
import subprocess
import time

from workload import settings, write, PACKS, SPRINT

MODES = {
    "stock": [],
    "serial": ["-XX:+UseSerialGC", "-XX:-UseTLAB"],
    "bloody": [],
}


def verify_eula(eula):
    if not re.search(r"^eula\s*=\s*true\s*$", eula.read_text(), re.M | re.I):
        raise ValueError("An existing accepted Minecraft EULA file is required")


def sandbox(home, jar, eula, probe, run, mode, cpus, diagnostics=False):
    verify_eula(eula)
    command = ["taskset", "-c", ",".join(map(str, cpus)), "bwrap",
               "--die-with-parent", "--unshare-net", "--unshare-pid", "--unshare-ipc",
               "--unshare-uts", "--hostname", "localhost"]
    for entry in ["/usr", "/lib", "/lib64", "/sys/devices/system/cpu", "/etc/ld.so.cache",
                  "/etc/hosts", "/etc/nsswitch.conf", "/etc/localtime", "/etc/ssl/certs"]:
        if Path(entry).exists():
            command.extend(["--ro-bind", entry, entry])
    command += ["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                "--ro-bind", str(home.resolve()), "/jdk", "--ro-bind", str(jar.resolve()), "/server.jar",
                "--ro-bind", str(probe.resolve()), "/probe.jar", "--bind", str(run.resolve()), "/game",
                "--ro-bind", str(eula.resolve()), "/game/eula.txt", "--chdir", "/game",
                "--clearenv", "--setenv", "PATH", "/jdk/bin:/usr/bin", "--setenv", "HOME", "/tmp",
                "--setenv", "LANG", "C.UTF-8", "--setenv", "TZ", "UTC"]
    if diagnostics:
        if mode != "bloody":
            raise ValueError("Only a separate Bloody Java proof run can enable counters")
        command += ["--setenv", "BLOODY_JAVA_STATS", "1"]
    command += ["/jdk/bin/java", "-Xms1G", "-Xmx2G", "-XX:ActiveProcessorCount=" + str(len(cpus)),
                "-Djava.awt.headless=true", "-Dfile.encoding=UTF-8", "-Duser.language=en",
                "-Duser.country=US", "-Dlog4j2.formatMsgNoLookups=true",
                "-Dio.netty.eventLoopThreads=4", *MODES[mode], "-javaagent:/probe.jar",
                "-jar", "/server.jar", "nogui"]
    return command


class Server:
    def __init__(self, path, command, observe=None):
        self.log = (path / "console.log").open("xb")
        self.before = time.monotonic_ns()
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, bufsize=0, cwd=path)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        self.buffer = b""
        self.last = []
        self.sprint_reported = False
        self.observe = observe
        self.next_sample = self.before

    def send(self, line):
        self.process.stdin.write((line + "\n").encode())

    def wait(self, marker, seconds, loading=False):
        end = time.monotonic() + seconds
        while True:
            now = time.monotonic_ns()
            if self.observe and now >= self.next_sample:
                self.observe(now - self.before)
                self.next_sample = now + 1_000_000_000
            while b"\n" in self.buffer:
                raw, self.buffer = self.buffer.split(b"\n", 1)
                line = raw.decode("utf-8", "replace")
                self.last = (self.last + [line])[-8:]
                if "Sprint completed with" in line:
                    self.sprint_reported = True
                if "TickProbe failed:" in line or ("BJ_BAD_" in line and not loading):
                    raise RuntimeError(line)
                if marker and re.search(marker, line):
                    return time.monotonic_ns()
            wait = end - time.monotonic()
            if wait <= 0:
                raise TimeoutError(f"Timeout waiting for {marker!r}: " + "\n".join(self.last))
            if self.observe:
                wait = min(wait, max(0, (self.next_sample - time.monotonic_ns()) / 1e9))
            if not self.selector.select(wait):
                continue
            raw = os.read(self.process.stdout.fileno(), 65536)
            if not raw:
                code = self.process.wait(timeout=10)
                if marker or code != 0:
                    raise RuntimeError(f"Server exit {code} while awaiting {marker!r}: " + "\n".join(self.last))
                return time.monotonic_ns()
            self.log.write(raw)
            self.log.flush()
            if self.log.tell() > 8 * 2**20:
                raise RuntimeError("Server log size limit reached")
            self.buffer += raw

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=15)
        self.process.stdin.close()
        self.process.stdout.close()
        self.selector.close()
        self.log.close()


def execute(run, home, jar, eula, probe, version, mode, cpus, prepare=False, diagnostics=False,
            observe=None):
    if prepare:
        write(run / "world", version)
    settings(run / "server.properties", version)
    command = sandbox(home, jar, eula, probe, run, mode, cpus, diagnostics)
    server = Server(run, command, observe)
    times = {"spawn": server.before}
    try:
        times["ready"] = server.wait(r"Done \([0-9.]+s\)!", 240)
        if prepare:
            server.send("function bj:prepare")
            server.wait("BJ_PREPARED", 15)
            time.sleep(3)
            server.send("function bj:spawn")
            server.wait("BJ_SPAWNED", 25)
            server.send("save-all flush")
            server.wait(r"Saved the game|Saved the world", 60)
        else:
            # 26.4 can report Done before the chunk entity sections are loaded.
            # Poll the actual saved population, without moving the startup marker.
            deadline = time.monotonic() + 30
            while True:
                server.send("function bj:count")
                loaded = server.wait("BJ_SPAWNED|BJ_BAD_ENTITY_COUNT", 10, loading=True)
                if "BJ_SPAWNED" in server.last[-1]:
                    times["populated"] = loaded
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("The saved entities never finished loading")
                time.sleep(0.25)
            for phase in ["warm", "measure"]:
                server.send("function bj:" + phase)
                times[phase + "_start"] = server.wait("BJ_" + phase.upper() + "_BEGIN", 20)
                times[phase + "_end"] = server.wait("BJ_" + phase.upper() + "_PASS", 150)
                server.wait("BJ_END", 15)
            if isinstance(PACKS[version], list):
                # Write both commands together, after the 20 Hz sample. The
                # tick command needs console permissions on vanilla servers.
                server.send(f"function bj:sprint\ntick sprint {SPRINT}")
                times["sprint_start"] = server.wait("BJ_SPRINT_BEGIN", 15)
                times["sprint_end"] = server.wait("BJ_SPRINT_PASS", 120)
                server.wait("BJ_END", 15)
                if not server.sprint_reported:
                    server.wait("Sprint completed with", 15)
        server.send("stop")
        times["stopped"] = server.wait(None, 90)
    finally:
        server.close()
    return times
