"""`/health/ready` names how many apps Coolify still builds: a count that changes no status, and one
that couldn't be made says so, never 0."""

from tests.landlord.health.conftest import health_of

COUNT = "apps_coolify_builds"


def test_an_app_the_landlord_builds_isnt_counted_and_each_other_is(built, tmp_path):
    status, given = health_of(built.running)
    assert given[COUNT] == 2
    [source] = tmp_path.rglob("app-sources/*.json")
    source.unlink()
    assert health_of(built.running) == (status, given | {COUNT: 3})


def test_a_count_that_cant_be_made_says_so_and_changes_no_other_answer(built, tmp_path):
    status, given = health_of(built.running)
    [source] = tmp_path.rglob("app-sources/*.json")
    source.write_text("{")
    assert health_of(built.running) == (status, given | {COUNT: "couldn't count"})
