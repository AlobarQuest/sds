"""A page gives each exposed credential SDS can't rotate: its notice, the secret, the member,
how many times it was raised, and who marked it; never as a work."""

from urllib.parse import urlencode

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.exposures import Exposed, MarkedRotated, ToldOfExposure, exposure_work
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.exposure.conftest import AT

WORK = exposure_work("client-1", "found at a made-up place")
STAGE = {"work": WORK, "stage": Stage.INTAKE, "round": 1, "at": AT}


def test_a_notice_is_given_with_its_tellings_and_its_mark(read, readable):
    readable.add(
        Exposed(
            **STAGE,
            by=Actor(ActorKind.MODULE, "the secret store module"),
            client="client-1",
            secret="model_secret",
            fact="found at a made-up place",
            member="member-1",
        )
    )
    told = Actor(ActorKind.INSTANCE, "instance-made-up")
    for number in (1, 2):
        readable.add(ToldOfExposure(**STAGE, by=told, number=number, warden=True))
    readable.add(MarkedRotated(**STAGE, by=Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login")))

    response = read()

    assert response.status_code == 200
    replied = response.json()
    assert (replied["works"], replied["unread"]) == ([], [])
    assert replied["exposures"] == [
        {
            "work": WORK,
            "secret": "model_secret",
            "member": "member-1",
            "told": 2,
            "marked_by": "a-login",
        }
    ]
    [notice] = replied["exposures"]
    alone = read(path=f"/record/work?{urlencode({'work': WORK})}")
    assert alone.json() == {"work": None, "unread": None, "exposure": notice}
