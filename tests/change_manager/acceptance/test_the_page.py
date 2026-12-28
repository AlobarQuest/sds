"""The work's page shows the acceptance section after "Where it stands" only when the client may
accept the round: a form to accept, and one not to accept with a reason box, each posting to the
round's acceptance path. When they can't, it shows fixed text for a round already answered and for
a fact that couldn't be read, and nothing for the rest. The works list marks such work as waiting.
"""

import time
from urllib.parse import quote

import pytest

from sds.change_manager.acceptance_form import ACCEPTANCE
from sds.change_manager.answer_form import REASON
from sds.change_manager.own_pages import link_to
from sds.change_manager.page_text import (
    ACCEPT,
    ACCEPTANCE_HEADING,
    CANT_ACCEPT_TEXT,
    NO_LINK,
    NOT_ACCEPT,
    WAITING,
    WHERE_IT_STANDS,
)
from sds.change_manager.pages import acceptance_path, work_page
from sds.change_manager.reading import Work, one_work_of
from sds.change_manager.sign_in_parts import HOME_PATH, WORKS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.instance.web import wire
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.cancelling import CouldntRead
from tests.change_manager.acceptance.conftest import AT_THE_GATE, Forms
from tests.change_manager.conftest import WORK

MARKED = "made-up <b>\"marked\" & 'quoted'</b>"
SHOWN = {CantAccept.ANSWERED.name, CouldntRead.__name__}


@pytest.fixture
def session(sessions, token):
    return sessions.begin(token, int(time.time()) + 600)


@pytest.fixture
def page_of(change_manager, instance, read_body, session):
    """The work's page, its place set to `place`, and its name to `work`."""

    def got(place, work=WORK):
        read_body[wire.WORKS][0][wire.PLACE] = place
        read_body[wire.WORKS][0][wire.WORK] = work
        instance.replies(200, read_body)
        change_manager.cookies.clear()
        response = change_manager.get(
            link_to(work), headers={"Cookie": f"{SESSION_COOKIE}={session}"}
        )
        assert response.status_code == 200
        return response

    return got


def cant_accept(refusal):
    return AT_THE_GATE | {wire.MAY_ACCEPT: False, wire.REFUSAL: refusal}


def test_work_the_client_may_accept_has_both_forms_after_where_it_stands(page_of):
    response = page_of(AT_THE_GATE | {wire.ROUND: 2})
    page = Forms(response.text)
    action = f"{WORKS_PATH}/{quote(WORK, safe='')}/rounds/2/acceptance"
    accept, not_accept = page.acceptance_forms()
    assert accept == {
        "action": action,
        "inputs": [{"type": "hidden", "name": ACCEPTANCE, "value": wire.ACCEPT}],
    }
    assert not_accept["action"] == action
    [hidden, box] = not_accept["inputs"]
    assert hidden == {"type": "hidden", "name": ACCEPTANCE, "value": wire.NOT_ACCEPT}
    assert box["name"] == REASON
    assert page.text.index(WHERE_IT_STANDS) < page.text.index(ACCEPTANCE_HEADING)
    assert ACCEPT in page.text
    assert NOT_ACCEPT in page.text


def test_the_acceptance_path_is_the_works_link_and_the_round():
    assert acceptance_path("/works/a", 3) == "/works/a/rounds/3/acceptance"


@pytest.mark.parametrize("refusal", sorted(SHOWN))
def test_a_round_answered_or_a_fact_unread_says_so_in_fixed_text(page_of, refusal):
    response = page_of(cant_accept(refusal))
    page = Forms(response.text)
    assert page.acceptance_forms() == []
    assert CANT_ACCEPT_TEXT[refusal] in page.text
    assert ACCEPTANCE_HEADING in page.text
    assert refusal not in page.text


@pytest.mark.parametrize(
    "refusal",
    [*(one.name for one in CantAccept if one.name not in SHOWN), "MADE_UP_REFUSAL"],
)
def test_every_other_refusal_shows_no_section(page_of, refusal):
    response = page_of(cant_accept(refusal))
    page = Forms(response.text)
    assert page.acceptance_forms() == []
    assert ACCEPTANCE_HEADING not in page.text
    assert refusal not in page.text


def test_work_not_in_the_flow_shows_no_section(page_of):
    page = Forms(page_of(None).text)
    assert page.acceptance_forms() == []
    assert ACCEPTANCE_HEADING not in page.text


def test_the_fixed_text_is_held_by_the_names_the_read_gives():
    assert set(CANT_ACCEPT_TEXT) == SHOWN
    assert all(text.strip() for text in CANT_ACCEPT_TEXT.values())


def test_work_with_no_link_shows_no_link_in_place_of_the_forms(work_body):
    work_body[wire.WORK] |= {wire.PLACE: AT_THE_GATE, wire.WORK: "."}
    work = one_work_of(work_body, ".")
    assert isinstance(work, Work)
    page = Forms(bytes(work_page(work).body).decode())
    assert page.acceptance_forms() == []
    assert ACCEPTANCE_HEADING in page.text
    assert NO_LINK in page.text


def test_a_work_name_with_markup_is_escaped_in_the_forms(page_of):
    response = page_of(AT_THE_GATE, MARKED)
    assert "<b>" not in response.text
    link = link_to(MARKED)
    assert link is not None
    actions = [form["action"] for form in Forms(response.text).acceptance_forms()]
    assert actions == [acceptance_path(link, 1)] * 2


def test_the_works_list_marks_work_the_client_may_accept_as_waiting(
    change_manager, instance, read_body, session
):
    def listed(place):
        read_body[wire.WORKS][0][wire.PLACE] = place
        instance.replies(200, read_body)
        change_manager.cookies.clear()
        response = change_manager.get(HOME_PATH, headers={"Cookie": f"{SESSION_COOKIE}={session}"})
        return Forms(response.text).text

    version = read_body[wire.WORKS][0][wire.VERSIONS][0]
    version[wire.MAY_ANSWER] = False
    version[wire.REFUSAL] = "DECIDED"
    assert WAITING in listed(AT_THE_GATE)
    assert WAITING not in listed(cant_accept(CantAccept.FINISHED.name))
    assert WAITING not in listed(None)
