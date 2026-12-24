"""The Warden's paths judge a retry at Propose by the setting the draft station is built with."""

import pytest

from sds.identity_and_secrets.placed_file import PlacedFile
from sds.instance import serving
from sds.instance.heartbeat import instances_heartbeat
from sds.propose.draft_tries import DRAFT_TRIES


@pytest.fixture(params=["1", "2"])
def values(values, request):
    return values | {DRAFT_TRIES.name: request.param}


def test_the_wardens_paths_are_given_the_settings_tries(
    values, settings, outside, wired, clock, monkeypatch, tmp_path
):
    given = {}
    monkeypatch.setattr(serving, "web_application", lambda *_parts, **inputs: given.update(inputs))
    heartbeat = instances_heartbeat(PlacedFile(tmp_path / "heartbeat"), outside.outbound)
    serving.instance_application(settings, wired, outside, heartbeat, "1" * 40, clock=clock)
    assert given["draft_tries"] == int(values[DRAFT_TRIES.name])
