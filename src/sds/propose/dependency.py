"""The dependency a dependency update moves, as a proposal version holds it (D-123).

The module that reported the fact writes it, from the fact's values, and a model never does (rule
22). The values come from outside SDS (rule 30): the name is non-blank text, and each version is
SemVer 2.0.0's full form, read by Verify's one parse. An unchanged version is taken here: Verify
fails it. No refusal repeats a value: it names the name, the old version, or the new version.

`NO_NEW_VERSION` is a fact's value, in place of the new version, that says no published version is
the one to move to, as for a known vulnerability with no fix (house rule 7): no dependency is built
from it, and no proposal version is written.
"""

from dataclasses import dataclass
from typing import Final

from sds.propose.what_it_may_touch import check_text
from sds.verify.major_version import is_a_full_version

NO_NEW_VERSION: Final = "none"


@dataclass(frozen=True, kw_only=True)
class Dependency:
    name: str
    old: str
    new: str

    def __post_init__(self) -> None:
        check_text(self.name, "a dependency's name")
        for which in ("old", "new"):
            if not is_a_full_version(getattr(self, which)):
                raise ValueError(f"a dependency's {which} version isn't a full SemVer version")

    def content(self) -> dict[str, str]:
        """Its stored content: the name, the old version, and the new one, in that order."""
        return {"name": self.name, "old": self.old, "new": self.new}
