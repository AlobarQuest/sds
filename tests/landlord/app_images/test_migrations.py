"""A migration of an app the landlord builds, and the deploy after it, use one build of the
commit."""

from sds.landlord.vendors import BuildFailed
from tests.landlord.conftest import COMMIT
from tests.landlord.migrate.conftest import DOCKERFILE


def test_a_migration_then_the_deploy_is_one_build(built):
    assert built.migrate() == 200
    image = built.own.image(COMMIT)
    [(_, run)] = built.docker.created_runs
    assert run.image == image and image in built.docker.images
    assert built.deploy() == 202
    assert built.built == [COMMIT]
    assert built.left == [] and built.launches.migrating == {}


def test_a_deploy_then_a_migration_is_one_build(built):
    assert built.deploy() == 202
    assert built.migrate() == 200
    assert built.built == [COMMIT]


def test_a_migrations_failed_build_is_refused_and_leaves_nothing(built):
    built.docker.build_raises = BuildFailed("made up")
    assert built.migrate() == 403
    assert built.docker.created_runs == [] and built.left == []
    assert built.launches.migrating == {}


def test_a_migration_of_a_dockerfile_that_needs_buildkit_is_refused(built):
    built.code.files["Dockerfile"] = ("100644", DOCKERFILE + b"COPY --link a b\n")
    assert built.migrate() == 403
    assert built.docker.builds == []


def test_a_migrations_build_claims_its_network_under_the_clients_lock(built):
    """The reaper takes that lock before it removes a build's network."""
    free = []

    class Claims(dict):
        def __setitem__(self, name, claimed):
            with built.launches.lock_if_free("client client-a") as is_free:
                free.append((name.startswith("app-build-"), is_free))
            super().__setitem__(name, claimed)

    built.launches.migrating = Claims()
    assert built.migrate() == 200
    assert sorted(free) == [(False, False), (True, False)]


def test_the_build_for_a_migration_counts_its_limits_once(built):
    taken = []
    build_image = built.docker.build_image

    def recording(*given, **limits):
        taken.append(sorted(built.launches.migrating.values()))
        build_image(*given, **limits)

    built.docker.build_image = recording
    assert built.migrate() == 200
    assert taken == [[("client-a", 0, 0), ("client-a", 1000, 1024)]]
