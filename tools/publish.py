#!/usr/bin/env python3
"""Verify a relocated JDK in private staging, then publish by directory rename."""
from argparse import ArgumentParser
import json
from pathlib import Path
import shutil
import tempfile

import verify
import integrity
from integrate import PINS


def publish(version, image, dest):
    dest = dest.resolve()
    target = dest / f"jdk-{version}"
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Will not replace {target}. Choose a new output directory.")
    dest.mkdir(parents=True, exist_ok=True)
    total_bytes = sum(p.stat().st_size for p in image.rglob("*") if p.is_file())
    if total_bytes > 768 * 2**20:
        raise RuntimeError(f"Unexpected JDK size: {total_bytes} bytes")
    with tempfile.TemporaryDirectory(dir=dest, prefix=f".jdk-{version}-") as tmp:
        staged = Path(tmp) / "image"
        shutil.copytree(image, staged, symlinks=True)
        files = integrity.inventory(staged)
        if files != integrity.inventory(image.resolve()):
            raise RuntimeError("The copy changed the runtime file inventory")
        for name in sorted(files):
            if integrity.digest(image / name) != integrity.digest(staged / name):
                raise RuntimeError(f"Copy mismatch: {name}")
        integrity.archives(staged, files)
        receipt = verify.verify(version, staged, Path(tmp))
        receipt["openjdk_commit"] = PINS[version]
        receipt["blood_release"] = "0.0.23"
        (staged / "bloody.version").write_text(str(version) + "\n")
        (staged / "bloody.json").write_text(json.dumps(receipt, indent=2) + "\n")
        hashes = []
        for f in sorted(staged.rglob("*")):
            if f.is_file() and not f.is_symlink():
                hashes.append(f"{integrity.digest(f)}  {f.relative_to(staged)}\n")
        (staged / "bloody.sha256").write_text("".join(hashes))
        staged.rename(target)
    print(f"Verified and published {target}: {len(hashes)} files, "
          f"{receipt['native_binaries']} native binaries, {receipt['verified']['collections']} collections")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("version", type=int, choices=PINS)
    parser.add_argument("image", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    publish(args.version, args.image, args.dest)
