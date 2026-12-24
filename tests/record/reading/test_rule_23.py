"""Rule 23: reading the record gives out no secret's shape, even one put in a row around the path.

Each shape comes from `sds.record.secret_samples`, joined from pieces when the tests run. No failure
message here shows one.
"""

import json
from dataclasses import replace

import pytest
from structlog.testing import capture_logs

from sds.members_and_directives.coverage import Unread
from sds.record.read_the_record import NOT_NAMED, Unreadable, UnreadWork, read_one_work
from sds.record.rows import WORK_ROWS
from sds.record.secret_samples import SECRET_SAMPLES
from tests.decide.conftest import requested
from tests.record.reading.conftest import PORTFOLIO, asked_for

SHAPES = range(len(SECRET_SAMPLES))


def shape_id(number):
    return f"{SECRET_SAMPLES[number][0]}, {number}"


def put_around_the_path(fresh, insert, entry):
    """Adds the entry's row as the record's owner, without the path's screen."""
    row = WORK_ROWS.row_of(entry)
    row["body"] = json.dumps(row["body"])
    with fresh.engine("owner").begin() as connection:
        insert(connection, row.pop("work"), **row)


def gives_it_out(answer, secret):
    return secret in repr(answer)


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_rule_23_a_work_whose_entry_holds_a_secret_is_given_by_name_only(
    read, fresh, insert, make_flow, shape
):
    secret = SECRET_SAMPLES[shape][1]
    asked_for(make_flow("work-a"))
    flow = make_flow("work-b")
    put_around_the_path(fresh, insert, replace(requested(flow), text=f"use {secret} for it"))
    answer = read()
    assert answer[1] == UnreadWork(
        work="work-b", why=Unreadable.ENTRIES, error="SecretInEntryError"
    )
    assert not gives_it_out(answer, secret), "the read gave out a secret's shape"


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_rule_23_a_work_whose_name_holds_a_secret_is_a_line_that_names_nothing(
    read_page, pages, fresh, insert, make_flow, shape
):
    secret = SECRET_SAMPLES[shape][1]
    asked_for(make_flow("work-a"))
    flow = make_flow(f"work {secret}")
    put_around_the_path(fresh, insert, requested(flow))
    with capture_logs() as logs:
        page = read_page()
        alone = read_one_work(pages, PORTFOLIO, flow.work)
    assert [work.work for work in page.works] == ["work-a"]
    assert page.unread == (UnreadWork(work=NOT_NAMED, why=Unreadable.NOT_SHOWN, error=None),)
    assert type(alone) is Unread
    assert len(logs) == 2
    given = (page, alone, logs)
    assert not gives_it_out(given, secret), "the read gave out a secret's shape"
