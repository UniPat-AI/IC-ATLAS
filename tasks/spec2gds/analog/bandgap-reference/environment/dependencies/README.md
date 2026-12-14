# HTTPS Bootstrap Package

`ca-certificates_20260601~22.04.1_all.deb` contains the Ubuntu certificate bundle
used to establish HTTPS trust before accessing the fixed APT snapshot.

- Source: https://snapshot.ubuntu.com/ubuntu/20260816T091207Z/pool/main/c/ca-certificates/ca-certificates_20260601~22.04.1_all.deb
- SHA256: `6e8cdcc8c86103acd4fc14649eac62ff2037108389074a7b167567af33c32245`

The Dockerfile verifies these exact bytes before extraction. The package retains
its upstream copyright and license notices.

## PDK Release Assets

`../install_pdk.py` retrieves the fixed sky130 release directly and verifies
each archive against its published SHA256 before unpacking. It does not query
the GitHub API or require a GitHub token. Volare 0.20.6 then enables the local
version. The retained libraries and subsequent pruning are unchanged.

- Release: https://github.com/chipfoundry/volare/releases/tag/sky130-c6d73a35f524070e85faff4a6a9eef49553ebc2b
- Assets: `common.tar.zst`, `sky130_fd_pr.tar.zst`, `sky130_fd_sc_hd.tar.zst`,
  `sky130_fd_sc_hvl.tar.zst`.
- Version and all archive hashes are fixed in `install_pdk.py`.
