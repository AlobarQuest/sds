"""`main`, the console script `sds-readiness`: what SDS needs from an app, before its client has an
instance (rules 23 and 30). It needs no instance, landlord, record, or credential:

    sds-readiness --clone <folder> --out <another folder> [--address app.example.com]

`--clone` is a fresh `git clone` of the app's repository, and `--address` the host the app is
deployed at, if it is. It only reads: it runs nothing in the clone and changes nothing there
(`clone`), and asks the address three things, as the instance does: its running commit, its health,
and whether plain HTTP is redirected to HTTPS. Each read has the instance's limits and follows no
redirect.

It writes two files to `--out`, which can't be in the clone, and never over a file that's there:

- `DRAFT`, a draft of the file `sds-onboard` takes (`draft_footprint`);
- `REPORT`, whether SDS serves this kind of app, then each feature's checklist
  (`readiness_checklist`).

No value of a setting or a secret, and no other text of the app's, is in either, or in a log line.

It ends in one JSON log line on stdout, with each answer and how many questions the draft has. It
exits 0 when SDS serves this kind of app, 2 when it doesn't, or when what it was given is refused,
and 3 when that couldn't be checked. A 0 says nothing of the features: the checklist does.
"""

import argparse
import os
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Final

import structlog

from sds.change_manager.run import PORT as CHANGE_MANAGER_PORT
from sds.checks.result import Answer
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Outbound, address
from sds.instance.clone import NotACloneError, clone_at
from sds.instance.json_logs import configure_logging
from sds.members_and_directives.draft_footprint import draft_footprint
from sds.members_and_directives.found_in_app import facts_in
from sds.members_and_directives.readiness_checklist import AppReads, checklist_of, checklist_text
from sds.modules.health.reader import HealthReader
from sds.modules.https_redirect.reader import read_redirect
from sds.modules.running_commit.reader import RunningCommitReader

LOG = structlog.get_logger(__name__)

DRAFT: Final = "footprint.toml"
REPORT: Final = "readiness.md"
# The seconds one request to the app may take in all, as an instance's `read_timeout` says.
TIMEOUT: Final = 10.0
# The most characters DNS takes in a name (RFC 1035, section 2.3.4), and in each part between dots.
LONGEST_HOST: Final = 253
LONGEST_LABEL: Final = 63

SERVED: Final = 0
REFUSED: Final = 2
COULDNT_CHECK: Final = 3
EXIT_CODES: Final = {
    Answer.PASSED: SERVED,
    Answer.FAILED: REFUSED,
    Answer.COULDNT_CHECK: COULDNT_CHECK,
}


class RefusedError(ValueError):
    """What the command was given is refused. The message repeats none of it."""


def the_apps_reads() -> AppReads:
    """The instance's own readers, through its outbound guard. Building them reaches nothing."""
    outbound = Outbound(https_sender(), sleep=time.sleep)
    return AppReads(
        lambda host, path: RunningCommitReader(host, path, outbound, timeout=TIMEOUT).read(),
        lambda host, path: HealthReader(host, path, outbound, timeout=TIMEOUT).read(),
        partial(read_redirect, timeout=TIMEOUT),
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    reads: Callable[[], AppReads] = the_apps_reads,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    parser = argparse.ArgumentParser(
        prog="sds-readiness", description="Say what SDS needs from an app, and draft its footprint."
    )
    parser.add_argument("--clone", type=Path, required=True, help="a fresh clone of the app")
    parser.add_argument("--out", type=Path, required=True, help="the folder to write to")
    parser.add_argument("--address", help="the host the app is deployed at, if it is")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        host = _host(arguments.address)
        clone = clone_at(arguments.clone)
        draft_file, report_file = _files(arguments.out, clone.root)
        sources = clone.sources()
        facts = facts_in(clone, sources.files, sources.whole)
        draft = draft_footprint(
            facts,
            branch=clone.branch,
            repository=clone.repository,
            host=host,
            change_manager_port=CHANGE_MANAGER_PORT,
        )
        checklist = checklist_of(clone, clone.head, facts, host, reads(), now())
        arguments.out.mkdir(parents=True, exist_ok=True)
        _write(draft_file, draft.text)
        _write(report_file, checklist_text(checklist, facts, draft.questions))
    except (RefusedError, NotACloneError) as refusal:
        # Not swallowed: refused, logged in the refusal's own words, which repeat nothing given.
        LOG.error("the readiness report is refused", reason=str(refusal))
        return REFUSED
    except OSError as error:
        # Not swallowed: refused, logged by the error's type alone.
        why = f"a file or folder can't be used: {type(error).__name__}"
        LOG.error("the readiness report is refused", reason=why)
        return REFUSED
    LOG.info(
        "the readiness report is written",
        kind=checklist.kind.value,
        features={each.feature.value: each.answer.value for each in checklist.features},
        questions=draft.questions,
        files=[DRAFT, REPORT],
    )
    return EXIT_CODES[checklist.kind]


def _host(given: str | None) -> str | None:
    if given is None:
        return None
    try:
        host, _ = address(given.removeprefix("https://").removesuffix("/"), "/")
    except ValueError:
        # Not swallowed: refused in words that never repeat the address, which can hold a secret.
        why = "the address isn't a host alone, such as app.example.com, or https:// and one"
        raise RefusedError(why) from None
    if len(host) > LONGEST_HOST or any(len(part) > LONGEST_LABEL for part in host.split(".")):
        raise RefusedError(
            f"the address is too long to be a host's: it can have {LONGEST_HOST} characters, and"
            f" {LONGEST_LABEL} in each part between dots"
        )
    return host


def _files(out: Path, clone: Path) -> tuple[Path, Path]:
    """The two files to write, once neither is there and neither would be in the clone."""
    if Path(os.path.realpath(out)).is_relative_to(clone):
        raise RefusedError("the folder to write to is in the clone, which is never changed")
    files = out / DRAFT, out / REPORT
    if any(file.exists() or file.is_symlink() for file in files):
        raise RefusedError(f"the folder to write to holds {DRAFT} or {REPORT} already")
    return files


def _write(file: Path, text: str) -> None:
    with file.open("x", encoding="utf-8") as opened:
        opened.write(text)
