"""Which of the two applications of an app's move to the landlord's build the hosting still has.
Each run of `move_build` looks once, before it does anything, and goes by this alone: one that's
deleted while a run goes on ends that run as couldn't check, and the next run finds it gone.

Gone is only what the hosting says is gone (`Hosting.has_app`). When it can't say, the run is
couldn't check, and nothing is changed.

What each command does by it, in each state that the move's record can be in:

| Gone | `move` | `put-back` |
|---|---|---|
| neither | goes on, or says it's done | goes on, or says it's done |
| the new one | refused: run `put-back`. From `back`, it makes another | goes back to the old one |
| the old one | has the new one take over, or says it's done | refused: there's no way back |
| both | refused | refused |
"""

from dataclasses import dataclass

from sds.landlord.build_move_steps import BuildMoveSteps
from sds.landlord.move_checks import MoveRefused


@dataclass(frozen=True)
class Left:
    """`has_old` is whether the old application is there. `new` is the new one's uuid when it's
    there, and `new_is_gone` whether it was made and isn't there any more."""

    has_old: bool
    new: str | None
    new_is_gone: bool


def what_is_left(doing: BuildMoveSteps) -> Left:
    """`MoveRefused` when neither is there: no command can bring the app back then."""
    hosting, old, new = doing.steps.landlord.hosting, doing.move.old, doing.move.new
    has_old = hosting.has_app(old)
    if new is None and not has_old:
        # A create whose answer was never read may have made one, and it's all there is.
        new = doing.new_one()
    has_new = new is not None and hosting.has_app(new)
    if not has_old and not has_new:
        raise MoveRefused(
            f"the hosting has neither application of the app's move, {old} or a new one, so no"
            " command can bring the app back"
        )
    return Left(has_old, new if has_new else None, new is not None and not has_new)
