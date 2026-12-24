"""Rule 25: the Warden's command says what it will delete, by kind and count and the work's name,
before it deletes, and deletes only what it said."""

import io
from collections import Counter

from sds.record.delete_work import FAILED, PASSED, SHOWN
from sds.record.works_deleted import works_deleted_work


class Typed(io.StringIO):
    """What the Warden types, after `before` runs: the moment the Warden reads what was shown."""

    def __init__(self, typed, before):
        super().__init__(typed)
        self.before = before

    def readline(self, *arguments):
        self.before()
        return super().readline(*arguments)


def test_rule_25_the_command_says_what_it_will_delete_before_it_does(two_works, deleting):
    database, (work, _) = two_works
    kinds = Counter(kind for (kind,) in database.rows(work, "kind"))
    first = database.rows(work, "number, kind, name")[0][1:]
    held_when_typed = []
    typed = Typed(f"{work}\n", lambda: held_when_typed.append(len(database.rows(work))))
    code, logged = deleting(database, work, typed=typed)
    assert code == PASSED
    assert held_when_typed == [sum(kinds.values())]
    [shown] = [line for line in logged if line["event"] == SHOWN]
    assert shown["work"] == work
    assert shown["kinds"] == dict(kinds)
    assert shown["rows"] == sum(kinds.values())
    assert (shown["first_kind"], shown["first_name"]) == first
    assert logged.index(shown) < len(logged) - 1


def test_rule_25_a_wrong_typed_id_deletes_nothing(two_works, deleting):
    database, (work, other) = two_works
    rows = database.rows(work)
    for typed in (f"{other}\n", "", "\n", f"{work} \n"):
        code, logged = deleting(database, work, typed=io.StringIO(typed))
        assert code == FAILED
        assert logged[-1]["event"] == "failed: the id typed isn't the work's, so nothing is deleted"
        assert database.rows(work) == rows


def test_rule_25_rows_that_changed_after_they_were_shown_are_not_deleted(
    two_works, deleting, insert
):
    database, (work, _) = two_works
    rows = database.rows(work)

    def another_is_added():
        with database.engine("owner").begin() as connection:
            insert(connection, work, name="added after it was shown")

    typed = Typed(f"{work}\n", another_is_added)
    code, logged = deleting(database, work, typed=typed)
    assert code == FAILED
    assert logged[-1]["event"] == "failed: the work's rows changed after they were shown"
    assert len(database.rows(work)) == len(rows) + 1
    assert database.rows(works_deleted_work("client-a")) == []
    assert ("Moved", "added after it was shown") in database.rows(work, "kind, name")
