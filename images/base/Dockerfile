# The images SDS's own are built from, each with its one home here. Nothing builds this file: the
# other Dockerfiles take each image as a build argument (`src/sds/checks/base_images.py`).
# Dependabot moves the tag and the digest together, so every line keeps both.
FROM docker.io/library/python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS python
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
