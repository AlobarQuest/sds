"""An npm alert whose dependency a later look can't check stays open until one can, and the alerts
of the dependencies that look did check still end. One the look can't name may be any of them."""

import pytest

from sds.instance.alert_keys import not_stored_key, report_key, vulnerability_key
from sds.intake.answers import Taken
from sds.modules.toolchain.npm import Refusal
from tests.instance.run.known_vulnerabilities.conftest import EVERY, vulnerable
from tests.instance.run.known_vulnerabilities.test_told import MEMBER

DEEP = ("deep", "0.1.0")
FINE = ("fine", "0.2.0")
LEFT_PAD = {"left-pad": "1.3.0"}
UNNAMED = {"others": {"unnamed": 1}}
# How a look can't check the dependency `deep`: what the lock file's read then gives.
CANT_CHECK = {
    "unread": {"others": {"unread": frozenset({"deep"})}},
    "linked": {"others": {"linked": frozenset({"deep"})}},
    "aliased": {"others": {"aliased": frozenset({"deep"})}},
    "not a version": {"nested": [("deep", "zz-made-up")]},
    "not a version, and direct": {"locked": {**LEFT_PAD, "deep": "zz-made-up"}},
}


@pytest.fixture
def look(looks, passes, clock, dependencies):
    """One more look, `EVERY` later, at a member that installs what's given beside `left-pad`."""
    loop = passes(looks)

    def one(*, locked=LEFT_PAD, nested=(), others=None, refused=None):
        dependencies.locked = locked
        dependencies.nested = [*nested]
        dependencies.others = others or {}
        dependencies.refused = refused or {}
        clock.later(EVERY)
        loop.run()

    return one


@pytest.fixture
def statuses(looks, hub):
    """The statuses of the vulnerability alerts sent for a dependency and its version."""

    def sent(dependency):
        key = vulnerability_key(looks.instance, MEMBER, *dependency)
        return [alert["status"] for alert in hub.sent if alert["key"] == key]

    return sent


def with_fine(given):
    return {**given, "nested": [FINE, *given.get("nested", ())]}


@pytest.fixture
def both_open(look, npm, statuses):
    """`deep` and `fine` each have an open alert, and from now on neither is vulnerable."""
    npm.found = {"deep": vulnerable(), "fine": vulnerable()}
    look(nested=[DEEP, FINE])
    npm.found = {}
    assert statuses(DEEP) == statuses(FINE) == ["firing"]


@pytest.mark.parametrize("why", CANT_CHECK)
def test_only_the_alert_of_the_dependency_that_cant_be_checked_is_held(
    look, both_open, statuses, why
):
    for _ in range(2):
        look(**with_fine(CANT_CHECK[why]))
        assert statuses(DEEP) == ["firing"]
        assert statuses(FINE) == ["firing", "resolved"]

    look(nested=[DEEP, FINE])
    assert statuses(DEEP) == ["firing", "resolved"]


def test_beside_a_dependency_that_cant_be_named_every_alert_is_held(look, both_open, statuses):
    look(**with_fine(UNNAMED))
    assert statuses(DEEP) == statuses(FINE) == ["firing"]

    look(nested=[DEEP, FINE])
    assert statuses(DEEP) == statuses(FINE) == ["firing", "resolved"]


@pytest.mark.parametrize("why", CANT_CHECK)
def test_a_newer_release_that_cant_be_proposed_is_held_the_same_way(looks, look, hub, why):
    """The registry's latest release of each is 1.3.0."""
    key = not_stored_key(report_key(looks.instance, MEMBER, "deep"), Taken.REFUSED)
    look(locked={**LEFT_PAD, "deep": "0.1.0"}, refused={"deep": Refusal.NOT_A_KEPT_FORM})
    look(**CANT_CHECK[why])
    assert [alert["status"] for alert in hub.sent if alert["key"] == key] == ["firing"]

    look(locked={**LEFT_PAD, "deep": "1.3.0"})
    assert [alert["status"] for alert in hub.sent if alert["key"] == key] == ["firing", "resolved"]
