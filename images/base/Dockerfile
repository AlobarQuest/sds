# The images SDS's own are built from, each with its one home here. Nothing builds this file: the
# other Dockerfiles take each image as a build argument (`src/sds/checks/base_images.py`).
# Dependabot moves the tag and the digest together, so every line keeps both.
FROM docker.io/library/python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS python
FROM ghcr.io/astral-sh/uv:0.10.9@sha256:10902f58a1606787602f303954cea099626a4adb02acbac4c69920fe9d278f82 AS uv
