"""Asks the landlord for the client's Change Manager, as the instance: the kit gives this file to
Python's standard input inside the instance's container, where the instance's settings and its
landlord credential are. The ask is the one onboarding makes, and safe to make again (rule 21).

It prints one JSON line, the landlord's answer, and exits 0 for created, 2 for refused, and 3 for
couldn't check."""

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

from sds.identity_and_secrets.landlord_create_change_manager import ChangeManagerAsk
from sds.identity_and_secrets.landlord_create_reply import Create, CreateAnswer
from sds.instance.onboard_member import instances_creates, instances_outbound
from sds.instance.outside_settings import CHANGE_MANAGER_CONTAINER, CHANGE_MANAGER_HOST
from sds.instance.settings import Settings
from sds.instance.the_instances_settings import read_the_instances_settings

EXIT_CODES: Final = {Create.CREATED: 0, Create.REFUSED: 2, Create.COULDNT_CHECK: 3}


def ask(
    settings: Settings,
    create: Callable[[ChangeManagerAsk], CreateAnswer],
    given: argparse.Namespace,
) -> int:
    wanted = ChangeManagerAsk(
        settings.value_of(CHANGE_MANAGER_CONTAINER),
        given.network,
        given.port,
        given.cpu_millicores,
        given.memory_mib,
        (settings.value_of(CHANGE_MANAGER_HOST),),
    )
    answer = create(wanted)
    reason = answer.refusal.value if answer.refusal is not None else answer.reason
    print(json.dumps({"answer": answer.answer.value, "reason": reason}))
    return EXIT_CODES[answer.answer]


def arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="ask_change_manager")
    parser.add_argument("--settings", type=Path, required=True)
    parser.add_argument("--network", required=True)
    for limit in ("--port", "--cpu-millicores", "--memory-mib"):
        parser.add_argument(limit, type=int, required=True)
    return parser.parse_args(argv)


def main(argv: Sequence[str]) -> int:
    given = arguments(argv)
    settings = read_the_instances_settings(given.settings)
    creates = instances_creates(settings, instances_outbound(settings))
    return ask(settings, creates.create_change_manager, given)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
