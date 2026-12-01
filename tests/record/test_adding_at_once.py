"""`add` is one act. Every test here holds a connection open, so none of them passes by luck."""

from dataclasses import replace

from sqlalchemy import text

from sds.orchestrator.entries import ConflictError, Moved, Stopped
from sds.record.samples import every_kind


def moved_and_stopped(work):
    entries = every_kind(work)
    moved = next(entry for entry in entries if type(entry) is Moved)
    stopped = next(entry for entry in entries if type(entry) is Stopped)
    return moved, stopped


def test_the_same_entry_twice_at_once_gives_one(database, threads, held, work):
    moved, _ = moved_and_stopped(work)
    with held(work):
        for _ in range(2):
            threads.start(database.record().add, moved)
        threads.wait_until_held(2)
        assert database.rows(work) == []
    threads.finish()
    assert threads.errors == []
    assert database.record().entries(work) == (moved,)


def test_different_entries_at_one_key_at_once_give_one_and_one_conflict(
    database, threads, held, work
):
    _, stopped = moved_and_stopped(work)
    others = (stopped, replace(stopped, reason="another"))
    with held(work):
        for entry in others:
            threads.start(database.record().add, entry)
        threads.wait_until_held(2)
    threads.finish()
    assert [type(error) for error in threads.errors] == [ConflictError]
    (kept,) = database.record().entries(work)
    assert kept in others


def test_a_later_commit_does_not_change_the_order(database, threads, insert, work):
    """The first insert isn't committed when the second is asked for, so the second waits."""
    moved, stopped = moved_and_stopped(work)
    with database.engine("running").begin() as connection:
        insert(connection, work)
        threads.start(database.record().add, stopped)
        threads.wait_until_held(1)
        assert database.record().entries(work) == ()
    threads.finish()
    assert threads.errors == []
    assert database.record().entries(work) == (moved, stopped)


def test_an_insert_that_is_taken_back_leaves_no_trace(database, threads, insert, work):
    _, stopped = moved_and_stopped(work)
    with database.engine("running").connect() as connection:
        insert(connection, work)
        threads.start(database.record().add, stopped)
        threads.wait_until_held(1)
        connection.rollback()
    threads.finish()
    assert threads.errors == []
    assert database.record().entries(work) == (stopped,)


def test_a_repeat_of_an_entry_that_is_not_committed_waits_and_adds_nothing(
    database, threads, insert, work
):
    moved, _ = moved_and_stopped(work)
    with database.engine("running").begin() as connection:
        insert(connection, work)
        threads.start(database.record().add, moved)
        threads.wait_until_held(1)
    threads.finish()
    assert threads.errors == []
    assert database.record().entries(work) == (moved,)


def test_other_work_does_not_wait(database, threads, held, work):
    moved, _ = moved_and_stopped(f"{work}-other")
    with held(work):
        threads.start(database.record().add, moved)
        threads.finish()
    assert threads.errors == []


def test_an_insert_past_the_path_waits_and_goes_last(database, threads, held, insert, work):
    """The database gives the number, whoever adds and whatever number they ask for."""
    _, stopped = moved_and_stopped(work)
    database.record().add(stopped)

    def past_the_path():
        with database.engine("running").begin() as connection:
            insert(connection, work, number=-5)

    with held(work):
        threads.start(past_the_path)
        threads.wait_until_held(1)
    threads.finish()
    assert threads.errors == []
    assert database.rows(work, "number, kind") == [(1, "Stopped"), (2, "Moved")]


def test_each_work_is_numbered_on_its_own(database, work):
    for name in (work, f"{work}-other"):
        for entry in moved_and_stopped(name):
            database.record().add(entry)
        assert database.rows(name, "number") == [(1,), (2,)]


def test_the_path_reads_afresh_whatever_the_server_sets(database, threads, held, work):
    """With a server that reads everything as of the start, a repeat that waited would be missed."""
    statement = f"ALTER ROLE {database.server.running} SET default_transaction_isolation = '{{}}'"
    database.server.run(statement.format("repeatable read"))
    try:
        database.close()
        moved, _ = moved_and_stopped(work)
        with held(work):
            for _ in range(2):
                threads.start(database.record().add, moved)
            threads.wait_until_held(2)
        threads.finish()
    finally:
        database.server.run(statement.format("read committed"))
    assert threads.errors == []
    assert database.record().entries(work) == (moved,)
    with database.engine("owner").connect() as connection:
        assert connection.execute(text("SHOW TimeZone")).scalar_one() == "UTC"
