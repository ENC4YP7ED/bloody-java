#!/usr/bin/env python3
"""Check sealed JDK contents. --direct also compares Linux direct reads."""
import argparse
import hashlib
import mmap
import os
from pathlib import Path
import re
import zipfile

from verify import ROOT, VERSIONS, require


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def direct_digest(path, buffer):
    # The kernel requires aligned buffers and offsets for direct I/O. Use a
    # page-aligned mapping and allow a short read only at EOF. Never accept a
    # cached read as independent evidence when --direct was requested.
    fd = os.open(path, os.O_RDONLY | os.O_DIRECT | os.O_NOFOLLOW)
    try:
        size = os.fstat(fd).st_size
        checksum = hashlib.sha256()
        offset = 0
        while offset < size:
            n = os.preadv(fd, [buffer], offset)
            require(n == min(size - offset, len(buffer)), f"Short read of {path} at {offset}")
            checksum.update(memoryview(buffer)[:n])
            offset += n
        return checksum.hexdigest()
    finally:
        os.close(fd)


def inventory(root):
    files = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            require(not path.readlink().is_absolute() and path.resolve(strict=True).is_relative_to(root),
                    f"External runtime dependency: {path}")
        elif path.is_file():
            files.add(str(path.relative_to(root)))
        else:
            require(path.is_dir(), f"Unexpected special file: {path}")
    return files


def archives(root, files):
    count = 0
    for name in sorted(files):
        if not name.endswith((".jar", ".jmod", ".zip", "/ct.sym")):
            continue
        with zipfile.ZipFile(root / name) as archive:
            damaged = archive.testzip()
            require(damaged is None, f"Bad archive entry in {name}: {damaged}")
        count += 1
    return count


def verify_files(root, buffer=None):
    root = root.resolve(strict=True)
    names = inventory(root)
    manifest = root / "bloody.sha256"
    expected = {}
    for entry in manifest.read_text().splitlines():
        checksum, delim, name = entry.partition("  ")
        require(delim and re.fullmatch("[0-9a-f]{64}", checksum) and name not in expected,
                f"Invalid checksum entry in {manifest}")
        expected[name] = checksum
    actual = names - {manifest.name}
    require(expected and actual == expected.keys(),
            f"Missing or unexpected files in {root}: {sorted(actual ^ expected.keys())[:5]}")
    for name, checksum in expected.items():
        path = root / name
        require(digest(path) == checksum, f"Content mismatch: {path}")
        if buffer is not None:
            require(direct_digest(path, buffer) == checksum, f"Direct read mismatch: {path}")
    if buffer is not None:
        require(direct_digest(manifest, buffer) == digest(manifest), "Checksum manifest read mismatch")
    count = archives(root, names)
    print(f"PASS {root.name}  {len(actual)} files  {count} ZIP/JAR/module archives"
          + ("  cached and direct reads agree" if buffer is not None else ""), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "dist")
    parser.add_argument("--direct", action="store_true")
    parser.add_argument("versions", nargs="*", type=int)
    args = parser.parse_args()
    if any(v not in VERSIONS for v in args.versions):
        parser.error("Choose 8, 11, 16, 21 or 25")
    with mmap.mmap(-1, 1024 * 1024) as buf:
        for version in args.versions or VERSIONS:
            verify_files(args.root / f"jdk-{version}", buf if args.direct else None)
