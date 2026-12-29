#!/usr/bin/env python3
"""Run one foreground build at low priority, supervised as one process group."""
import argparse
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time


def sensors():
    for path in Path("/sys/class/hwmon").glob("*/temp*_label"):
        if path.read_text().strip().startswith(("Package id", "Tctl", "Tdie")):
            yield path.with_name(path.name.replace("_label", "_input"))


def pause_at(inputs):
    # A package can report a recommended maximum well below its emergency
    # shutdown temperature. Treat it as a ceiling for our own build jobs.
    limit = 86
    for path in inputs:
        maximum = path.with_name(path.name.removesuffix("_input") + "_max")
        if maximum.is_file():
            value = int(maximum.read_text())
            if value > 0:
                limit = min(limit, value / 1000)
    return limit


def supervise(command, volume, reserve, timeout, sensors):
    def temperature():
        return max((int(p.read_text()) / 1000 for p in sensors), default=0)

    def stop(signum, frame):
        raise SystemExit(128 + signum)

    def check():
        if time.monotonic() - started > timeout:
            raise TimeoutError("build time limit")
        if shutil.disk_usage(volume).free < reserve * 2**30:
            raise RuntimeError(f"less than {reserve} GiB free on the build volume")

    def send(signum):
        try:
            os.killpg(proc.pid, signum)
        except ProcessLookupError:
            pass

    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, stop)
    started = time.monotonic()
    ceiling = pause_at(sensors)
    check()
    while temperature() >= ceiling - 2:
        time.sleep(2)
        check()
    proc = subprocess.Popen(["nice", "-n", "19", *command], start_new_session=True)
    paused = False
    last = -60
    peak = 0.0
    try:
        while proc.poll() is None:
            check()
            value = temperature()
            peak = max(value, peak)
            elapsed = time.monotonic() - started
            if value >= ceiling and not paused:
                send(signal.SIGSTOP)
                paused = True
            if value < ceiling - 10 and paused:
                send(signal.SIGCONT)
                paused = False
            if elapsed - last >= 60:
                last = elapsed
                print(f"[build] {elapsed:.0f}s  package {value:g} C  peak {peak:g} C  "
                      f"pause at {ceiling:g} C  paused={paused}",
                      file=sys.stderr, flush=True)
            time.sleep(0.5)
    finally:
        if proc.poll() is None:
            # SIGTERM from the calling terminal must not strand a stopped
            # compiler, its children or the javac server in a separate session.
            for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                signal.signal(sig, signal.SIG_IGN)
            send(signal.SIGCONT)
            send(signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                send(signal.SIGKILL)
                proc.wait()
            send(signal.SIGKILL)
    return proc.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--volume", type=Path, default=Path.cwd())
    parser.add_argument("--reserve-gib", type=int, default=10)
    parser.add_argument("--timeout", type=int, default=10800)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    monitored = list(sensors())
    if not monitored:
        print("No package temperature sensor found", file=sys.stderr)
        if os.uname().nodename == "moon":
            sys.exit("A package sensor is required on moon")
    if not args.command:
        parser.error("Pass the build command")
    sys.exit(supervise(args.command, args.volume, args.reserve_gib, args.timeout, monitored))
