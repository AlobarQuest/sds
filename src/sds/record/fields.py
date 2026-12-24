"""Read one object's fields, strictly: each value has its exact type, and none is left over."""

from collections.abc import Callable
from datetime import datetime


class FieldError(ValueError):
    """Names the field, and never its value."""


class Fields:
    def __init__(self, values: object) -> None:
        if type(values) is not dict:
            raise FieldError("it isn't an object")
        self._left = dict(values)

    def has(self, name: str) -> bool:
        """Whether `name` is there and not yet read."""
        return name in self._left

    def take[T](self, name: str, kind: type[T]) -> T:
        if name not in self._left:
            raise FieldError(f"it has no {name}")
        value = self._left.pop(name)
        if type(value) is not kind:
            raise FieldError(f"its {name} isn't what was added")
        return value

    def anything(self, name: str) -> object:
        """The value as it is, for a reader that judges its type itself."""
        if name not in self._left:
            raise FieldError(f"it has no {name}")
        return self._left.pop(name)

    def text(self, name: str) -> str:
        return self.take(name, str)

    def text_or_none(self, name: str) -> str | None:
        if name in self._left and self._left[name] is None:
            del self._left[name]
            return None
        return self.text(name)

    def fields_or_none(self, name: str) -> "Fields | None":
        """An object's own fields, read as strictly, or none for null."""
        if name in self._left and self._left[name] is None:
            del self._left[name]
            return None
        return Fields(self.take(name, dict))

    def number(self, name: str) -> int:
        return self.take(name, int)

    def number_or_none(self, name: str) -> int | None:
        if name in self._left and self._left[name] is None:
            del self._left[name]
            return None
        return self.number(name)

    def time(self, name: str) -> datetime:
        return self.take(name, datetime)

    def each[T](self, name: str, read: Callable[[object], T]) -> tuple[T, ...]:
        return tuple(read(item) for item in self.take(name, list))

    def texts(self, name: str) -> tuple[str, ...]:
        return self.each(name, as_text)

    def end(self) -> None:
        if self._left:
            raise FieldError("it holds something more")


def as_text(value: object) -> str:
    if type(value) is not str:
        raise FieldError("it holds something that isn't text")
    return value


def as_texts(value: object, count: int) -> tuple[str, ...]:
    if type(value) is not list or len(value) != count:
        raise FieldError("it holds something that isn't a list of the right length")
    return tuple(as_text(item) for item in value)
