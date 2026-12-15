"""Rule 23, the GitHub station's part: the token the secret store module gives goes only into the
Authorization header of what the station sends to GitHub, and never into a reply."""

from sds.modules.github import head_call, put_call
from tests.modules.github.conftest import MADE_UP_TOKEN
from tests.modules.github.station.conftest import github_call, writing
from tests.modules.github.writes.conftest import Write


def test_rule_23_the_token_goes_only_into_the_authorization_header(station, github):
    Write.ready(github)
    Write.on_write(github, Write.refused(422, f"refused {MADE_UP_TOKEN}"))
    replies = [
        station.call(github_call(head_call.ask_no_commit())),
        station.call(writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED))),
    ]
    assert github.sent
    for sent in github.sent:
        held = {name for name, value in sent.headers.items() if MADE_UP_TOKEN in value}
        assert held == {"Authorization"}
        assert MADE_UP_TOKEN not in sent.url
        assert MADE_UP_TOKEN.encode() not in (sent.body or b"")
    for reply in replies:
        assert MADE_UP_TOKEN not in reply.data
        assert MADE_UP_TOKEN not in repr(reply)
