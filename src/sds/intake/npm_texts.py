"""The proposal texts for work a newer npm release or a known vulnerability starts, which the
reporting module declares (D-120, D-123): one for each kind of change their rules give. For an
update, the dependency, its locked version, and its latest are the fact's values, and the version
holds them as its dependency. For house rule 7's patch, the dependency, its installed
version, and its fix are, and the restatement names the advisories. Either may touch npm's manifest
and its lock file, at the member's repository's root.

npm's version numbers promise nothing below 1.0: any update there may change behavior. So an update
or a patch that starts below 1.0 tells the client that, whatever kind of change its major version
makes it.
"""

from collections.abc import Callable, Mapping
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
    Instead,
    ProposalText,
    ProposalTexts,
)
from sds.propose.what_it_may_touch import ItemKind

FILES: Final = (MANIFEST, LOCK_FILE)


def _the_manifest_and_lock(values: Mapping[str, str]) -> tuple[tuple[ItemKind, str], ...]:
    return tuple((ItemKind.FILE_PATH, path) for path in FILES)


def _below_one(value: str) -> Callable[[Mapping[str, str]], bool]:
    """Whether the version the fact's value named `value` holds is below 1.0."""
    return lambda values: values[value].startswith("0.")


def _text(change: str, what_the_client_sees: str) -> ProposalText:
    return ProposalText(
        fact=NPM_NEWER_VERSION.name,
        change=change,
        restatement=(
            "Update $dependency, a piece of outside code the app gets from npm, from $locked to"
            " $latest."
        ),
        what_would_change=(
            "The two files that say which version of $dependency the app uses move from $locked to"
            " $latest."
        ),
        what_the_client_sees=what_the_client_sees,
        may_touch=_the_manifest_and_lock,
        dependency=DependencyValues(name="dependency", old="locked", new="latest"),
        instead=Instead(
            when=_below_one("locked"),
            what_the_client_sees=(
                "This update may change how the app behaves: $dependency is at $locked, and a"
                " dependency below version 1.0 can change anything in an update."
            ),
        ),
    )


SECURITY_PATCH_TEXT: Final = ProposalText(
    fact=NPM_KNOWN_VULNERABILITY.name,
    change=SECURITY_PATCH.name,
    restatement=(
        "Patch $dependency, a piece of outside code the app gets from npm, from $installed to"
        " $fixed, which fixes the published security problems $advisories."
    ),
    what_would_change=(
        "The two files that say which version of $dependency the app uses move from $installed to"
        " $fixed, the lowest published version without the problem, which is in versions"
        " $vulnerable."
    ),
    what_the_client_sees=(
        "House rule 7, which SDS follows for every member, applies this patch whatever your"
        " directives. If $fixed is a new major version of $dependency, it may change how the app"
        " behaves."
    ),
    may_touch=_the_manifest_and_lock,
    dependency=DependencyValues(name="dependency", old="installed", new="fixed"),
    advisory=AdvisoryValues(ids="advisories", vulnerable="vulnerable"),
    instead=Instead(
        when=_below_one("installed"),
        what_the_client_sees=(
            "House rule 7, which SDS follows for every member, applies this patch whatever your"
            " directives. It may change how the app behaves: $dependency is at $installed, and a"
            " dependency below version 1.0 can change anything in an update."
        ),
    ),
)

NPM_TEXT_LIST: Final = (
    _text(
        WITHIN_ITS_MAJOR_VERSION.name,
        "Nothing should change in how the app behaves: $latest is within the same major version of"
        " $dependency.",
    ),
    _text(
        TO_A_NEW_MAJOR_VERSION.name,
        "This update may change how the app behaves: $latest is a new major version of"
        " $dependency.",
    ),
    SECURITY_PATCH_TEXT,
)
NPM_TEXTS: Final = ProposalTexts(NPM_TEXT_LIST)
