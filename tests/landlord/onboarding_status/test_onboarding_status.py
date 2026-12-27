"""The status of a client's onboarding, stopped at each of the eight steps: each step's answer, what
comes next, and the exit code; a step left undone while later ones are done; and what a part that
can't be reached, or read, does to it."""

import json
import re
from pathlib import Path

import pytest
from onboarding_status import KEPT_RESTORES, MOVE_APP, SHOW

from sds.members_and_directives.readiness import ReadyFor
from sds.record.errors import UnreadableEntryError
from tests.instance.show_onboarding.conftest import DATABASE, lacks
from tests.landlord.onboarding_status.conftest import CLIENT

REPOSITORY = Path(__file__).parents[3]
DONE, NOT_DONE, COULDNT, NOTHING = "done", "not done", "couldn't check", "nothing needed"
NAMES = {
    1: "the client's accounts and access",
    2: "the instance",
    3: "the readiness report",
    4: "what the app must add",
    5: "the client's approval",
    6: "the takeover or the create",
    7: "the first backup and a restore of it",
    8: "the first update",
}
WHO = {
    1: "the Warden, with the client",
    2: "the Warden",
    3: "the Warden",
    4: "the client",
    5: "the client",
    6: "the Warden",
    7: "SDS",
    8: "SDS",
}


def headings(page):
    """Each heading of the page, as a link to it names it."""
    found = re.findall(r"^#+ (.+)$", page.read_text(), re.MULTILINE)
    return {re.sub(r"[^a-z0-9 -]", "", each.lower()).replace(" ", "-") for each in found}


@pytest.mark.parametrize("number", range(1, 9))
def test_a_client_stopped_at_each_step_is_shown_there(onboarding, number):
    onboarding.stopped_at(number)
    assert onboarding.run() == 1
    assert onboarding.stands == [DONE] * (number - 1) + [NOT_DONE] * (9 - number)
    name = "the takeover" if number == 6 and onboarding.takes_over else NAMES[number]
    assert (onboarding.next["next"], onboarding.next["who"]) == (name, WHO[number])
    assert onboarding.next["answer"] == NOT_DONE
    page, _, heading = onboarding.next["read"].partition("#")
    assert not heading or heading in headings(REPOSITORY / page)


def test_a_client_whose_steps_are_all_done_has_nothing_next(onboarding):
    onboarding.stopped_at(9)
    assert onboarding.run() == 0
    assert onboarding.stands == [DONE] * 8
    assert onboarding.next == {"next": "nothing", "answer": DONE}


def test_what_the_app_lacks_is_the_clients_step(onboarding):
    onboarding.stopped_at(4)
    onboarding.run()
    assert "a made-up required check" in onboarding.step(4)["why"]


@pytest.mark.parametrize("undone", [1, 2])
def test_an_earlier_step_left_undone_is_next_whatever_was_done_later(onboarding, undone):
    onboarding.stopped_at(9, without={undone})
    if undone == 2:
        onboarding.world.put_back()
    assert onboarding.run() == 1
    expected = [DONE] * 8
    expected[undone - 1] = NOT_DONE
    assert onboarding.stands == expected
    assert onboarding.next["next"] == NAMES[undone]


def test_the_checklists_page_has_a_part_for_each_step():
    found = headings(REPOSITORY / "docs/operations/onboard-a-client.md")
    names = [name.lower().replace("'", "").replace(" ", "-") for name in NAMES.values()]
    expected = {f"{number}-{name}" for number, name in enumerate(names, start=1)}
    assert {each for each in found if each[0].isdigit()} == expected


def test_a_good_backup_thats_never_restored_is_the_wardens_next_step(created):
    created.stopped_at(7)
    created.member.is_backed_up()
    created.restores("another-database")
    created.restores(DATABASE, client="another-client")
    assert created.run() == 1
    assert (created.step(7)["answer"], created.next["who"]) == (NOT_DONE, "the Warden")
    page, _, heading = created.next["read"].partition("#")
    assert heading in headings(REPOSITORY / page)
    assert DATABASE in created.step(7)["why"]


def test_a_restore_with_no_good_nightly_backup_isnt_the_step_done(onboarding):
    onboarding.stopped_at(9)
    onboarding.member.record.kept.clear()
    onboarding.run()
    assert onboarding.stands[6:] == [NOT_DONE] * 2


def test_a_takeovers_proof_that_failed_is_no_restore_and_a_restore_by_hand_is(taken_over):
    taken_over.stopped_at(9)
    taken_over.proves("failed")
    taken_over.run()
    assert taken_over.step(7)["answer"] == NOT_DONE
    taken_over.restores(DATABASE)
    assert taken_over.run() == 0, taken_over.lines


def test_a_feature_thats_off_needs_nothing_and_is_never_next(onboarding):
    onboarding.accounts()
    onboarding.instance()
    item = f"the database {DATABASE}, which exists: taking it over is the Warden's decision (D-174)"
    onboarding.member.proposes(lacks(ReadyFor.UPDATE), lacks(ReadyFor.BACKUPS, item))
    onboarding.approval()
    onboarding.onboarded()
    assert onboarding.run() == 0
    assert onboarding.stands[6:] == [NOTHING] * 2
    assert "is off" in onboarding.step(7)["why"] and "is off" in onboarding.step(8)["why"]
    assert onboarding.next["next"] == "nothing"


@pytest.mark.parametrize("state", ["prepared", "moving", "putting_back", "put_back"])
def test_an_app_that_isnt_moved_isnt_taken_over_whatever_the_record_says(taken_over, state):
    taken_over.stopped_at(9)
    taken_over.moves(state)
    assert taken_over.run() == 1
    assert (taken_over.step(6)["answer"], taken_over.next["next"]) == (NOT_DONE, "the takeover")
    assert state in taken_over.step(6)["why"]


def test_a_move_for_another_approval_isnt_this_ones(taken_over):
    taken_over.stopped_at(9)
    taken_over.moves("moved", proposal_fingerprint="2e" * 32)
    taken_over.run()
    assert taken_over.step(6)["answer"] == NOT_DONE


def test_an_instance_that_cant_be_reached_leaves_the_servers_part(onboarding):
    onboarding.stopped_at(9)
    onboarding.server.unreached = {f"{CLIENT}-instance"}
    assert onboarding.run() == 3
    assert onboarding.stands == [DONE] + [COULDNT] * 7
    assert onboarding.next["next"] == NAMES[2]


def test_a_landlord_that_cant_be_reached_leaves_the_instances_part(onboarding):
    onboarding.stopped_at(9)
    onboarding.server.unreached = {"landlord-"}
    assert onboarding.run() == 3
    move = COULDNT if onboarding.takes_over else DONE
    assert onboarding.stands == [DONE, COULDNT, DONE, DONE, DONE, move, COULDNT, DONE]


def test_no_landlord_at_all_is_couldnt_check(onboarding):
    onboarding.stopped_at(9)
    [landlord] = onboarding.server.named("landlord-")
    del onboarding.server.boxes[landlord]
    assert onboarding.run() == 3
    assert (onboarding.stands[1], onboarding.stands[6]) == (COULDNT, COULDNT)


@pytest.mark.parametrize("part", ["Bitwarden", "the login service"])
def test_a_store_or_a_login_service_that_cant_be_reached_leaves_the_rest(onboarding, part):
    onboarding.stopped_at(9)
    if part == "Bitwarden":
        onboarding.world.bitwarden.reason = "the secret made-up couldn't be read"
    else:
        onboarding.keys_answer = False
    assert onboarding.run() == 3
    assert onboarding.stands == [COULDNT] + [DONE] * 7
    assert "whether each account exists" in onboarding.step(1)["why"]


def test_a_record_that_cant_be_read_is_never_done(onboarding, monkeypatch):
    onboarding.stopped_at(9)

    def raises(*_):
        raise UnreadableEntryError("zz-a-row-said")

    monkeypatch.setattr(onboarding.member.member_record, "entries", raises)
    assert onboarding.run() == 3
    assert onboarding.stands == [DONE] * 2 + [COULDNT] * 6
    assert "zz" not in onboarding.said


def test_a_work_that_cant_be_read_is_never_done(onboarding, monkeypatch):
    onboarding.stopped_at(9)

    def raises(*_):
        raise UnreadableEntryError("zz-a-row-said")

    monkeypatch.setattr(onboarding.member.record, "entries", raises)
    assert onboarding.run() == 3
    assert onboarding.stands == [DONE] * 6 + [COULDNT] * 2


def test_an_instance_that_isnt_ready_is_couldnt_check(onboarding):
    onboarding.stopped_at(9)
    onboarding.server.unhealthy.add(f"{CLIENT}-instance")
    assert onboarding.run() == 3
    assert onboarding.stands == [DONE, COULDNT] + [DONE] * 6


def test_a_known_undone_step_outranks_one_that_couldnt_be_checked(onboarding):
    onboarding.stopped_at(8)
    onboarding.keys_answer = False
    assert onboarding.run() == 1
    assert (onboarding.stands[0], onboarding.next["next"]) == (COULDNT, NAMES[1])


def test_a_damaged_note_of_a_restore_is_couldnt_check(created):
    created.stopped_at(9)
    created.restores(DATABASE, sha256="made up")
    assert created.run() == 3
    assert created.step(7)["answer"] == COULDNT


def printed(text):
    return lambda code, output: (code, text)


def changed(key, value):
    """The command's one line with `key` as `value`."""

    def spoil(code, output):
        lines = [json.loads(line) for line in output.splitlines()]
        for line in lines:
            if key in line:
                line[key] = value
        return code, "\n".join(map(json.dumps, lines))

    return spoil


@pytest.mark.parametrize(
    ("command", "spoil", "step"),
    [
        (SHOW, printed(""), 3),
        (SHOW, printed("Traceback"), 3),
        (SHOW, changed("client", "another-client"), 3),
        (SHOW, lambda code, output: (127, ""), 3),
        (MOVE_APP, printed(""), 6),
        (MOVE_APP, changed("client", "another-client"), 6),
        (MOVE_APP, changed("app", {"name": "x", "uuid": "another-app"}), 6),
        (MOVE_APP, changed("state", 1), 6),
        # As Python ends when the landlord's release has no such command.
        (MOVE_APP, lambda code, output: (1, "No module named sds"), 6),
        (KEPT_RESTORES, lambda code, output: (1, "No module named sds"), 7),
        (KEPT_RESTORES, printed(""), 7),
        (KEPT_RESTORES, changed("client", "another-client"), 7),
        (KEPT_RESTORES, changed("restores", {}), 7),
        (KEPT_RESTORES, changed("restores", [{}]), 7),
        (KEPT_RESTORES, changed("damaged", [1]), 7),
        (KEPT_RESTORES, changed("proofs", [{"database": "database-uuid-1"}]), 7),
        (KEPT_RESTORES, lambda code, output: (code, output + output), 7),
    ],
)
def test_a_reply_that_isnt_the_commands_is_couldnt_check(taken_over, command, spoil, step):
    taken_over.stopped_at(9)
    taken_over.server.spoils[command] = spoil
    assert taken_over.run() == 3
    assert taken_over.step(step)["answer"] == COULDNT


@pytest.mark.parametrize("number", [1, 4, 7, 9])
def test_a_run_changes_nothing(onboarding, number):
    onboarding.stopped_at(number)
    before, sent = onboarding.everything(), len(onboarding.world.coolify.sent)
    first = onboarding.run(), onboarding.lines
    assert onboarding.server.changes == []
    assert len(onboarding.world.coolify.sent) == sent
    assert onboarding.everything() == before
    assert (onboarding.run(), onboarding.lines) == first


def test_a_run_by_another_user_or_on_refused_settings_shows_no_step(created, tmp_path):
    assert created.run(user=1000) == 3
    assert created.stands == []
    bad = tmp_path / "bad.toml"
    bad.write_text("made up")
    assert created.run(settings=bad) == 1
    assert created.stands == []


def test_a_member_nobody_proposed_is_at_the_report(created):
    created.stopped_at(9)
    created.run(member="another-member")
    assert (created.stands[2], created.next["next"]) == (NOT_DONE, NAMES[3])
