"""The stations the orchestrator can call, and which one takes a call."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from sds.orchestrator.calls import Asked, Call, ModelCall, ModuleCall, PersonCall, Reply


class Station(Protocol):
    def call(self, asked: Asked, /) -> Reply | None:
        """Do what is asked, or answer None when there's no reply yet.

        The same call again acts once: it gives the same reply, or None until there is one.
        """
        ...


@dataclass(frozen=True)
class Stations:
    """A person stands in for a module that isn't in `modules`. SDS works without a model."""

    person: Station
    model: Station | None
    modules: Mapping[str, Station]

    def stands_in_for(self, call: Call) -> str | None:
        """The module a person is to stand in for, or None."""
        if isinstance(call, ModuleCall) and call.module not in self.modules:
            return call.module
        return None

    def taking(self, call: Call, stands_in_for: str | None) -> Station | None:
        """The station for the call, or None when there isn't one."""
        if stands_in_for is not None or isinstance(call, PersonCall):
            return self.person
        if isinstance(call, ModelCall):
            return self.model
        if isinstance(call, ModuleCall):
            return self.modules.get(call.module)
        raise ValueError(f"not a kind of call: {type(call).__name__}")
