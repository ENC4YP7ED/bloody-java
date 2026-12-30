#!/usr/bin/env python3
"""Build a freestanding ELF object containing the Blood C callbacks only."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# This ABI is scalar-only. No opaque Blood structs or C++ object layouts cross it.
SIGNATURE = re.compile(
    r'@c_fn\("(bj_[a-z_]+)", signal_safe: true\)\s+'
    r'pub fn (\w+)\(([^()]*)\) -> u64 needs \{ Host \} \{')
HOST = {"bj_host_" + name for name in (
    "load", "publish", "store", "visit", "move", "zero", "stat", "native", "pages", "nomem"
)}


def run(*cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def output(*cmd):
    return subprocess.check_output(cmd, text=True)


def build(out, blood):
    identity = output(blood, "--version").strip()
    if not identity.startswith("blood 0.0.28 "):
        sys.exit(f"Blood 0.0.28 required, got {identity!r}")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kernel-", dir=out) as name:
        tmp = Path(name)
        project = tmp / "package"
        shutil.copytree(ROOT / "blood", project)
        callbacks = {}
        roots = ["namespace bloody"]
        for path in sorted((project / "src").glob("*.blood")):
            source = path.read_text()
            matches = SIGNATURE.findall(source)
            if len(matches) != source.count("@c_fn("):
                sys.exit("Unrecognized callback declaration in " + str(path))
            for symbol, function, params in matches:
                names = [p.split(":")[0] for p in params.split(", ")] if params else []
                if symbol in callbacks or params != ", ".join(n + ": u64" for n in names):
                    sys.exit("Invalid or duplicate callback " + symbol)
                callbacks[symbol] = len(names)
                # Retain @c_fn bodies in a staticlib and obtain compiler-checked
                # declarations. Only their signal_safe entry points are linked.
                roots.append(f'@export("bj_check_{symbol}")\n'
                             f'pub fn check_{function}({params}) -> u64 needs {{ Host }} {{\n'
                             f'    {function}({", ".join(names)})\n}}')
        if not callbacks:
            sys.exit("Missing Blood callbacks")
        (project / "src" / "abi.blood").write_text("\n\n".join(roots) + "\n")
        archive = tmp / "kernel.a"
        header = tmp / "abi.h"
        run(blood, "--db", tmp / "db", "build", "bloody", "--release", "--emit", "staticlib",
            "--rt-prefix", "bjrt", "--emit-header", header, "-o", archive, cwd=project)
        declarations = []
        for symbol, arity in callbacks.items():
            found = re.findall(r"^extern uint64_t bj_check_" + symbol + r"\(([^()]*)\);$",
                               header.read_text(), re.M)
            if len(found) != 1 or (arity == 0 and found[0] != "void") or (
                arity and (len(found[0].split(",")) != arity or any(
                    not re.fullmatch(r"uint64_t \w+", p.strip()) for p in found[0].split(",")))):
                sys.exit(f"Unexpected C ABI for {symbol}: {found}")
            declarations.append(f"uint64_t {symbol}({found[0]});")
        # A normal @export enters the trap firewall and uses TLS. The JVM can
        # allocate before thread registration and during teardown. Retain the
        # compiler's actual C callbacks with section GC, never rewrite machine code.
        if output("ar", "t", archive).splitlines() != ["prelink.o"]:
            sys.exit("Unexpected Blood archive layout")
        with (tmp / "all.o").open("wb") as stream:
            run("ar", "p", archive, "prelink.o", stdout=stream)
        run("objcopy", *["--globalize-symbol=" + s for s in callbacks], tmp / "all.o", tmp / "rooted.o")
        run("ld", "-r", "--gc-sections", *["--undefined=" + s for s in callbacks],
            tmp / "rooted.o", "-o", tmp / "reachable.o")
        obj = tmp / "kernel.o"
        run("objcopy", "--strip-unneeded", tmp / "reachable.o", obj)
        undefined = {l.split()[-1] for l in output("nm", "-u", obj).splitlines()}
        defined = {l.split()[-1] for l in output("nm", "-g", "--defined-only", obj).splitlines()}
        if defined != set(callbacks) or undefined != HOST:
            sys.exit(f"Kernel ABI mismatch: definitions {defined ^ set(callbacks)}, imports {undefined ^ HOST}")
        if re.search(r"\.tdata|\.tbss|\.init_array|\.fini_array", output("readelf", "-SW", obj)):
            sys.exit("Unexpected TLS or dynamic initialization in allocator")
        (tmp / "bloody_abi.h").write_text(
            "// Generated from Blood's checked C ABI.\n#ifndef BLOODY_ABI_H\n#define BLOODY_ABI_H\n"
            '#include <stdint.h>\nextern "C" {\n' + "\n".join(declarations) + "\n}\n#endif\n")
        for filename in ("bloody_abi.h", "kernel.o"):
            os.replace(tmp / filename, out / filename)
        print(f"{identity}, verified {len(defined)} callbacks and {len(undefined)} host imports")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--blood", default=os.environ.get("BLOOD", "blood"))
    args = parser.parse_args()
    build(args.out.resolve(), args.blood)
