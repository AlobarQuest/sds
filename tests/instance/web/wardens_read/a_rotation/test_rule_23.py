"""Rule 23 for the reads' replies: no reply on the client's paths or the Warden's holds an ID of a
secret in the store, or a fingerprint of one's value, in any entry of a rotation, however it ended.
The record keeps them, and an approval's fingerprint is still shown."""

import re
from dataclasses import replace

import pytest

from sds.identity_and_secrets.rotation_call import NEW, OUTCOME, ROTATION, SECRET, WHY, Step
from sds.instance.web.never_shown import NOT_SHOWN, rows_shown
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Replied, StageLine
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.rows import row_of
from sds.record.samples import INSTANCE, MODULE, NOON, every_kind
from tests.instance.web.wardens_read.a_rotation.conftest import (
    ENDINGS,
    as_text,
    holds_a_fingerprint,
    holds_an_id,
    rotated,
)

HERE = {"work": "work-a", "stage": Stage.MAKE, "round": 1, "at": NOON}


@pytest.mark.parametrize("whose", ["the client's", "the Warden's"])
@pytest.mark.parametrize("ending", ENDINGS)
def test_rule_23_no_read_of_a_rotation_gives_an_id_or_a_values_fingerprint(
    record, get, whose, ending
):
    flow = rotated(record, ending)
    kept = as_text([row_of(entry)["body"] for entry in record.entries(flow.work)])
    assert holds_an_id(kept) and holds_a_fingerprint(kept)

    for reply in (get(whose), get(whose, flow.work)):
        assert not holds_an_id(as_text(reply))
        assert not holds_a_fingerprint(as_text(reply))


def test_rule_23_the_approvals_fingerprint_is_still_shown(record, get):
    flow = rotated(record)

    work = get("the client's", flow.work)["work"]

    [version] = work["versions"]
    approved = [entry for entry in work["entries"] if entry["stage"] == Stage.DECIDE.value]
    assert version["fingerprint"] in as_text(approved)
    [proposed] = [entry for entry in record.entries(flow.work) if hasattr(entry, "version")]
    assert version["fingerprint"] == str(fingerprint(proposed.version))


def a_step(ask, data):
    """A rotation's step asked with `ask`, answered `data`."""
    call = ModuleCall(name=Step.MAKE.value, ask=ask, module="made up", may_delete=("an-id-1",))
    reply = Reply(MODULE, data, deleted=("an-id-1",))
    return (
        Called(**HERE, by=INSTANCE, call=call),
        Replied(**HERE, by=MODULE, call_name=call.name, reply=reply),
    )


ASKED = '{"rotation":"make the new value","secret":"record_password"}'


def test_rule_23_a_field_added_to_a_step_later_isnt_shown_nor_its_value_anywhere():
    data = '{"rotation":"make","secret":"record_password","outcome":"done","later":["an-id-1"]}'
    line = next(entry for entry in every_kind("work-a") if type(entry) is StageLine)
    line = replace(line, line="an-id-1 is made; an-id-10 isn't")

    shown = rows_shown((*a_step(ASKED, data), line))

    called, replied, said = [row["body"] for row in shown]
    assert called["call"]["ask"] == ASKED
    assert called["call"]["may_delete"] == replied["deleted"] == [NOT_SHOWN]
    assert replied["data"] == '{"rotation":"make","secret":"record_password","outcome":"done"}'
    assert said["line"] == f"{NOT_SHOWN} is made; an-id-10 isn't"


@pytest.mark.parametrize("data", ["the ID is an-id-1", '{"temporary":"an-id-1"', '["an-id-1"]'])
def test_rule_23_a_steps_reply_that_isnt_an_object_isnt_shown(data):
    _, replied = rows_shown(a_step(ASKED, data))
    assert replied["body"]["data"] == NOT_SHOWN


def test_rule_23_every_entry_that_isnt_a_rotations_is_shown_as_the_record_holds_it():
    entries = every_kind("work-a")
    assert rows_shown(entries) == [
        row_of(entry) | {"at": entry.at.isoformat()} for entry in entries
    ]


def test_rule_23_the_fields_shown_of_a_step_are_its_name_its_secret_and_how_it_went():
    fields = {ROTATION: "a", SECRET: "b", OUTCOME: "c", WHY: "d", NEW: "e" * 64}
    ask = "{" + ",".join(f'"{key}":"{value}"' for key, value in fields.items()) + "}"
    called, _ = rows_shown(a_step(ask, "{}"))
    assert re.findall(r'"(\w+)":', called["body"]["call"]["ask"]) == [
        ROTATION,
        SECRET,
        OUTCOME,
        WHY,
    ]
