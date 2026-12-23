"""Each line the landlord logs names it as the landlord, whatever the line's own fields say."""

from sds.landlord.logs import log
from tests.landlord.conftest import log_lines


def test_every_line_names_the_landlord(capfd):
    log("a made-up event", part="another")
    [line] = log_lines(capfd.readouterr())
    assert (line["event"], line["part"]) == ("a made-up event", "landlord")
