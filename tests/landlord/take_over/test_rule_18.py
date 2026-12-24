"""Rule 18, the takeover's part: what a client already holds is never listed or backed up for
another, by the landlord's own list and records alone, and every refusal comes before any backup."""

import pytest

from sds.checks.result import Answer
from sds.landlord.created import DATABASE as A_DATABASE
from sds.landlord.created import created_record
from tests.landlord.conftest import LIST, record_table
from tests.landlord.take_over.conftest import DATABASE


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"app": "appuuidb1"}, "the app appuuidb1 is another client's"),
        ({"databases": ("dbuuidb1",)}, "the database dbuuidb1 is another client's"),
        ({"databases": ("recorduuidb1",)}, "the database recorduuidb1 is another client's"),
        ({"app": "appuuida1"}, "already on this client's list"),
        ({"databases": (DATABASE, "dbuuida1")}, "already on this client's list"),
        ({"client": "client-z"}, "doesn't name the client"),
    ],
)
def test_rule_18_what_a_client_holds_is_refused(taking, given, said):
    list_file = taking.state.parent / "clients.toml"
    list_file.write_text(LIST + record_table("client-b"))
    assert said in taking.refused(**given)


def test_rule_18_what_was_made_for_a_client_no_longer_listed_is_refused(taking):
    record = created_record("client-gone", A_DATABASE, DATABASE, 1, 1)
    taking.landlord.launches.journal.write_created("gone-database", record)
    assert "another client's" in taking.refused()


def test_rule_18_with_no_good_list_its_couldnt_check(taking):
    (taking.state.parent / "clients.toml").write_text("not a list")
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "who holds what" in result.reason
    assert (taking.objects, taking.docker.executed) == ({}, [])
