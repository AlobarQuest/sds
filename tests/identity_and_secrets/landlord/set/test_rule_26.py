"""Rule 26, the set ask's part: another part that asks for a set gets back only the answer.

A set's answer offers no public attribute or method that gives the landlord credential, nor the
value that was set.
"""

from sds.identity_and_secrets.landlord_set import SetAnswer, SetVariable
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL
from tests.identity_and_secrets.landlord.set.conftest import VALUE


def test_rule_26_a_set_answer_offers_nothing_that_gives_the_credential_or_the_value(set_variable):
    answer = set_variable()
    assert answer.answer is SetVariable.SET
    public = {name for name in dir(answer) if not name.startswith("_")}
    assert public == {"answer", "resource", "name", "refusal", "reason"}
    for name in public:
        assert CREDENTIAL not in repr(getattr(answer, name))
        assert VALUE not in repr(getattr(answer, name))
    assert set(SetAnswer.__dataclass_fields__) == public
