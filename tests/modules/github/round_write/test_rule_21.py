"""Rule 21, the round's write: asking again is safe. The files are read out again while the launch
stands, and a second write of the same tree finds the round already there."""

from sds.modules.github.round_write import RoundWrite, write_round_from_launch
from tests.modules.github.branch.conftest import BASE, COMMIT, HELLO, TREE, Round
from tests.modules.github.round_write.conftest import (
    ASKED,
    LAUNCH,
    StandInReadOut,
    blobs,
    read,
)


def test_rule_21_asking_twice_reads_twice_and_the_second_write_is_already_there(
    branch_writer, github
):
    Round.ready(github)
    github.on(Round.BLOBS, *blobs(b"", HELLO, b"", HELLO))
    github.on(Round.REFS, Round.created(Round.ref(COMMIT)), Round.refused(422))
    Round.on_head(github, COMMIT, TREE, BASE)
    read_out = StandInReadOut([read()])
    first = write_round_from_launch(ASKED, read_out, branch_writer)
    second = write_round_from_launch(ASKED, read_out, branch_writer)
    assert (first.answer, second.answer) == (RoundWrite.WRITTEN, RoundWrite.ALREADY_THERE)
    assert (second.commit, second.branch, second.files) == (first.commit, first.branch, first.files)
    assert read_out.asked == [LAUNCH, LAUNCH]
    assert len(Round.ref_requests(github)) == 2
