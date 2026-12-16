"""The advisory a security patch fixes, as a proposal version holds it (house rule 7): the reporting
module writes it from the fact's values, and the fingerprint covers it."""

from dataclasses import replace

import pytest

from sds.propose.advisory import Advisory
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION, VERSION_WITH_A_DEPENDENCY

ADVISORY = Advisory(ids=("1096302", "1097140"), vulnerable="<4.17.21 || >=5.0.0 <5.0.1")


def test_a_version_holds_no_advisory_unless_its_given_one():
    assert VERSION.advisory is None
    assert VERSION.content()["advisory"] is None


def test_its_content_is_the_ids_and_the_range():
    assert ADVISORY.content() == {
        "ids": ["1096302", "1097140"],
        "vulnerable": "<4.17.21 || >=5.0.0 <5.0.1",
    }


def test_the_fingerprint_covers_the_advisory():
    with_one = replace(VERSION_WITH_A_DEPENDENCY, advisory=ADVISORY)
    assert fingerprint(with_one) != fingerprint(VERSION_WITH_A_DEPENDENCY)


@pytest.mark.parametrize(
    ("ids", "vulnerable"),
    [((), "<1.0.0"), (("1", "1"), "<1.0.0"), ((" ",), "<1.0.0"), (["1"], "<1.0.0"), (("1",), "^1")],
    ids=["no id", "an id twice", "a blank id", "ids not a tuple", "a range not read"],
)
def test_an_advisory_that_isnt_whole_is_refused(ids, vulnerable):
    with pytest.raises(ValueError, match="advisory"):
        Advisory(ids=ids, vulnerable=vulnerable)
