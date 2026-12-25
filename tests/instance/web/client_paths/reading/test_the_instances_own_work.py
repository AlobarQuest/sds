"""The client's instance's own work, a rotation, on the client's reads from the PostgreSQL record:
the page of works lists it, with no member, beside a member's work, and the read of it gives it."""

from tests.instance.web.wardens_read.a_rotation.conftest import as_text, holds_an_id, rotated
from tests.record.reading.conftest import AlsoOnPostgres, asked_for


def test_a_rotation_is_listed_beside_a_members_work_and_read_whole(
    read, read_one, readable, make_flow
):
    asked_for(make_flow("work-a"))
    flow = rotated(AlsoOnPostgres(readable))

    listed = {work["work"]: work["member"] for work in read().json()["works"]}
    work = read_one(flow.work)

    assert listed == {"work-a": "member-1", flow.work: None}
    assert work["member"] == {"client": "client-1", "name": None}
    assert len(work["entries"]) == len(readable.entries(flow.work))
    assert not holds_an_id(as_text(work))
