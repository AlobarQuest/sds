"""Make for a dependency update in round 2, rebuilt because the default branch moved after Verify in
round 1: round 1's record as the conveyor writes it, through Release's failed line, and Make's moves
in round 2, whose head read reads a head that isn't round 1's base.

Round 2's commit, its branch, and its write's answer are written out here.
"""

import pytest

from sds.modules.github.round_write import RoundWrite, RoundWriteAnswer
from tests.make.stage.conftest import FILES, rebuilt_round_2

NEW_HEAD = "c" * 40
NEW_COMMIT = "d" * 40
ROUND_1_BRANCH = "sds/99d2830c643b77c35208/round-1"
ROUND_2_BRANCH = "sds/99d2830c643b77c35208/round-2"
WRITTEN = RoundWriteAnswer(
    RoundWrite.WRITTEN, commit=NEW_COMMIT, branch=ROUND_2_BRANCH, files=FILES
)


@pytest.fixture
def rebuilt():
    """Work at Make in round 2, rebuilt because the default branch moved, with nothing asked yet in
    round 2: its head read reads `NEW_HEAD`."""
    return rebuilt_round_2(NEW_HEAD)
