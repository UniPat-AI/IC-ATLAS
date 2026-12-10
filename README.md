# IC-ATLAS

The [36 Harbor tasks](tasks/) cover 18 digital circuits. Each circuit has an `anonymous` setting with a probe and an external interface, and an `anotated` setting that also describes the circuit and its ports.

## Run a circuit

On a Linux amd64 host with Harbor, Docker Engine, BuildKit and Docker Compose, run one of the following commands from the repository root. A first build downloads digest-pinned Ubuntu or Debian base images, snapshot packages and upstream EDA dependencies. Docker caches build layers on the execution host.

```sh
harbor trials start -p tasks/black-box-nvdla-anonymous -a nop --trial-name nvdla-empty
harbor trials start -p tasks/black-box-nvdla-anonymous -a oracle --trial-name nvdla-oracle
```

Each directory is a self-contained Harbor task. The operator can copy a single task to another machine. The agent receives the instructions, client tools and a probe socket. Harbor builds the reference service from `environment/reference/` and grades the submission in a separate verifier built from `tests/`. Hidden cases are ordinary repository files available to the operator. Harbor keeps them outside the agent container. The oracle implementation and its notices live in `solution/`.

See the [size audit](SIZE-AUDIT.md) for per-circuit checkout sizes.
