"""The read route's place for a record SDS's own stages don't write, where `next_move` refuses
before the client's acceptance: the client may not accept, and the refusal is `CouldntRead` by its
class name alone (D-132; build quality 2). The records are the path's, seeded entry by entry.
"""

import pytest

from sds.orchestrator.cancelling import CouldntRead
from tests.decide.conftest import requested
from tests.instance.web.client_paths.reading.conftest import place_of
from tests.release.acceptance.conftest import UNJUDGED, seed


@pytest.mark.parametrize("case", UNJUDGED, ids=UNJUDGED.keys())
def test_a_record_sds_cant_judge_may_not_be_accepted_and_names_couldnt_read(
    read_one, make_flow, case
):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    seed(flow, UNJUDGED[case])
    place = place_of(read_one, "work-a")
    assert (place["may_accept"], place["refusal"]) == (False, CouldntRead.__name__)
