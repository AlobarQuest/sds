"""Rule 37, for a long attempt: each attempt, a stopped one included, counts once against the
attempts, and each send once against the cost."""

import threading

from sds.orchestrator.stop import Switch
from tests.make.change.conftest import DONE, WRITE, Model

COST = 4


def test_rule_37_a_stopped_attempt_and_its_cost_are_counted_once(long_flow):
    model = Model(WRITE, WRITE, DONE, cost=COST)
    flow = long_flow(model)
    model.send = flow.gate.holds(model.send)
    flow.start_an_attempt()
    flow.runner.one_pass()
    flow.stop.script = lambda stage: Switch.STOPPED
    flow.finish_the_attempt()
    for _ in range(3):
        flow.runner.one_pass()

    assert len(flow.attempts_asked()) == 1
    assert (flow.place().model_calls, flow.place().cost) == (1, COST)

    flow.stop.script = lambda stage: Switch.CLEAR
    flow.passes_until_it_leaves_make()

    assert len(model.sent) == 3
    assert (flow.place().model_calls, flow.place().cost) == (2, 3 * COST)


def test_rule_37_a_stop_between_the_step_and_the_first_send_spends_nothing(long_flow):
    model = Model(DONE)
    flow = long_flow(model)

    def set_once_the_attempt_starts(stage):
        on_the_loop = threading.current_thread() is threading.main_thread()
        return Switch.CLEAR if on_the_loop else Switch.STOPPED

    flow.stop.script = set_once_the_attempt_starts
    flow.runner.one_pass()
    flow.threads.join()

    assert model.sent == []
    assert (flow.place().model_calls, flow.place().cost) == (1, 0)
