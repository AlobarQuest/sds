"""The proposal texts for work a newer npm release starts, which the reporting module declares
(D-120, D-123): one for each kind of change its rule gives. The dependency, its locked version, and
its latest are the fact's values, and the version holds them as its dependency. The update may
touch npm's manifest and its lock file, at the member's repository's root.
"""

from collections.abc import Mapping
from typing import Final

from sds.intake.kinds_of_fact import NPM_NEWER_VERSION
from sds.members_and_directives.kinds_of_change import (
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.modules.github.reader import LOCK_FILE, MANIFEST
from sds.propose.proposal_texts import DependencyValues, ProposalText, ProposalTexts
from sds.propose.what_it_may_touch import ItemKind

FILES: Final = (MANIFEST, LOCK_FILE)


def _the_manifest_and_lock(values: Mapping[str, str]) -> tuple[tuple[ItemKind, str], ...]:
    return tuple((ItemKind.FILE_PATH, path) for path in FILES)


def _text(change: str, what_the_client_sees: str) -> ProposalText:
    return ProposalText(
        fact=NPM_NEWER_VERSION.name,
        change=change,
        restatement="Update the npm dependency $dependency from $locked to $latest.",
        what_would_change=(
            "npm's manifest and lock file move $dependency from $locked to $latest."
        ),
        what_the_client_sees=what_the_client_sees,
        may_touch=_the_manifest_and_lock,
        dependency=DependencyValues(name="dependency", old="locked", new="latest"),
    )


NPM_TEXTS: Final = ProposalTexts(
    [
        _text(
            WITHIN_ITS_MAJOR_VERSION.name,
            "Nothing should change: $latest is within $dependency's major version.",
        ),
        _text(
            TO_A_NEW_MAJOR_VERSION.name,
            "$latest is a new major version of $dependency, which can change how it behaves.",
        ),
    ]
)
