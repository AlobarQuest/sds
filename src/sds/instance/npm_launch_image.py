"""The image Make's launches start from for npm work, pinned by its digest (rule 33).

It's the official Node.js 22 LTS image, `node:22-bookworm-slim`, pinned by the digest of its
manifest list (an OCI image index) as Docker Hub gave it on 2026-12-15; its linux/amd64 manifest is
`sha256:7d44e1134e45410e9d513b5b0ca605e0d5b2140eee40fcf77e85f3dded87e4ce`. Its one home is to be
the npm toolchain module (`sds.modules.toolchain`); it's here until that module's station is
joined, and moves there then.
"""

from typing import Final

NPM_LAUNCH_IMAGE: Final = (
    "docker.io/library/node@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070"
)
