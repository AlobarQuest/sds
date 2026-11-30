"""The form of a setting's name.

A refusal repeats the name of a setting that nothing declares. Letters and underscores alone keep
most secrets put where a name goes from being repeated with it.
"""

import re

FORM = re.compile(r"[a-z]+(?:_[a-z]+)*")
LONGEST = 60


def is_a_name(name: object) -> bool:
    return type(name) is str and len(name) <= LONGEST and FORM.fullmatch(name) is not None
