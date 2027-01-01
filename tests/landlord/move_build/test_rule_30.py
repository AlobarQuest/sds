"""Rule 30: each reply of Coolify's that a move to the landlord's build goes by, and its own record,
is checked before it's used, and what's wrong with one never quotes it."""

import json

import pytest

from sds.checks.result import Answer
from sds.landlord.build_moves import build_move_of
from sds.landlord.coolify import Coolify
from sds.landlord.journal import JournalError
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import FakeSender, Placed, json_reply, outbound
from tests.landlord.move_build.conftest import NAME, OLD, application, variable

MARKER = "zz-made-up-marker"
SITE = "web-a.example.test"


def _coolify(*replies):
    sender = FakeSender(*replies)
    return Coolify("coolify.example.test", Placed("made-up-token"), outbound(sender)), sender


def _fails(act, *given):
    with pytest.raises(VendorFailed) as failed:
        act(*given)
    assert MARKER not in str(failed.value)


def _copy_of(given, tasks=()):
    coolify, _ = _coolify(json_reply(200, list(tasks)), json_reply(200, given))
    return coolify.app_copy(OLD)


def test_rule_30_what_a_new_application_is_given_is_read():
    found = _copy_of(application(OLD, "made-up", (SITE,), ports_exposes="8080,3000"))
    assert (found.port, found.would_lose) == (8080, ())
    assert found.settings["limits_memory"] == "256m"
    assert "limits_cpuset" not in found.settings


@pytest.mark.parametrize(
    "changed",
    [
        {"settings": {"is_gpu_enabled": MARKER}},
        {"redirect": MARKER},
        {"custom_docker_run_options": f"--add-host a:1.2.3.4 --env={MARKER}"},
    ],
)
def test_rule_30_a_setting_that_isnt_a_new_ones_own_is_named_as_lost(changed):
    lost = _copy_of(application(OLD, "made-up", (SITE,), **changed)).would_lose
    assert len(lost) == 1
    assert MARKER not in lost[0]


@pytest.mark.parametrize("key", ["ports_exposes", "limits_memory", "redirect", "settings"])
def test_rule_30_a_setting_that_the_reply_leaves_out_fails(key):
    given = application(OLD, "made-up", (SITE,))
    del given[key]
    coolify, _ = _coolify(json_reply(200, []), json_reply(200, given))
    _fails(coolify.app_copy, OLD)


@pytest.mark.parametrize("value", [None, "", MARKER, "3000;3001", 3000])
def test_rule_30_ports_not_of_their_shape_fail(value):
    given = application(OLD, "made-up", (SITE,), ports_exposes=value)
    coolify, _ = _coolify(json_reply(200, []), json_reply(200, given))
    _fails(coolify.app_copy, OLD)


@pytest.mark.parametrize(
    "listed",
    [
        {"made": MARKER},
        [MARKER],
        [variable(f"{MARKER} x", "x")],
        [variable("TWICE", MARKER), variable("TWICE", "x")],
        [variable("KEY", MARKER) | {"value": 1}],
        [variable("KEY", MARKER, is_literal=None)],
        [variable("KEY", MARKER, comment=1)],
    ],
)
def test_rule_30_variables_not_of_their_shape_fail(listed):
    coolify, _ = _coolify(json_reply(200, listed))
    _fails(coolify.copied_variables, OLD)


def test_rule_30_a_previews_variables_are_left_and_a_hidden_one_is_known():
    given = [variable("KEY", "x"), variable("KEY", "y", is_preview=True), variable("LOCKED", "")]
    del given[2]["value"]
    coolify, _ = _coolify(json_reply(200, given))
    found = {each.name: each.is_hidden for each in coolify.copied_variables(OLD)}
    assert found == {"KEY": False, "LOCKED": True}


CONFLICT = {"conflicts": [{"domain": MARKER, "resource_uuid": OLD}]}


def _served(*replies):
    coolify, sender = _coolify(*replies)
    return lambda: coolify.serve_at("newapp1", (f"https://{SITE}",), instead_of=OLD), sender


def test_rule_30_domains_are_forced_only_when_the_old_application_alone_holds_them():
    kept = json_reply(200, {"uuid": "newapp1", "fqdn": f"https://{SITE}"})
    serve, sender = _served(json_reply(409, CONFLICT), json_reply(200, {"uuid": "newapp1"}), kept)
    serve()
    first, second, _ = sender.sent
    assert "force_domain_override" not in json.loads(first.body)
    assert json.loads(second.body) == {
        "domains": f"https://{SITE}",
        "force_domain_override": True,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"conflicts": [*CONFLICT["conflicts"], {"domain": MARKER, "resource_uuid": "other1"}]},
        {"conflicts": [{"domain": MARKER, "resource_uuid": None}]},
        {"conflicts": [MARKER]},
        {"conflicts": []},
        {"message": MARKER},
    ],
)
def test_rule_30_domains_that_may_be_anothers_are_never_forced(body):
    serve, sender = _served(json_reply(409, body))
    _fails(serve)
    assert len(sender.sent) == 1


@pytest.mark.parametrize(
    "changed",
    [
        {"state": MARKER},
        {"old": f"../{MARKER}"},
        {"new": OLD},
        {"new": None},
        {"commit": MARKER},
        {"domains": []},
        {"domains": [MARKER]},
        {"cpu_millicores": 0},
        {"stopping": 1},
        {"source": {"made": MARKER}},
        {"app": "another-app"},
        {MARKER: 1},
    ],
)
def test_rule_30_a_damaged_record_is_never_taken_as_none(moving, changed):
    moving.moved()
    path = moving.state / "build-moves" / f"client-a.{NAME}.json"
    path.write_text(json.dumps(moving.record() | changed))
    with pytest.raises(JournalError) as failed:
        build_move_of(moving.running.launches.journal, "client-a", NAME)
    assert MARKER not in str(failed.value)
    for act in (moving.move, moving.put_back, moving.show):
        assert act().answer is Answer.COULDNT_CHECK
    asked = {"resource": NAME, "name": "THEME", "value": "x"}
    assert moving.running.ask("/v1/set-variable", asked)[0] == 503
    assert moving.hand.did == []
