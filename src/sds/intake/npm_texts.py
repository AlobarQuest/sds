"""The proposal texts for work a newer npm release or a known vulnerability starts, which the
reporting module declares (D-120, D-123): one for each kind of change their rules give. For an
update, the dependency, its locked version, and its latest are the fact's values, and the version
holds them as its dependency. For house rule 7's patch, the dependency, its installed
version, and its fix are, and the restatement names the advisories. Either may touch npm's manifest
and its lock file, at the member's repository's root.
"""

from collections.abc import Mapping
from typing import Final

from sds.intake.kinds_of_fact import NPM_KNOWN_VULNERABILITY, NPM_NEWER_VERSION
from sds.members_and_directives.kinds_of_change import (
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.modules.github.reader import LOCK_FILE, MANIFEST
from sds.propose.proposal_texts import (
    AdvisoryValues,
    DependencyValues,
    ProposalText,
    ProposalTexts,
)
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


SECURITY_PATCH_TEXT: Final = ProposalText(
    fact=NPM_KNOWN_VULNERABILITY.name,
    change=SECURITY_PATCH.name,
    restatement=(
        "Patch the npm dependency $dependency from $installed to $fixed, which fixes advisories "
        "$advisories."
    ),
    what_would_change=(
        "npm's manifest and lock file move $dependency from $installed to $fixed, the lowest "
        "published version outside the vulnerable range $vulnerable."
    ),
    what_the_client_sees=(
        "House rule 7 applies this patch whatever your directives. If $fixed is a new major "
        "version of $dependency, it can change how it behaves."
    ),
    may_touch=_the_manifest_and_lock,
    dependency=DependencyValues(name="dependency", old="installed", new="fixed"),
    advisory=AdvisoryValues(ids="advisories", vulnerable="vulnerable"),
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
        SECURITY_PATCH_TEXT,
    ]
)
