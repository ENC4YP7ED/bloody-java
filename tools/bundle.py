#!/usr/bin/env python3
"""Package a clean source revision and all five verified JDKs for Linux x86-64."""
import argparse
import gzip
import json
import mmap
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile

import integrity
from report import image_identity
from verify import ROOT, VERSIONS, require

NAME = "bloody-java-0.2.0"
KIT = NAME + "-linux-x86_64.tar.gz"
SOURCE = NAME + "-source.tar.gz"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def metadata(info):
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    # A private checkout can have a restrictive umask. Distribute readable
    # files and runnable launchers, retaining read-only files in the JDKs.
    if info.isdir():
        info.mode = 0o755
    elif info.isfile() or info.islnk():
        info.mode = 0o444 | (info.mode & 0o200) | (0o111 if info.mode & 0o100 else 0)
    return info


def package(home, destination, direct, checks=None):
    home = home.resolve(strict=True)
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    moon = platform.node() == "moon"
    if moon:
        device = Path("/mnt/data-sdb/home-x").stat().st_dev
        require(device != Path("/").stat().st_dev and destination.stat().st_dev == device,
                "Use the mounted sdb data drive")
    require(shutil.disk_usage(destination).free >= (110 if moon else 4) * 2**30,
            "Insufficient package space")
    for filename in (KIT, SOURCE, "SHA256SUMS"):
        output = destination / filename
        if output.exists() or output.is_symlink():
            raise FileExistsError(f"Choose an empty package directory. Already present: {output}")
    run("git", "diff", "--quiet", "HEAD", cwd=ROOT)
    receipts = {}
    if checks is not None:
        records = json.loads(checks.read_text())
        receipts = {record["version"]: record for record in records}
        require(len(records) == len(VERSIONS) and set(receipts) == set(VERSIONS),
                "Check report must cover each release exactly once")
    files = [os.fsdecode(name) for name in subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=ROOT).split(b"\0") if name]
    require("README.md" in files and "bloody-java" in files, "Incomplete source checkout")
    for name in files:
        p = ROOT / name
        require(p.is_file() and not p.is_symlink() and p.stat().st_size < 8 * 2**20,
                f"Unexpected source entry: {name}")
    env = os.environ.copy()
    for key in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "JDK_ALTERNATE_VM",
                "BLOODY_JAVA_STATS", "BLOODY_JAVA_COMPONENTS", "CLASSPATH"):
        env.pop(key, None)
    env["BLOODY_JAVA_ROOT"] = str(home)
    with tempfile.TemporaryDirectory(dir=destination, prefix=".bundle-") as work:
        stage = Path(work)
        with mmap.mmap(-1, 1024 * 1024) as buffer:
            for v in VERSIONS:
                image = home / f"jdk-{v}"
                require(not image.is_symlink() and image.is_dir(), f"Missing image: {image}")
                size = sum(p.stat().st_size for p in image.rglob("*") if p.is_file())
                require(size <= 768 * 2**20, f"Unexpected image size: {image}")
                integrity.verify_files(image, buffer if direct else None)
                image_identity(image, v, receipts.get(v))

            run("git", "archive", "--prefix=bloody-java/", "--format=tar.gz",
                "-o", stage / SOURCE, "HEAD", cwd=ROOT)
            tools = home / "jdk-8/bin"
            demo = stage / "MemoryTour.jar"
            run(tools / "javac", "-J-XX:ActiveProcessorCount=2", "-proc:none", "-d", stage,
                ROOT / "examples/MemoryTour.java", cwd=stage, env=env)
            run(tools / "jar", "-J-XX:ActiveProcessorCount=2", "cfe", demo, "MemoryTour",
                "MemoryTour.class", cwd=stage, env=env)
            entries = {name: ROOT / name for name in files}
            entries["examples/MemoryTour.jar"] = demo
            seals = {f"dist/jdk-{v}/bloody.sha256": home / f"jdk-{v}/bloody.sha256"
                     for v in VERSIONS}
            (stage / "SHA256SUMS").write_text("".join(
                f"{integrity.digest(path)}  {name}\n" for name, path in sorted((entries | seals).items())))
            entries["SHA256SUMS"] = stage / "SHA256SUMS"
            with (stage / KIT).open("xb") as raw, gzip.GzipFile(
                    filename="", mode="wb", fileobj=raw, compresslevel=1, mtime=0) as compressed:
                with tarfile.open(fileobj=compressed, mode="w|") as archive:
                    for name, path in sorted(entries.items()):
                        archive.add(path, "bloody-java/" + name, recursive=False, filter=metadata)
                    for v in VERSIONS:
                        archive.add(home / f"jdk-{v}", f"bloody-java/dist/jdk-{v}", filter=metadata)
            checksums = []
            for name in (SOURCE, KIT):
                path = stage / name
                require(path.stat().st_size < 2 * 2**30, f"Package exceeds size limit: {name}")
                checksum = integrity.digest(path)
                if direct:
                    require(integrity.direct_digest(path, buffer) == checksum,
                            f"Package disk checksum mismatch: {name}")
                checksums.append(f"{checksum}  {name}\n")
            (stage / "SHA256SUMS").write_text("".join(checksums))
            # Hard links fail on existing destinations. Staging is on the
            # same volume and removed automatically after the three links.
            for name in (SOURCE, KIT, "SHA256SUMS"):
                os.link(stage / name, destination / name)
                print(f"{destination / name}  {(destination / name).stat().st_size} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--direct", action="store_true")
    parser.add_argument("--checks", type=Path, help="Require a matching complete ./check report")
    args = parser.parse_args()
    package(args.root, args.output, args.direct, args.checks)
