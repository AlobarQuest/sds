"""Rule 30, the migration run's part: the landlord's reply is checked whole before it's used.
Anything not of the contract is couldn't check, and the landlord's text never reaches a reason."""

import pytest

from sds.identity_and_secrets.landlord_migrate import Migrate
from sds.identity_and_secrets.outbound import NoAnswer
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.migrate.conftest import ASK_ID, DATABASE, RUN, ran

MARKER = "zz-migrate-marker"


@pytest.mark.parametrize(
    "status, body",
    [
        (200, ran(resource="another-database")),
        (200, ran(ask_id="another-ask")),
        (200, ran(extra=MARKER)),
        (200, ran(output=MARKER)),
        (200, {"resource": DATABASE, "ask_id": ASK_ID}),
        (200, ran(exit_code=-1)),
        (200, ran(exit_code=256)),
        (200, ran(exit_code=True)),
        (200, ran(exit_code="0")),
        (200, [MARKER]),
        (200, b"not json " + MARKER.encode()),
        (202, ran()),
        (403, {"refused": MARKER}),
        (403, {"refused": "not_postgres"}),
        (403, {"refused": "not_a_name"}),
        (403, {"refused": "not_on_the_list", "extra": MARKER}),
        (500, {"error": MARKER}),
    ],
)
def test_rule_30_a_migration_reply_not_of_the_contract_is_couldnt_check(
    migrations, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = migrations.migrate(RUN)
    assert answer.answer is Migrate.COULDNT_CHECK
    assert (answer.exit_code, answer.refusal) == (None, None)
    assert MARKER not in answer.reason


def test_rule_30_no_answer_is_couldnt_check(migrations, landlord):
    landlord.raises = NoAnswer("the request got no answer: TimeoutError")
    assert migrations.migrate(RUN).answer is Migrate.COULDNT_CHECK
