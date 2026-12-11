"""A call's body is read by the one strict JSON object read (rule 30, build quality 1): a body
holding a constant JSON doesn't have (`NaN`, `Infinity`), or naming a key twice at any depth,
arrives with no fields, and the path refuses it after its token check."""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from sds.instance.web.arriving import OpenedCall, arrived
from tests.instance.web.client_paths.conftest import MEMBER

REQUESTS = "/requests"
NOT_A_REQUEST = (400, {"taken": "refused", "refusal": "NOT_A_REQUEST"})
NAME = "request-the-strict-read-refuses"
START = f'{{"name": "{NAME}", "member": "{MEMBER}", '
BODIES = {
    "NaN": f'{START}"text": NaN}}',
    "nested Infinity": f'{START}"text": "A page.", "about": {{"size": Infinity}}}}',
    "a nested repeated name": f'{START}"text": "A page.", "about": {{"size": 1, "size": 2}}}}',
}


@pytest.mark.parametrize("body", BODIES)
def test_a_body_the_strict_read_refuses_is_refused_after_the_token_check(
    post, checker, token, record, body
):
    response = post(REQUESTS, content=BODIES[body].encode())
    assert (response.status_code, response.json()) == NOT_A_REQUEST
    assert checker.asked == [token]
    assert record.entries(NAME) == ()


@pytest.mark.parametrize(
    ("content", "fields"),
    [
        (b'{"work": NaN}', {}),
        (b'{"work": -Infinity}', {}),
        (b'{"work": {"size": Infinity}}', {}),
        (b'{"work": "a", "number": 1}', {"work": "a", "number": 1}),
    ],
    ids=["NaN", "-Infinity", "nested Infinity", "one object"],
)
def test_a_body_arrives_with_the_strict_reads_fields(credential, headers, content, fields):
    application = FastAPI()

    @application.post("/fields")
    def fields_of(call: OpenedCall = Depends(arrived(credential, "test"))):
        return dict(call.fields)

    response = TestClient(application).post("/fields", content=content, headers=headers())
    assert response.json() == fields
