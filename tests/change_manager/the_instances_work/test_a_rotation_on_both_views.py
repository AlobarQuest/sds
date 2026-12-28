"""The client's instance's own work, a rotation of its secret, in Change Manager through the real
instance: on the client's list and the Warden's, each with its label, and on each one's page of it,
which says what was done, to which secret, and when, and no ID of a secret in the store."""

import pytest

from sds.change_manager.page_text import THE_CLIENTS_INSTANCE, WARDENS_THE_INSTANCE
from sds.change_manager.sign_in_parts import HOME_PATH, WARDENS_PATH
from sds.identity_and_secrets.rotation_call import Step
from sds.orchestrator.stages import Stage
from tests.change_manager.test_pages import Page
from tests.identity_and_secrets.rotation.conftest import SECRET
from tests.instance.web.wardens_read.a_rotation.conftest import (
    ENDINGS,
    holds_a_fingerprint,
    holds_an_id,
    rotated,
)


def page_at(person, path):
    response = person.client.get(path, headers=person.headers)
    assert response.status_code == 200, response.text
    return Page(response.text)


@pytest.mark.parametrize(
    ("viewer", "home", "label"),
    [(0, HOME_PATH, THE_CLIENTS_INSTANCE), (1, WARDENS_PATH, WARDENS_THE_INSTANCE)],
    ids=["the client's", "the Warden's"],
)
@pytest.mark.parametrize("ending", ENDINGS)
def test_a_rotation_is_on_the_list_and_its_own_page_with_its_label(
    record, people, viewer, home, label, ending
):
    flow = rotated(record, ending)
    person = people(flow)[viewer]

    listed = page_at(person, home)
    title = f"Replace SDS's own secret {SECRET}"
    assert title in listed.text and label in listed.text
    assert person.path in listed.links

    shown = page_at(person, person.path).text
    assert f"client-1: {label}" in shown
    made = flow.line_at(Stage.MAKE)
    assert Step.MAKE.value in shown and SECRET in shown and made.at.isoformat() in shown
    for text in (listed.text, shown):
        assert not holds_an_id(text)
        assert not holds_a_fingerprint(text)
