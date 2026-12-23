"""Changes the landlord's list (`clients`), whole or not at all. Run it inside the landlord's own
container, as its user, with the new list on its standard input:

    python -m sds.landlord.change_list < <the new list>

It checks the new list as the landlord does, beside the landlord's records of what it created
(`client_list.good_clients`), and puts it in place only when all of it is good. The swap is one
rename, so an ask reads the old list or the new one, and the next ask reads the new one with no
restart. Run again with the same list, it changes nothing.

It isn't an ask and has no address, so no instance can change the list. It prints one JSON line:
`answer`, and `changed`, or `problems`, each by its key and never with a value. It exits 0 for
passed, 1 for failed, a list that isn't good, and 3 for couldn't check.
"""

import os
import sys
from collections.abc import Mapping
from typing import Final

from sds.checks.result import Answer
from sds.landlord.client_list import good_clients
from sds.landlord.clients import ListError
from sds.landlord.created import read_created
from sds.landlord.journal import Journal, JournalError
from sds.landlord.logs import log
from sds.landlord.replace_file import replace_file
from sds.landlord.settings import SettingError, settings_from

EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}


def main(environment: Mapping[str, str], given: bytes) -> int:
    try:
        settings = settings_from(environment)
        good_clients(given, read_created(Journal(settings.state)))
        changed = not settings.clients.exists() or settings.clients.read_bytes() != given
        if changed:
            replace_file(settings.clients, given)
    except ListError as error:
        return _said(Answer.FAILED, problems=list(error.problems))
    except (SettingError, JournalError) as error:
        # Not swallowed: said as couldn't check. Neither's text holds a value.
        return _said(Answer.COULDNT_CHECK, problems=[str(error)])
    except OSError as error:
        # Not swallowed, as above, by its type alone, since its text holds a path.
        problem = f"the list can't be put in place: {type(error).__name__}"
        return _said(Answer.COULDNT_CHECK, problems=[problem])
    return _said(Answer.PASSED, changed=changed)


def _said(answer: Answer, **fields: object) -> int:
    log("a change of the landlord's list", answer=answer.value, **fields)
    return EXIT_CODES[answer]


if __name__ == "__main__":
    sys.exit(main(os.environ, sys.stdin.buffer.read()))
