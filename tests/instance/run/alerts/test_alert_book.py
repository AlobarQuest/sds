"""The book of the runner's alerts: how it checks the path to alert-hub without a false alarm, what
it says of the path, and what it does with an alert raised once elsewhere, such as a server
error's."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.checks.result import Answer
from sds.instance.alert_book import NO_LONGER_FOUND, AlertBook, SentOrOwed
from sds.instance.off_the_loop import Background, NotAnsweredYet, SenderOffTheLoop
from sds.instance.runner_alerts import path_check
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send, SendAnswer

EVERY = timedelta(hours=1)
CHECK = path_check("instance-made-up")
ALERT = Alert(key="k", severity="critical", status="firing", title="t", message="m")


class Hub:
    """Takes each alert while `takes`, and otherwise can't be reached."""

    def __init__(self):
        self.takes = True
        self.sent = []

    def send(self, alert):
        self.sent.append(alert)
        if self.takes:
            return SendAnswer(Send.SENT, outcome="created")
        return SendAnswer(Send.COULDNT_SEND, reason="made-up")


@pytest.fixture
def made_up():
    return Hub()


@pytest.fixture
def book(made_up, clock):
    return AlertBook(made_up, clock, EVERY, CHECK)


def test_the_path_is_checked_once_with_an_alert_that_never_fires(book, made_up):
    assert book.path().answer is Answer.COULDNT_CHECK

    book.end_of_pass()
    book.end_of_pass()

    assert made_up.sent == [CHECK]
    assert CHECK.status == "resolved"
    assert book.path().answer is Answer.PASSED


def test_a_path_that_fails_its_check_is_failed_and_is_checked_again_until_it_works(book, made_up):
    made_up.takes = False
    book.end_of_pass()
    assert book.path().answer is Answer.FAILED

    made_up.takes = True
    book.end_of_pass()
    assert book.path().answer is Answer.PASSED


def test_the_path_is_failed_while_an_alert_isnt_taken(book, made_up):
    made_up.takes = False
    book.send(ALERT)
    assert book.path().answer is Answer.FAILED

    made_up.takes = True
    book.end_of_pass()
    book.end_of_pass()
    assert book.path().answer is Answer.PASSED


def test_an_alert_is_tried_at_most_once_in_a_pass(book, made_up):
    made_up.takes = False
    for _ in range(3):
        assert book.send(ALERT).answer is Send.COULDNT_SEND
    assert made_up.sent == [ALERT]


def test_a_condition_that_closed_before_its_alert_was_taken_is_still_sent_and_then_forgotten(
    book, made_up
):
    made_up.takes = False
    book.send(ALERT)
    book.now_open("group", [ALERT.key], whole=True)
    book.now_open("group", [], whole=True)
    book.end_of_pass()
    made_up.takes = True
    book.end_of_pass()
    assert made_up.sent.count(ALERT) == 2
    assert made_up.sent[-1] == OVER

    book.send(ALERT)
    assert made_up.sent.count(ALERT) == 3


OVER = replace(ALERT, status="resolved", message=NO_LONGER_FOUND)


def test_a_condition_a_whole_look_no_longer_finds_is_resolved_once(book, made_up):
    book.send(ALERT)
    book.now_open("group", [ALERT.key], whole=True)
    book.end_of_pass()
    made_up.sent.clear()

    for _ in range(3):
        book.now_open("group", [], whole=True)
        book.end_of_pass()

    assert made_up.sent == [OVER]


def test_a_resolve_that_isnt_taken_is_tried_again_before_the_condition_is_told_anew(book, made_up):
    book.send(ALERT)
    book.now_open("group", [ALERT.key], whole=True)
    made_up.takes = False
    book.now_open("group", [], whole=True)
    book.end_of_pass()
    made_up.takes = True
    made_up.sent.clear()

    book.send(ALERT)

    assert made_up.sent == [OVER, ALERT]


def test_an_alert_no_part_of_a_pass_was_said_to_hold_is_never_resolved(book, made_up):
    book.owe(ALERT)
    book.end_of_pass()
    book.now_open("group", [], whole=True)
    book.end_of_pass()
    assert OVER not in made_up.sent


def test_a_group_not_looked_at_whole_closes_nothing(book, made_up):
    book.send(ALERT)
    book.now_open("group", [ALERT.key], whole=True)
    book.now_open("group", [], whole=False)
    book.send(ALERT)
    book.end_of_pass()
    assert made_up.sent == [ALERT]


def test_a_sender_that_raises_is_couldnt_send_and_is_tried_again(clock):
    class Raises(Hub):
        def send(self, alert):
            super().send(alert)
            raise OSError("zz-secret")

    hub = Raises()
    book = AlertBook(hub, clock, EVERY)
    answer = book.send(ALERT)
    assert (answer.answer, answer.reason) == (Send.COULDNT_SEND, "the sender raised: OSError")
    book.end_of_pass()
    book.end_of_pass()
    assert hub.sent == [ALERT, ALERT]


def test_a_server_errors_alert_that_isnt_taken_is_sent_by_a_later_pass(book, made_up):
    web = Hub()
    sender = SentOrOwed(web, book)
    sender.send(ALERT)
    book.end_of_pass()
    assert ALERT not in made_up.sent

    web.takes = False
    assert sender.send(ALERT).answer is Send.COULDNT_SEND
    book.end_of_pass()
    book.end_of_pass()
    assert made_up.sent.count(ALERT) == 1


def test_an_alert_refused_as_its_written_goes_as_a_fixed_one_on_the_same_key(book, made_up):
    """Such as one too long: sent again unchanged, it would be refused every time."""

    class Refuses(Hub):
        def send(self, alert):
            super().send(alert)
            if alert.message == "m":
                return SendAnswer(Send.REFUSED, reason="made-up")
            return SendAnswer(Send.SENT, outcome="created")

    hub = Refuses()
    book._sender = hub
    assert book.send(ALERT).answer is Send.SENT
    book.end_of_pass()

    first, instead = hub.sent
    assert first == ALERT
    assert (instead.key, instead.severity, instead.status) == ("k", "critical", "firing")
    assert ALERT.message not in (instead.title, instead.message)
    assert book.path().answer is Answer.PASSED


def test_an_alert_thats_being_sent_now_doesnt_fail_the_path(clock):
    class Asks(Hub):
        def send(self, alert):
            self.during = book.path().answer
            return super().send(alert)

    hub = Asks()
    book = AlertBook(hub, clock, EVERY, CHECK)
    book.end_of_pass()
    book.send(ALERT)
    assert hub.during is Answer.PASSED


def test_the_path_is_checked_again_once_nothing_was_taken_for_its_time(made_up, clock):
    book = AlertBook(made_up, clock, EVERY, CHECK, timedelta(minutes=15))
    book.end_of_pass()
    clock.later(14 * 60)
    book.end_of_pass()
    assert made_up.sent == [CHECK]

    made_up.takes = False
    clock.later(60)
    book.end_of_pass()
    assert made_up.sent == [CHECK] * 2
    assert book.path().answer is Answer.FAILED


def test_a_send_with_no_answer_yet_is_couldnt_check_and_not_failed(clock):
    """The send goes on off the loop, and alert-hub takes it later."""
    waiting = []
    slow = SenderOffTheLoop(Hub(), Background(start=waiting.append, grace=0))
    book = AlertBook(slow, clock, EVERY, CHECK)
    book.send(ALERT)
    book.end_of_pass()
    assert book.path().answer is Answer.COULDNT_CHECK

    # The path's own check is taken first, which doesn't say that the alert was.
    waiting.pop()()
    book.end_of_pass()
    assert book.path().answer is Answer.COULDNT_CHECK

    while waiting:
        waiting.pop(0)()
    book.end_of_pass()
    assert book.path().answer is Answer.PASSED


def test_a_failed_path_stays_failed_while_its_next_check_waits_for_an_answer(clock):
    failed = SendAnswer(Send.COULDNT_SEND, reason="made-up")
    waits = NotAnsweredYet(Send.COULDNT_SEND, reason="made-up")
    answers = [failed, waits, waits, SendAnswer(Send.SENT, outcome="created")]

    class Slow:
        def send(self, alert):
            return answers.pop(0)

    book = AlertBook(Slow(), clock, EVERY, CHECK)
    said = []
    for _ in range(4):
        book.end_of_pass()
        said.append(book.path().answer)
    assert said == [Answer.FAILED] * 3 + [Answer.PASSED]


def test_a_path_whose_every_send_fails_slowly_is_failed(clock):
    """Each send ends after the loop has gone on, so no pass sees one end."""
    waiting = []
    hub = Hub()
    slow = SenderOffTheLoop(hub, Background(start=waiting.append, grace=0))
    book = AlertBook(slow, clock, EVERY, CHECK)
    hub.takes = False
    book.end_of_pass()
    assert book.path().answer is Answer.COULDNT_CHECK
    for _ in range(3):
        waiting.pop()()
        book.end_of_pass()
        assert book.path().answer is Answer.FAILED

    hub.takes = True
    waiting.pop()()
    book.end_of_pass()
    assert book.path().answer is Answer.PASSED
