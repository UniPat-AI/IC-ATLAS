# IC-ATLAS

This distribution contains 18 digital circuit reconstruction tasks in two settings. Each pair uses the same reference circuit and grading backend. In [anonymous-v2](tasks/anonymous-v2/), agents receive an external interface and a probe. In [anonymous-v3](tasks/anonymous-v3/), they also receive the circuit's purpose and port descriptions.

Each task directory contains its Harbor configuration, instructions, observation guide, verifier entry point and operator solution. On a provisioned host, run `harbor trials start -p tasks/anonymous-v2/t001 -a nop` from the repository root. Give agents access only to their Harbor environment. Keep the complete checkout, solutions, operator data and Docker socket under operator control. Third-party notices are included with the respective solutions.

## Downloads

The [task release](https://github.com/UniPat-AI/IC-ATLAS/releases/tag/tasks-2026-12-09) includes all 36 tasks in `tasks.tar.zst`. On a new host, also download the shared images and encrypted grading data. An authorized operator needs the decryption key separately.

From the repository root, use an authenticated GitHub CLI and a fresh download directory. The complete download is about 11 GiB. Allow another 11 GiB for the assembled files.

```sh
mkdir kit
cp runtime/README.md runtime/install.py runtime/volumes.py runtime/SHA256SUMS runtime/validation.json kit/
cd kit
gh release download tasks-2026-12-09 --repo UniPat-AI/IC-ATLAS \
  --pattern 'tasks.tar.zst' --pattern 'images.tar.part*' --pattern 'operator.tar.zst.gpg.part*'
cat images.tar.part* > images.tar
cat operator.tar.zst.gpg.part* > operator.tar.zst.gpg
sha256sum -c SHA256SUMS
```

Follow the [runtime installation guide](runtime/README.md) to provision Docker and run Harbor. The [validation record](runtime/validation.json) comes from the December 9 distribution.
