"""The advisory a patch under house rule 7 fixes, as a proposal version holds it.

The module that reported the fact writes it, from the fact's values, and a model never does (rule
22): the advisories' ids, in the order the module gave them, and the range they make vulnerable,
in the form `sds.verify.vulnerable_range` reads. Verify's kind check reads the range from here, so
the fingerprint covers what the patch is checked against. No refusal repeats a value.
"""

from dataclasses import dataclass

from sds.checks.run_check import CouldntCheckError
from sds.propose.what_it_may_touch import check_text
from sds.verify.vulnerable_range import read_range


@dataclass(frozen=True, kw_only=True)
class Advisory:
    ids: tuple[str, ...]
    vulnerable: str

    def __post_init__(self) -> None:
        if type(self.ids) is not tuple or not self.ids:
            raise ValueError("an advisory's ids are a tuple of one or more")
        for each in self.ids:
            check_text(each, "an advisory's id")
        if len(set(self.ids)) != len(self.ids):
            raise ValueError("an advisory names an id twice")
        try:
            read_range(self.vulnerable)
        except CouldntCheckError:
            # Not swallowed: refused, in fixed words that don't repeat the range.
            raise ValueError("an advisory's vulnerable range isn't in the form SDS reads") from None

    def content(self) -> dict[str, object]:
        """Its stored content: the ids, then the range."""
        return {"ids": list(self.ids), "vulnerable": self.vulnerable}
