"""Rule 23: no setting's value, credential, or vendor's text reaches a move's record, its answer, or
its log."""

from tests.landlord.move_app.conftest import OLD
from tests.landlord.take_over.conftest import APPS, SECRET

TOLD = "zz-made-up-told-value"


def _everything_said(moving, capfd, *results):
    files = [path.read_text() for path in moving.state.rglob("*") if path.is_file()]
    captured = capfd.readouterr()
    return "\n".join([*files, *map(repr, results), captured.out, captured.err])


def test_rule_23_a_move_and_a_put_back_say_no_secret(moving, capfd):
    moving.docker.standing[OLD] = {"told": (f"API_KEY={TOLD}",)}
    said = _everything_said(moving, capfd, moving.move(), moving.put_back())
    assert "what the move will do" in said
    for each in (SECRET, TOLD, "made-up-coolify-token"):
        assert each not in said


def test_rule_23_a_refusal_and_a_failure_say_no_secret(moving, capfd):
    moving.runs_beside(told=(f"KEY={TOLD}",))
    moving.coolify.replies[f"{APPS}/envs"].append(
        {"key": "CALLS", "value": f"https://x:{SECRET}@web-b.example.test"}
    )
    moving.keep_the_list()
    refused = moving.move()
    del moving.coolify.replies[f"{APPS}/storages"]
    said = _everything_said(moving, capfd, refused, moving.move())
    assert "CALLS" in said
    assert SECRET not in said
    assert TOLD not in said


def test_rule_23_how_a_container_stands_never_shows_what_its_told(moving):
    moving.docker.standing[OLD] = {"told": (f"API_KEY={TOLD}",)}
    assert TOLD not in repr(moving.docker.stood(OLD))
