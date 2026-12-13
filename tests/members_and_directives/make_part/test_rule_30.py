"""Rule 30, the footprint's Make part: what onboarding kept is checked before it's used.

The footprint is onboarding's, read from storage, so it arrives from outside this code. The Make
part's member and the landlord's name for the member's repository are checked when it's built. A
refusal names what's wrong, never the value.
"""

import pytest

from sds.members_and_directives.footprint import MakePart

# Distinctive, so a test can show a refusal repeats no value.
MARKED = "marked-mk"


def assert_repeats_nothing(refused: pytest.ExceptionInfo[ValueError], wrong: object) -> None:
    text = str(refused.value)
    assert MARKED not in text
    assert repr(wrong) not in text
    if isinstance(wrong, str) and wrong.strip():
        assert wrong.strip() not in text


@pytest.mark.parametrize("wrong", ["app-a", None, MARKED])
def test_rule_30_a_make_part_is_for_a_member(wrong):
    with pytest.raises(ValueError, match="a footprint's Make part is for a member") as refused:
        MakePart(wrong, MARKED)
    assert_repeats_nothing(refused, wrong)


@pytest.mark.parametrize(
    "wrong",
    [
        f"{MARKED}-Repo",
        "",
        "a" * 64,
        f"-{MARKED}",
        f"{MARKED}-",
        f"{MARKED}_repo",
        f"{MARKED} repo",
        f"{MARKED}/repo",
        None,
        7,
        MARKED.encode(),
    ],
)
def test_rule_30_the_repository_is_a_name_the_landlord_gives(member, wrong):
    with pytest.raises(
        ValueError, match="a footprint's repository isn't a name the landlord gives"
    ) as refused:
        MakePart(member, wrong)
    assert_repeats_nothing(refused, wrong)
