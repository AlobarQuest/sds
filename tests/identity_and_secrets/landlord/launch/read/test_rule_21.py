"""Rule 21, the read-out ask's part: asking again does no harm.

Reading changes nothing in a launch, so asking again while nothing runs in it answers the same
files. Each ask sends its own POST and reads the placed credential once; the caller keeps nothing
between asks.
"""

import pytest

from sds.identity_and_secrets.landlord_launch_read import ReadOut
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH
from tests.identity_and_secrets.landlord.launch.read.conftest import EVERY_KIND

pytestmark = pytest.mark.usefixtures("started")


def test_rule_21_asking_twice_answers_the_same_files_from_two_posts(read, landlord):
    landlord.files = EVERY_KIND
    sent = len(landlord.sent)
    first, second = read(), read()
    assert first.answer is ReadOut.READ
    assert second == first
    assert [each.method for each in landlord.sent[sent:]] == ["POST", "POST"]


def test_rule_21_the_placed_credential_is_read_once_for_each_ask(read, placed):
    reads = placed.reads
    read()
    assert placed.reads == reads + 1
    read()
    assert placed.reads == reads + 2


def test_rule_21_asking_again_after_running_reads_the_files(read, landlord):
    landlord.files = EVERY_KIND
    landlord.answer(reply(RUNNING_STATUS, {"launch": LAUNCH}))
    assert read().answer is ReadOut.RUNNING
    assert read().answer is ReadOut.READ


def test_rule_21_asking_again_after_no_answer_is_sent_again(read, landlord):
    landlord.raises = TimeoutError("timed out")
    assert read().answer is ReadOut.COULDNT_CHECK
    landlord.raises = None
    assert read().answer is ReadOut.READ


def test_rule_21_the_caller_holds_no_secrets_value_after_a_read(caller, read):
    read()
    assert not any(isinstance(each, SecretValue) for each in vars(caller).values())
