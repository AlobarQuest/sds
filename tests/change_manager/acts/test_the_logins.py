"""The instance takes each act only from its own person's login, whatever session holds it: the
client's login is refused on the Warden's three acts, and the Warden's on the cancel (rule 26)."""

import pytest

from sds.orchestrator.stages import Stage
from tests.change_manager.acts.test_from_the_page_to_the_record import (
    failed_drafts,
    held,
    stuck,
    under_way,
)


@pytest.mark.parametrize(
    ("act", "make"), [("close", stuck), ("retry", stuck), ("retry", failed_drafts), ("lift", held)]
)
def test_the_clients_login_is_refused_on_each_of_the_wardens_acts(act, make, people, token):
    flow = make()
    before = list(flow.record.kept)
    _client, warden = people(flow, the_wardens_token=token)
    assert warden.post(f"{warden.path}/seen/{len(before)}/{act}").status_code == 403
    assert flow.record.kept == before


def test_the_wardens_login_is_refused_on_the_clients_cancel(people, wardens_token):
    flow = under_way(Stage.MAKE)
    before = list(flow.record.kept)
    client, _warden = people(flow, clients_token=wardens_token)
    assert client.post(f"{client.path}/cancel").status_code == 403
    assert flow.record.kept == before
