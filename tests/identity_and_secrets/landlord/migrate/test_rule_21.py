"""Rule 21, the migration run's part: asking again is safe. Each ask sends the same ask id, which
the landlord answers with its first reply and runs nothing again (the contract,
`landlord_migrate`)."""

from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.migrate.conftest import ASKED, RUN, ran


def test_rule_21_asking_again_sends_the_same_ask_id(migrations, landlord):
    landlord.answer(reply(200, ran()), reply(200, ran()))
    assert migrations.migrate(RUN) == migrations.migrate(RUN)
    assert [sent.json for sent in landlord.sent] == [ASKED] * 2
