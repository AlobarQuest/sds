"""The toolchain module's side of the spec form read: the form of a dependency's spec in npm's
manifest at a commit (D-125, D-165).

The manifest is read through a GitHub reader the module is handed, and its text goes only to
`npm.spec_form`; the answer holds the form or the refusal, never the text, which is dropped once
the form is known.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from sds.checks.run_check import CouldntCheckError
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import a_dependency_name
from sds.modules.github.repository import a_commit
from sds.modules.toolchain.npm import Refusal, SpecForm, spec_form


class ManifestReader(Protocol):
    """What the read needs of a GitHub reader."""

    def manifest_text(self, commit: str) -> GitHubAnswer[str]: ...


class SpecFormRead(Enum):
    FORM = "form"
    REFUSED = "refused"
    NO_MANIFEST = "no manifest"
    COULDNT_CHECK = "couldn't check"


@dataclass(frozen=True)
class SpecFormAnswer:
    """One answer, with the form only for `FORM` and the refusal only for `REFUSED`."""

    answer: SpecFormRead
    form: SpecForm | None = None
    refusal: Refusal | None = None

    def __post_init__(self) -> None:
        if type(self.answer) is not SpecFormRead:
            raise ValueError("a spec form read's answer is a SpecFormRead")
        if (type(self.form) is SpecForm) is not (self.answer is SpecFormRead.FORM):
            raise ValueError("only the form answer holds a form, and it always does")
        if (type(self.refusal) is Refusal) is not (self.answer is SpecFormRead.REFUSED):
            raise ValueError("only the refused answer holds a refusal, and it always does")
        if self.form is not None and type(self.form) is not SpecForm:
            raise ValueError("a form is a SpecForm")
        if self.refusal is not None and type(self.refusal) is not Refusal:
            raise ValueError("a refusal is a Refusal")


def spec_form_at(name: str, commit: str, reader: ManifestReader) -> SpecFormAnswer:
    """The form of `name`'s spec in npm's manifest at the repository's root at `commit`. A name
    that isn't npm's form, or a commit that isn't one, is the caller's mistake: `ValueError`."""
    a_dependency_name(name)
    a_commit(commit)
    read = reader.manifest_text(commit)
    if read.answer is Read.NOT_THERE:
        return SpecFormAnswer(SpecFormRead.NO_MANIFEST)
    if read.answer is not Read.THE_ANSWER:
        return SpecFormAnswer(SpecFormRead.COULDNT_CHECK)
    try:
        found = spec_form(read.value, name)
    except CouldntCheckError:
        # Not swallowed: a manifest npm's shape doesn't hold is the couldn't check answer. Its
        # reason isn't kept, since the reply holds no reason's words.
        return SpecFormAnswer(SpecFormRead.COULDNT_CHECK)
    if isinstance(found, SpecForm):
        return SpecFormAnswer(SpecFormRead.FORM, form=found)
    return SpecFormAnswer(SpecFormRead.REFUSED, refusal=found)
