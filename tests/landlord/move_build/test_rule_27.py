"""Rule 27: a move to the landlord's build puts live the very commit that runs, as the very image
that was built of it, and its way back the commit that runs then."""

from sds.checks.result import Answer
from tests.landlord.conftest import COMMIT, OTHER_COMMIT
from tests.landlord.move_build.conftest import NAME, OLD


def test_rule_27_the_new_application_runs_the_image_built_of_the_commit_that_ran(moving):
    moving.coolify.apps[OLD]["git_commit_sha"] = "HEAD"
    moving.moved()
    assert moving.built == [COMMIT]
    image = moving.docker.builds[0]["image"]
    [runs] = [e for e in moving.docker.hosted.values() if moving.new in e.labels.values()]
    assert (runs.image, runs.image_id) == (image, moving.docker.image_id(image))


def test_rule_27_a_new_application_that_runs_another_image_never_gets_the_domains(moving):
    runs = moving.coolify.runs

    def another(uuid, health="healthy"):
        runs(uuid, health=health)
        if uuid != OLD:
            container = moving.coolify.newest(uuid)
            moving.runs_another_image(container)

    moving.coolify.runs = another
    assert moving.move().answer is Answer.COULDNT_CHECK
    assert moving.coolify.apps[moving.new]["fqdn"] is None
    assert moving.serving() == [OLD]


def test_rule_27_the_way_back_starts_the_commit_that_runs_and_no_later_one(moving):
    moving.moved()
    asked = {"resource": NAME, "commit": OTHER_COMMIT}
    assert moving.running.ask("/v1/deploy", asked)[0] == 202
    assert moving.put_back().answer is Answer.PASSED
    assert moving.coolify.started[-1] == (OLD, OTHER_COMMIT)
    assert moving.runs_of(OLD) == [OTHER_COMMIT]


def test_rule_27_the_old_application_deployed_meanwhile_stops_the_move(moving):
    moving.coolify.failing.add(("POST", "deploy"))
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    moving.old_runs_as(image=f"{OLD}:{OTHER_COMMIT}")
    assert moving.move().answer is Answer.FAILED
    assert moving.serving() == [OLD]


def test_rule_27_an_image_name_changed_in_the_hosting_is_never_started_with_the_domains(moving):
    changes = moving.coolify._changes

    def changed_meanwhile(uuid, given):
        reply = changes(uuid, given)
        if uuid != OLD and "domains" in given:
            moving.coolify.apps[uuid]["docker_registry_image_name"] = (
                "registry.example.test/another"
            )
        return reply

    moving.coolify._changes = changed_meanwhile
    found = moving.move()
    assert found.answer is Answer.COULDNT_CHECK and "names another image" in found.reason
    assert [uuid for uuid, _ in moving.coolify.started] == [moving.new]
    assert moving.serving() == [OLD] and moving.gaps == []


def test_rule_27_a_tag_changed_in_the_hosting_is_put_right_before_the_domains_start(moving):
    """Another commit's image of the app's own can be on the server, and would run."""
    changes, deploys, named = moving.coolify._changes, moving.coolify._deploys, []

    def changed_meanwhile(uuid, given):
        reply = changes(uuid, given)
        if uuid != OLD and "domains" in given:
            moving.coolify.apps[uuid]["docker_registry_image_tag"] = OTHER_COMMIT
        return reply

    def noted(uuid):
        named.append(moving.coolify.apps[uuid]["docker_registry_image_tag"])
        return deploys(uuid)

    moving.coolify._changes, moving.coolify._deploys = changed_meanwhile, noted
    moving.move()
    assert named == [COMMIT, COMMIT]
