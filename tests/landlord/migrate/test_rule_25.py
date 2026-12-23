"""Rule 25, the migrate ask's part: the run's container and its image, and an image a run left, are
each named in a log line before they're removed, and the landlord removes nothing it didn't name."""

from sds.landlord.launches import CLIENT_LABEL, COMMIT_LABEL, KIND_MIGRATION, LABEL
from sds.landlord.left_images import reap_left_images
from sds.landlord.migrations import run_image, run_name
from tests.landlord.conftest import COMMIT, fake_launches, log_lines
from tests.landlord.migrate.conftest import ASK_ID, MigratingDocker, migrate_body

NAME = run_name("client-a", ASK_ID)


def test_rule_25_each_remove_is_named_in_a_log_line_before_it_is_made(migrating, capsys):
    assert migrating.ask(migrate_body())[0] == 200
    lines = [
        (line["event"].split(":")[0], line["name"])
        for line in log_lines(capsys.readouterr())
        if line["event"].startswith(("removing a migration's", "fake remove"))
        and not line["name"].startswith(("probe-", "control-"))
    ]
    image = run_image(NAME, COMMIT)
    assert lines == [
        ("removing a migration's build network", NAME),
        ("fake remove a network", NAME),
        ("removing a migration's container", NAME),
        ("fake remove", NAME),
        ("removing a migration's image", image),
        ("fake remove", image),
    ]


def test_rule_25_a_left_image_is_named_in_a_log_line_before_it_is_removed(tmp_path, capsys):
    docker = MigratingDocker(tmp_path / "docker")
    image = run_image(NAME, COMMIT)
    docker.images.add(image)
    docker.image_labels[image] = {
        LABEL: KIND_MIGRATION,
        CLIENT_LABEL: "client-a",
        COMMIT_LABEL: COMMIT,
    }
    reap_left_images(fake_launches(tmp_path, docker=docker))
    lines = [
        (line["event"].split(":")[0], line["name"])
        for line in log_lines(capsys.readouterr())
        if line["event"].startswith(("removing a migration's", "fake remove"))
    ]
    assert lines == [("removing a migration's image", image), ("fake remove", image)]
