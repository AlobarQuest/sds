"""The cases `next_move` refuses before the client's acceptance, each by name with `next_move`'s
message, in one home for the tests that set them up on a place and on a record (build quality 1)."""

from sds.orchestrator.kind_of_work import APPROVED_BY

MESSAGES = {
    "no done line at Decide": "Verify was reached without a done line at Decide",
    "a candidate and nothing checked": "Make made a candidate and Verify checked nothing",
    "approval unread": APPROVED_BY.unread,
}
