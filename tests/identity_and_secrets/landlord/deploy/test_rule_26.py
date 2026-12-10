"""Rule 26, the deploy ask's part: another part that asks for a deploy gets back only the answer.

A deploy's answer offers no public attribute or method that gives the landlord credential.
"""

from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL


def test_rule_26_a_deploy_answer_offers_nothing_that_gives_the_credential(deploy):
    answer = deploy()
    assert answer.answer is Deploy.STARTED
    public = {name for name in dir(answer) if not name.startswith("_")}
    assert public == {"answer", "resource", "commit", "refusal", "reason"}
    for name in public:
        assert CREDENTIAL not in repr(getattr(answer, name))
    assert set(DeployAnswer.__dataclass_fields__) == public
