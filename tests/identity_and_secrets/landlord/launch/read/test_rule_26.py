"""Rule 26, the read-out ask's part: another part that asks to read a launch's changed files out
gets back only the answer, which offers no public attribute or method that gives the landlord
credential."""

import pytest

from sds.identity_and_secrets.landlord_launch_read import ReadAnswer, ReadOut
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL
from tests.identity_and_secrets.landlord.launch.read.conftest import EVERY_KIND


@pytest.mark.usefixtures("started")
def test_rule_26_a_read_answer_offers_nothing_that_gives_the_credential(read, landlord):
    landlord.files = EVERY_KIND
    answer = read()
    assert answer.answer is ReadOut.READ
    public = {name for name in dir(answer) if not name.startswith("_")}
    assert public == set(ReadAnswer.__dataclass_fields__)
    assert public == {"answer", "files", "unwritable", "refusal", "reason"}
    for name in public:
        assert CREDENTIAL not in repr(getattr(answer, name))
