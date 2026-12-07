"""The cases `next_move` refuses before the client's acceptance, each by name with `next_move`'s
message, in one home for the tests that set them up on a place and on a record (build quality 1)."""

from sds.orchestrator.accepting import A_CANDIDATE_AND_NOTHING_CHECKED, no_done_line_at_decide
from sds.orchestrator.kind_of_work import APPROVED_BY
from sds.orchestrator.stages import Stage

MESSAGES = {
    "no done line at Decide": no_done_line_at_decide(Stage.VERIFY),
    "a candidate and nothing checked": A_CANDIDATE_AND_NOTHING_CHECKED,
    "approval unread": APPROVED_BY.unread,
}
