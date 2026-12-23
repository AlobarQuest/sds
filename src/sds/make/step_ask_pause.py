"""The pause before each later ask of a launch's step that's still running: the install's, and the
round's write's, which the GitHub module answers running while the launch's step runs (rule 21).

The wiring wraps the secret store module's station and the GitHub module's in
`sds.orchestrator.paused_reads.PausedReads`, pausing only the asks `is_a_later_ask_of_a_step`
names. The first ask is asked at once, and so are its tries. Each later ask, and each of its tries,
waits this pause from when it was first asked. So while a step runs it's asked at most once a pause:
one that ends within its time limit answers after at most one ask, and one more for each pause, or
part of one, in that limit. Only the first ask's own couldn't check adds to that, by at most
`TRIES - 1`. Without a pause, only Make's time limit would bound the asks, and each is two entries
on the record.

It has no default: an instance doesn't start without it (rule 20). Zero asks at once, with no such
bound. Its ceiling is five minutes, so a value can't hold a finished step back for longer than that
(rule 32). `check_the_step_ask_pause_fits` refuses at the instance's start a pause that doesn't fit
Make's time limit, or the launch's, naming the settings.

A command a model runs isn't asked this way: the model loop waits for it off the runner's loop, and
adds no entry for an ask (`sds.make.model_loop`).
"""

from typing import Final

from sds.instance.kinds import WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError
from sds.make.launch_settings import INSTALL_TIME_LIMIT, LAUNCH_TIME_LIMIT
from sds.make.names import ASKED_WHILE_RUNNING
from sds.make.still_running import is_a_later_ask
from sds.orchestrator.calls import Asked
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES

STEP_ASK_PAUSE_HIGHEST: Final = 5 * 60

STEP_ASK_PAUSE: Final = WholeNumber(
    name="make_step_ask_pause",
    meaning=(
        "The seconds each ask after the first of a launch's step that's still running waits before"
        " it's asked, at Make."
        " Zero asks at once."
    ),
    lowest=1,
    highest=STEP_ASK_PAUSE_HIGHEST,
    zero_allowed=True,
)

_MAKES: Final = TIME_LIMIT_SETTING_OF[Stage.MAKE]


def check_the_step_ask_pause_fits(settings: Settings) -> None:
    """The `TRIES` pauses of one later ask of each call asked while it's running are below Make's
    limit, and one pause of each, after an install that took its whole time limit, ends before the
    launch does; or a refusal naming the settings. A launch removed during a pause would lose what
    its step did. An install's limit that alone isn't below the launch's is refused by its own
    check."""
    pause = settings.value_of(STEP_ASK_PAUSE)
    calls = len(ASKED_WHILE_RUNNING)
    problems: list[str] = []
    if calls * TRIES * pause >= settings.value_of(_MAKES):
        problems.append(f"{STEP_ASK_PAUSE.name}: {calls * TRIES} pauses aren't below {_MAKES.name}")
    install, launch = settings.value_of(INSTALL_TIME_LIMIT), settings.value_of(LAUNCH_TIME_LIMIT)
    if install < launch <= install + calls * pause:
        problems.append(
            f"{STEP_ASK_PAUSE.name}: {calls} pauses and {INSTALL_TIME_LIMIT.name} aren't below"
            f" {LAUNCH_TIME_LIMIT.name}"
        )
    if problems:
        raise SettingsRefusedError(tuple(problems))


def is_a_later_ask_of_a_step(asked: Asked, /) -> bool:
    """Whether `asked` is an ask after the first of Make's install or of its round's write, or a
    try of one."""
    return asked.stage is Stage.MAKE and any(
        is_a_later_ask(asked.call.name, name) for name in ASKED_WHILE_RUNNING
    )
