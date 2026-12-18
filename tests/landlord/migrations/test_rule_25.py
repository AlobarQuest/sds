"""Rule 25, the migrate ask's part: the run's container and its image are each named in a log line
before they're removed, and the landlord removes nothing it didn't name."""

from sds.landlord.migrations import run_image, run_name
from tests.landlord.conftest import COMMIT, log_lines
from tests.landlord.migrations.conftest import ASK_ID, migrate_body

NAME = run_name("client-a", ASK_ID)


def test_rule_25_each_remove_is_named_in_a_log_line_before_it_is_made(migrating, capsys):
    assert migrating.ask(migrate_body())[0] == 200
    lines = [
        (line["event"].split(":")[0], line["name"])
        for line in log_lines(capsys.readouterr())
        if line["event"].startswith(("removing a migration's", "fake remove"))
    ]
    image = run_image(NAME, COMMIT)
    assert lines == [
        ("removing a migration's container", NAME),
        ("fake remove", NAME),
        ("removing a migration's image", image),
        ("fake remove", image),
    ]
