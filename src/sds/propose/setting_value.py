"""A named setting's new value, as a proposal version holds it (D-160).

The client approves the value with the rest of the version, so the fingerprint covers it (rules 27
and 31). Both the name and the value come from outside SDS (rule 30): each is non-blank text that
UTF-8 can encode. A secret is never set this way (rule 23): that's the secret store module's work,
and the record's screen refuses a value with a secret's shape. No refusal repeats the name or the
value.
"""

from dataclasses import dataclass

from sds.propose.what_it_may_touch import check_text


@dataclass(frozen=True, kw_only=True)
class SettingValue:
    name: str
    value: str

    def __post_init__(self) -> None:
        check_text(self.name, "a setting's name")
        check_text(self.value, "a setting's value")

    def content(self) -> dict[str, str]:
        """Its stored content: the name, then the value."""
        return {"name": self.name, "value": self.value}
