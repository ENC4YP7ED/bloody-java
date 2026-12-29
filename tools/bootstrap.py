"""Obtain optional pinned build tools in private scratch, without installing them."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
PINS = {key: (int(size), digest, url) for line in (ROOT / "toolchains.lock").read_text().splitlines()
        if line and not line.startswith("#") for key, size, digest, url in [line.split()]}


def unpack(name, work):
    size, digest, url = PINS[name]
    archive = work / f"{name}.tar.gz"
    subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                    "--proto", "=https", "--proto-redir", "=https", "--retry", "2",
                    "--max-time", "600", "--max-filesize", str(size), url,
                    "-o", archive], check=True)
    with archive.open("rb") as f:
        if archive.stat().st_size != size or hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise RuntimeError(f"Unverified archive for {name}")
    dest = work / name
    dest.mkdir()
    with tarfile.open(archive, mode="r:gz") as tar:
        if sum(m.size for m in tar.getmembers()) > 1536 * 2**20:
            raise RuntimeError("Archive exceeds the bootstrap budget")
        tar.extractall(dest, filter="data")
    archive.unlink()
    return dest


def compiler(work, fetch):
    if path := os.environ.get("BLOOD") or shutil.which("blood"):
        return Path(shutil.which(path) or path).resolve()
    if not fetch:
        raise RuntimeError("Set BLOOD to the Blood 0.0.23 compiler or use --fetch-tools")
    matches = [p for p in unpack("blood", work).rglob("blood") if p.is_file() and os.access(p, os.X_OK)]
    if len(matches) != 1:
        raise RuntimeError("Unexpected Blood toolchain layout")
    return matches[0]


def boot_jdk(version, work, fetch):
    key = f"BOOT_JDK_{version}"
    home = Path(os.environ.get(key, f"/usr/lib/jvm/java-{version}-openjdk-amd64")).resolve()
    if (home / "bin/javac").is_file():
        return home
    if key in os.environ or not fetch:
        raise RuntimeError(f"Set {key} to a JDK {version} home or use --fetch-tools")
    homes = [p.parent.parent for p in unpack(str(version), work).glob("*/bin/javac")]
    if len(homes) != 1:
        raise RuntimeError("Unexpected boot JDK layout")
    return homes[0]


def cups(work, fetch):
    prefix = Path(os.environ.get("CUPS_ROOT", "/usr")).resolve()
    if (prefix / "include/cups/ppd.h").is_file() and (prefix / "include/cups/raster.h").is_file():
        return prefix
    if "CUPS_ROOT" in os.environ or not fetch or not shutil.which("apt-get"):
        raise RuntimeError("Provide CUPS_ROOT with CUPS and raster headers or use --fetch-tools on Ubuntu")
    staging = work / "cups"
    staging.mkdir()
    subprocess.run(["apt-get", "-o", "Acquire::Retries=2", "download",
                    "libcups2-dev", "libcupsimage2-dev"], cwd=staging, check=True, timeout=180)
    for deb in staging.glob("*.deb"):
        subprocess.run(["dpkg-deb", "-x", deb, staging], check=True)
    return staging / "usr"
