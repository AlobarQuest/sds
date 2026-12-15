"""Rule 26, the write ask's part: another part that asks to write files into a launch gets back
only the answer, which offers no public attribute or method that gives the landlord credential."""

import pytest

from sds.identity_and_secrets.landlord_launch_write import Write, WriteAnswer
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL


@pytest.mark.usefixtures("launched")
def test_rule_26_a_write_answer_offers_nothing_that_gives_the_credential(write):
    answer = write()
    assert answer.answer is Write.WRITTEN
    public = {name for name in dir(answer) if not name.startswith("_")}
    assert public == set(WriteAnswer.__dataclass_fields__)
    assert public == {"answer", "path", "refusal", "reason"}
    for name in public:
        assert CREDENTIAL not in repr(getattr(answer, name))
