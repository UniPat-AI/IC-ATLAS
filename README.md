# IC-ATLAS

IC-ATLAS contains 18 digital circuit reconstruction tasks in two settings. In the `anonymous` setting, the agent receives an external interface and a probe. In the `anotated` setting, it also receives the circuit's purpose and port descriptions. Each pair shares the reference circuit, oracle solution and grading backend. The [task directory](tasks/) lists all 36 names. The [size audit](SIZE-AUDIT.md) lists every pair.

## Build and run

The operator builds the Docker images on the execution host. The repository contains the task trees, agent Dockerfiles and shared toolchain recipe. The [downloads branch](https://github.com/UniPat-AI/IC-ATLAS/tree/downloads-2026-12-11) supplies the encrypted source and grading inputs for the reference services and verifiers. An authorized operator needs the decryption key separately.

Use a trusted Linux amd64 host with Docker Engine, the default Buildx builder, Docker Compose, Python 3.11+, Harbor, GitHub CLI, GNU tar, zstd and GnuPG. Builds fetch pinned Ubuntu packages and upstream EDA dependencies and require internet access. Repeated builds on the same host reuse Docker's build cache.

From the repository root, fetch the downloads into a fresh private directory and verify their checksums. The operator archive is split into numbered parts.

```sh
umask 077
mkdir -p private
gh repo clone UniPat-AI/IC-ATLAS private/downloads -- \
  --depth 1 --single-branch --branch downloads-2026-12-11
cat private/downloads/operator-build.tar.zst.gpg.part* > private/operator-build.tar.zst.gpg
(cd private && sha256sum -c ../runtime/SHA256SUMS)
gpg --batch --pinentry-mode loopback --passphrase-file /secure/operator.key \
  --output private/operator-build.tar.zst --decrypt private/operator-build.tar.zst.gpg
tar --zstd -xf private/operator-build.tar.zst -C private
python3 runtime/build.py private/operator-build --task nvdla
harbor trials start -p tasks/black-box-nvdla-anonymous -a nop --trial-name nvdla-empty
harbor trials start -p tasks/black-box-nvdla-anonymous -a oracle --trial-name nvdla-solution
```

Omit `--task nvdla` to build all 18 pairs. The build makes one shared agent base, two agent images per circuit, one reference service and one verifier per circuit. Private sources, solutions, Docker access and operator keys belong on the operator host. Agents receive their Harbor environment and the probe socket.

The standalone `tasks.tar.zst` download contains the task directories and shared build recipe for operators working without a Git checkout. The [December 9 validation record](runtime/validation.json) covers the circuit and scoring revision used as the source for this distribution. Third-party designs and build dependencies retain their individual licenses.
