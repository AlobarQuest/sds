"""A list of declared things, each declared once by its name. Code declares; nothing else does."""

from collections.abc import Iterable, Iterator
from typing import Protocol


class Named(Protocol):
    @property
    def name(self) -> str: ...


class Declared[T: Named]:
    def __init__(self, what: str, declared: Iterable[T]) -> None:
        self._what = what
        self._by_name: dict[str, T] = {}
        for each in declared:
            if each.name in self._by_name:
                raise ValueError(f"{what} {each.name!r} is declared twice")
            self._by_name[each.name] = each

    def named(self, name: str) -> T:
        if not isinstance(name, str) or name not in self._by_name:
            raise ValueError(f"no {self._what} named {name!r} is declared")
        return self._by_name[name]

    def __iter__(self) -> Iterator[T]:
        return iter(self._by_name.values())


def require_a_name(what: str, name: object) -> None:
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{what} needs a name")
