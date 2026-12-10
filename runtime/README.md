# Installing the circuit tasks

This kit is for the benchmark operator. The task archive includes solutions. Only the instructions, observation documentation and agent environment belong in an agent session. Do not give the agent the task directory, the Docker socket, the volume archive or the key.

* `tasks.tar.zst` contains 36 task directories and checksums.
* `images.tar` contains the exact final image manifests and their content-addressed layers. The installer imports these through a local registry. This file uses the installer format.
* `operator.tar.zst.gpg` contains the private reference and verifier data. Its key is supplied separately. Keep this archive and the key under separate access control. The trusted files can contain original names, compiled models, test cases and authoring details.
* `install.py` and `volumes.py` provision a Docker host. No original workspace or external image repository is required for the task images.

Use a trusted Linux amd64 host with Docker Compose, a writable local registry at 127.0.0.1 on port 5000, Python 3.11 or later with requests, GNU tar, zstd and GnuPG. Install Harbor separately. Its own environment helper images may also be needed. Allow roughly 65 GiB for installation plus space for running trials. The operator needs root privileges to restore original file ownership. Verify the provenance of the kit and compare its checksums with a trusted copy before installation.

On a fresh host, use a new permanent directory. The Docker volumes point into that directory and must remain in place.

```sh
sha256sum -c SHA256SUMS
python3 install.py /srv/circuit-runner --key /secure/operator.key
python3 install.py /srv/circuit-runner --check-only
cd /srv/circuit-runner/tasks-sanitized
harbor trials start -p anonymous-v2/t001 -a nop --trial-name check-empty
```

Keep the installation directory private. Its decrypted contents are readable by administrators. Do not overlay an existing installation or mount its private directories in the agent container. Use separate fresh Harbor trials for separate submissions.

Port names and other stated interface requirements are intentional. The solution can reveal the circuit through its topology. Standard tool and library versions remain available for reproduction. No protection is claimed against identification by prior knowledge or access to the host.
