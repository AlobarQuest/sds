"""Propose's tasks: its breakdown of a proposal version into steps, for Make (D-112).

They're kept beside the version, never in it, so its stored content and its fingerprint don't hold
them. `check_tasks` is the one check of their shape, which the draft reader and the record's entry
both use.
"""

from sds.propose.what_it_may_touch import check_text


def check_tasks(tasks: object) -> tuple[str, ...]:
    """The tasks, or `ValueError` in fixed words: one or more texts, in a tuple, each given once."""
    if type(tasks) is not tuple or not tasks or len(set(tasks)) != len(tasks):
        raise ValueError("the tasks aren't one or more texts, each given once")
    for task in tasks:
        check_text(task, "a task")
    return tasks
