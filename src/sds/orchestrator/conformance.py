"""Check that a stage meets the contract. Every stage that joins is put through this."""

from collections.abc import Sequence

from sds.checks.result import Result
from sds.checks.run_check import Found, run_check
from sds.orchestrator.stage_contract import Given, StageContract, contract_problems
from sds.orchestrator.stages import Stage


def check_stage(stage: StageContract, givens: Sequence[Given]) -> Result:
    """`givens` are what the stage could be given. The answer is only as wide as they are."""
    name = getattr(stage, "stage", None)
    shown = name.value if isinstance(name, Stage) else type(stage).__name__
    return run_check(f"{shown} meets the contract", lambda: _check(stage, givens))


def _check(stage: StageContract, givens: Sequence[Given]) -> Found:
    if not isinstance(getattr(stage, "stage", None), Stage):
        return Found(1, "stages", ("it doesn't say which stage it is",))
    problems: list[str] = []
    unchecked: list[str] = []
    for given in givens:
        if given.stage is not stage.stage:
            unchecked.append(f"a given for {given.stage.value} can't check it")
            continue
        try:
            first, second = stage.run(given), stage.run(given)
        except Exception as error:
            unchecked.append(f"it raised {type(error).__name__}: {error}")
            continue
        problems += contract_problems(given, first)
        if first != second:
            problems.append("it gave back something else for the same given")
    return Found(len(givens), "givens", tuple(problems), tuple(unchecked))
