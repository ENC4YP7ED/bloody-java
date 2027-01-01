#!/usr/bin/env python3
"""Fetch the pinned stock JDKs and original server binaries for a local comparison."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap
from server import verify_eula
from workload import PACKS


def download(url, output, size, digest):
    subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https",
                    "--max-filesize", str(size), "--fail", "--silent", "--show-error",
                    "--location", "--retry", "2", "--max-time", "600", url, "-o", output],
                   check=True)
    with output.open("rb") as f:
        if output.stat().st_size != size or hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise RuntimeError(f"Bad digest or size: {output.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eula", required=True, type=Path,
                        help="Previously accepted Minecraft EULA file. This tool cannot accept it.")
    parser.add_argument("--work", required=True, type=Path, help="New directory for tools and trials")
    args = parser.parse_args()
    verify_eula(args.eula)
    folder = args.work.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    if shutil.disk_usage(folder).free < 8 * 2**30:
        sys.exit("Need 8 GiB available")
    servers = folder / "servers"
    servers.mkdir()
    pins = json.loads(Path(__file__).with_name("servers.json").read_text())
    for version in PACKS:
        item = pins[version]
        url = f"https://piston-data.mojang.com/v1/objects/{item['sha1']}/server.jar"
        download(url, servers / (version + ".jar"), item["size"], item["sha256"])
        print("Verified Minecraft", version, flush=True)
    stock = folder / "stock"
    stock.mkdir()
    for major in [8, 11, 16, 21, 25]:
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            directory = bootstrap.unpack(str(major), Path(tmp))
            javac, = directory.glob("*/bin/javac")
            javac.parent.parent.rename(stock / f"jdk-{major}")
        print("Verified stock JDK", major, flush=True)


if __name__ == "__main__":
    main()
