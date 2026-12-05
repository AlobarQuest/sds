"""Rule 21 at Release: a step run again does no harm. The same given gives the same call, by a
fixed name, and a kept reply raises each time it's read, with no second call."""

from sds.release.stage import PUT, NotBuiltError, ReleaseStage


def test_rule_21_the_same_given_gives_the_same_call(at_release):
    given = at_release.given()
    first, again = ReleaseStage().run(given), ReleaseStage().run(given)
    assert first == again
    assert first.call is not None
    assert first.call.name == PUT


def test_rule_21_a_kept_reply_raises_each_time_with_no_second_call(releasing):
    releasing.to_the_reply()
    releasing.raised(NotBuiltError)
    releasing.raised(NotBuiltError)
    assert len(releasing.calls()) == 1
    assert len(releasing.flow.module.placed) == 1
