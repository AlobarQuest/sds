"""`main`, the console script `sds-check-record-copy`: tries the migrations a release would apply to
the record on a copy of it, and says whether every entry is still there, unchanged (rule 29).

It works as the record's owner, on its settings and password as `sds.instance.as_the_owner` reads
them. The copy is a database beside the record's, dropped at the end, also when the check failed
(`sds.record.copies`). It never writes to the record. While it copies, nothing else may be
connected to the record, so the instance is stopped first, and the owner's role has to be let
create a database.

One log line gives the answer: passed, exit 0; failed, exit 1; or couldn't check, exit 3, with the
reason. A record with no migration to apply, or with no entry, has nothing to check, which is
couldn't check. It keeps no pass: `sds-migrate-record` makes the same check itself before it
migrates.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from sds.instance.as_the_owner import EXIT_CODES, REFUSES_TO_START, the_owner
from sds.record.migrate import VERSIONS


def main(
    argv: Sequence[str] | None = None,
    *,
    given: TextIO | None = None,
    versions: Sequence[Path] = (VERSIONS,),
) -> int:
    """Only a test gives `given`, the text of standard input, or other `versions`."""
    about = "Try the record's migrations on a copy of it, and drop the copy."
    owner = the_owner("sds-check-record-copy", about, argv, given)
    if owner is None:
        return REFUSES_TO_START
    return EXIT_CODES[owner.check_on_a_copy(versions).answer]
