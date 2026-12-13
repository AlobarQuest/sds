"""A made-up member's npm manifest, written as JSON text. Nothing here is real."""

import json

NAME = "left-pad"
SCOPED = "@scope/pkg"
SECTIONS = ("dependencies", "devDependencies", "optionalDependencies")
PEER = "peerDependencies"


def manifest(**top_level: object) -> str:
    """A manifest's text with a made-up name and version and the given top-level keys."""
    return json.dumps({"name": "made-up-app", "version": "1.0.0", **top_level})


def with_spec(spec: object, section: str = "dependencies", name: str = NAME) -> str:
    """A manifest holding one dependency, `name` at `spec`, in `section`."""
    return manifest(**{section: {name: spec}})
