"""Rule 7, the Warden's close of held work inside the limit (HQ decision D-156): the close adds one
`Closed`, by the Warden, and no approval, answer, or directive; and nothing after it writes the
client's answer."""

from sds.intake.answers import STORED
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Accepted, Answered, Closed, NotAccepted


def test_rule_7_the_close_of_held_work_adds_only_the_wardens_closed(held, flow, close):
    before = list(flow.record.kept)
    assert close() == STORED
    after = flow.record.kept
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Closed
    assert added.by.kind is ActorKind.WARDEN


def clients_answers(flow):
    return [e for e in flow.record.kept if isinstance(e, (Answered, Accepted, NotAccepted))]


def test_rule_7_nothing_after_the_close_writes_the_clients_answer(held, flow, close, lift):
    answers = clients_answers(flow)
    assert close() == STORED
    assert lift() == STORED
    held.run()
    assert clients_answers(flow) == answers
