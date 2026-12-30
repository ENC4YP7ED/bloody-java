# Bloody Java 0.1.0 distribution

[Release files](https://github.com/ENC4YP7ED/bloody-java/releases/tag/v0.1.0) · [Tested revision](https://github.com/ENC4YP7ED/bloody-java/tree/d9a983cefa35be1b9b4631bef7e4533328167ba4) · [Test results](verification/README.md)

## Choosing a download

| File | Contents |
| --- | --- |
| `bloody-java-0.1.0-linux-x86_64.tar.gz` | Ready-to-run JDKs for 8, 11, 16, 21 and 25, launcher, demo, source of the integration and tests |
| `bloody-java-0.1.0-full-source.tar` | Complete project source plus the five upstream OpenJDK source repositories, a local build helper and the change inventory |
| `bloody-java-0.1.0-source.tar.gz` | Small project checkout for building with online access to OpenJDK |
| `bloody-java-0.1.0-verification.json` | Results from extracting the Linux kit and running all five JDKs |
| `SHA256SUMS` | SHA-256 digests of the release assets |

The runtime and both source archives extract into `bloody-java/`. Use a separate empty directory for each archive. The GitHub-generated source ZIP and tarball contain the tagged project checkout. The five OpenJDK repositories are in the full source download.

## Building from the full source

Each `openjdk/jdkNu.git` directory is a self-contained, shallow Git repository. It includes the complete source tree of the release commit and its tags. Git stores the files in compressed packs. The outer tar is uncompressed. The commit IDs are in [versions.lock](versions.lock). The archive also includes `openjdk/revisions.json` with the tree IDs.

```bash
sha256sum --check --ignore-missing SHA256SUMS
tar -xf bloody-java-0.1.0-full-source.tar
cd bloody-java
./build-local --check
./build-local --fetch-tools 21
```

Omit the version to build all five. The helper uses only the included Git repositories for OpenJDK and leaves the system Git configuration unchanged. `--fetch-tools` can still download toolchains and CUPS headers. For a disconnected build, supply the toolchains and development packages from the [build guide](README.md#build-from-source) and omit that flag.

To browse one upstream tree without building, run this from the extracted full source directory.

```bash
git clone --branch jdk-21.0.13.1-ga --depth 1 "file://$PWD/openjdk/jdk21u.git" ../openjdk-21
git -C ../openjdk-21 rev-parse HEAD
```

## Changes and terms

Olivia modified the OpenJDK builds on 29–30 December 2026. The changes route heap allocation, collector decisions, VM region placement and native allocation through Blood. They also select Serial GC, disable TLABs, adapt the build and link rules, and include release-specific compatibility fixes. The [memory guide](docs/memory.md) describes the ownership boundary.

The source repositories retain the original upstream files. [integrate.py](tools/integrate.py) and [regions.py](tools/regions.py) apply the changes at build time. The full source archive includes a dated file inventory and readable copies of the changed sources under `openjdk/changes/`. The native object files are generated from [Blood](blood/src/) and [C++](native/) sources by [native.sh](tools/native.sh). The pinned Blood compiler is a build tool. It is not required to run the JDKs.

The modified OpenJDK work, including the integrated memory manager, is distributed under the [GNU General Public License, version 2](COPYING), without warranty. The Classpath exception applies to files designated by the relevant copyright holders. Upstream copyright notices, the Assembly Exception and the licenses for included third-party components remain in effect. Consult `LICENSE`, `ASSEMBLY_EXCEPTION` and `THIRD_PARTY_README` in the Java 8 image and the per-module `legal/` directories in later images.

These are independent experimental builds. They have not been tested for Java compatibility certification. The release was tested on Linux x86-64 with glibc 2.43. Java 21's terminal library references glibc 2.42 symbols. The highest observed version in the other images is 2.38.
