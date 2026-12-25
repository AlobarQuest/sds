"""A rotation of the client's instance's secret, run with every real stage over the made-up store of
`tests/identity_and_secrets/rotation/conftest.py` to each way it can end or stand, and read by the
instance's own paths: the client's and the Warden's.

The made-up store names each temporary secret `temporary-<number>`.
"""

import json
import re
from datetime import timedelta
from urllib.parse import urlencode

import pytest

from sds.checks.result import Answer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Closed, WhyRotate
from tests.identity_and_secrets.rotation.conftest import NEW, OLD, world_of
from tests.members_and_directives.rotation.conftest import NOW, RotationFlow
from tests.record.reading.conftest import CLIENT

AN_ID = re.compile(r"temporary-\d")
FINGERPRINTS = (OLD.fingerprint.sha256, NEW.fingerprint.sha256)


def finished(flow):
    flow.run()


def put_back(flow):
    flow.world.change_manager.healthy = Answer.FAILED
    flow.run()


def not_put_back(flow):
    flow.world.change_manager.refuse.add(OLD.reveal())
    put_back(flow)


def closed_at_release(flow):
    """The Warden closed it while it was stuck, and Watch and report kept the temporary secret."""
    not_put_back(flow)
    place = flow.stands
    warden = Actor(ActorKind.WARDEN, "a made-up Warden")
    flow.record.add(
        Closed(work=flow.work, stage=place.stage, round=place.round, by=warden, at=flow.now)
    )
    flow.run()


def delete_refused(flow):
    flow.world.vault.refuse.add("delete")
    flow.run()


# Each way a rotation that made its new value can end or stand.
ENDINGS = {
    "finished": finished,
    "the old value put back": put_back,
    "the old value not put back": not_put_back,
    "closed at Release": closed_at_release,
    "a delete refused": delete_refused,
}


def rotated(record, ending="finished"):
    """A rotation of the client's instance's secret on `record`, run to `ending`."""
    flow = RotationFlow(world_of(CLIENT))
    flow.record = record
    flow.report(WhyRotate.EXPOSED)
    ENDINGS[ending](flow)
    return flow


def holds_an_id(text):
    return AN_ID.search(text) is not None


def holds_a_fingerprint(text):
    return any(each in text for each in FINGERPRINTS)


@pytest.fixture
def clock():
    return lambda: NOW + timedelta(minutes=1)


@pytest.fixture
def get(client, headers, token):
    """What a read of `whose` paths gives: the first page, or one work's."""

    def got(whose, work=None):
        prefix, sent = {
            "the client's": ("", headers(token=token)),
            "the Warden's": ("/warden", headers()),
        }[whose]
        path = "/record?page=1" if work is None else f"/record/work?{urlencode({'work': work})}"
        response = client.get(prefix + path, headers=sent)
        assert response.status_code == 200, response.text
        return response.json()

    return got


def as_text(reply):
    return json.dumps(reply, ensure_ascii=False)
