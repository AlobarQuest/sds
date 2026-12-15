"""Rule 30, the footprint's Make part's commands: what onboarding kept is checked before it's used.

The member's picks are read from storage, so they arrive from outside this code. Each is checked,
when the Make part is built, against the commands the npm toolchain module declares. A refusal
names what's wrong, never the value.
"""

import pytest

from sds.members_and_directives.footprint import MakePart

# Distinctive, so a test can show a refusal repeats no value.
MARKED = "marked-mkc"
REFUSAL = "a footprint's commands aren't distinct names the npm module declares"


@pytest.mark.parametrize(
    "wrong",
    [
        (MARKED,),
        ("test", MARKED),
        ("",),
        ("test", "test"),
        ("test", None),
        ("test", 1),
        ("test", MARKED.encode()),
        [MARKED],
        MARKED,
        None,
        {MARKED},
    ],
)
def test_rule_30_the_commands_are_distinct_declared_names(member, wrong):
    with pytest.raises(ValueError, match=REFUSAL) as refused:
        MakePart(member, "app-a-repository", commands=wrong)
    text = str(refused.value)
    assert MARKED not in text
    assert repr(wrong) not in text
