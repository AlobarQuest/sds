from sds.checks.areas import AREAS
from sds.orchestrator.stages import FIRST, LAST, ORDER, Stage, following


def test_every_stage_is_an_area_and_in_the_same_order():
    names = [stage.value for stage in ORDER]
    assert [area.name for area in AREAS if area.name in names] == names


def test_no_area_before_the_last_stage_is_missing():
    names = [area.name for area in AREAS]
    assert names[: len(ORDER)] == [stage.value for stage in ORDER]
    assert len(ORDER) == 7


def test_each_stage_but_the_last_has_one_that_follows():
    assert [following(stage) for stage in ORDER[:-1]] == list(ORDER[1:])
    assert (FIRST, LAST) == (Stage.INTAKE, Stage.WATCH_AND_REPORT)
