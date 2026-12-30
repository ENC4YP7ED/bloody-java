#!/usr/bin/env python3
"""Compare direct libc calls in the shipped x86-64 code with the host objects."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from integrity import digest
from verify import ROOT, VERSIONS, require

WRAPPED = (ROOT / "native/wrap.txt").read_text().split()
# The two string functions are implemented locally via Blood's malloc wrapper.
PRIMITIVES = set(WRAPPED) - {"strdup", "strndup"}
NAMES = b"|".join(re.escape(s.encode()) for s in WRAPPED)
TARGET = re.compile(rb"^\s*([0-9a-f]+):\s+(\w+)\s+.*<(" + NAMES + rb")@(?:plt|GLIBC_[^>]+)>")
RELOCATION = re.compile(rb"^([0-9a-f]+)\s+R_X86_64_PLT32\s+__real_(\w+)-0x0*4$", re.M)
ENV = dict(os.environ, LC_ALL="C")


def layout(sites, path):
    sites.sort()
    require(len(sites) == len(PRIMITIVES) and {name for _, name in sites} == PRIMITIVES,
            f"Missing or extra direct libc references in {path}: {sites}")
    return {name: address - sites[0][0] for address, name in sites}


def adapter(path):
    # Each PLT32 relocation points one byte beyond the call/jump opcode.
    # Comparing relative positions removes both that byte and the link base.
    data = subprocess.check_output(["objdump", "-r", "-j", ".text", path], env=ENV)
    sites = [(int(off, 16), name.decode()) for off, name in RELOCATION.findall(data)]
    return {"sha256": digest(path), "relative_offsets": layout(sites, path)}


def check_component(path, expected):
    # Stream the disassembly. A complete libjvm listing can be hundreds of MiB.
    sites = []
    with subprocess.Popen(["objdump", "-d", "-j", ".text", "--no-show-raw-insn", path],
                          env=ENV, stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            if b"@" not in line:
                continue
            match = TARGET.search(line)
            if match:
                require(match[2] in (b"call", b"callq", b"jmp", b"jmpq"),
                        f"Unexpected libc reference in {path}: {line}")
                sites.append((int(match[1], 16), match[3].decode()))
        require(proc.wait() == 0, f"Could not inspect {path}")
    require(layout(sites, path) == expected, f"Call sites differ from the host adapter in {path}")
    versions = subprocess.check_output(["readelf", "-WV", path], env=ENV)
    symbols = re.findall(rb"Name: GLIBC_(\d+(?:\.\d+)+)\s", versions)
    require(symbols, f"Missing glibc version records in {path}")
    return max(tuple(map(int, v.split(b"."))) for v in symbols)


def audit(home, objects):
    glibc = {}
    jvms = []
    for path in sorted(home.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            if stream.read(4) != b"\x7fELF":
                continue
        vm = path.name == "libjvm.so"
        if vm:
            jvms.append(path)
        obj = objects["bloody.o" if vm else "component.o"]
        glibc[path] = check_component(path, obj["relative_offsets"])
    require(len(glibc) > 1 and len(jvms) == 1, f"Unexpected VM inventory in {home}")
    highest = max(glibc.values())
    return {"native_binaries": len(glibc), "max_glibc_symbol": ".".join(map(str, highest)),
            "libjvm_max_glibc_symbol": ".".join(map(str, glibc[jvms[0]])),
            "binaries_with_max_glibc_symbol": [str(p.relative_to(home))
                                               for p in glibc if glibc[p] == highest],
            "libjvm_sha256": digest(jvms[0]), "manifest_sha256": digest(home / "bloody.sha256")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("objects", type=Path, help="Output directory from tools/native.sh")
    parser.add_argument("versions", nargs="*", type=int)
    parser.add_argument("--root", type=Path, default=ROOT / "dist")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    versions = args.versions or VERSIONS
    if len(set(versions)) != len(versions) or any(v not in VERSIONS for v in versions):
        parser.error("Choose distinct releases from 8, 11, 16, 21 and 25")
    objects = {name: adapter(args.objects / name) for name in ("bloody.o", "component.o")}
    results = {}
    for v in versions:
        record = audit(args.root / f"jdk-{v}", objects)
        results[v] = record
        print(f"PASS JDK {v}  {record['native_binaries']} binaries  "
              f"{len(PRIMITIVES)} direct libc calls each  "
              f"VM GLIBC_{record['libjvm_max_glibc_symbol']}  JDK GLIBC_{record['max_glibc_symbol']}",
              flush=True)
    if args.report:
        args.report.write_text(json.dumps({"objects": objects, "images": results}, indent=2) + "\n")
