"""Rule 23, the spec form read's part: a manifest can hold a credential, in a URL spec or anywhere
else, so no answer, `repr`, or reply holds any of the manifest's text. The secret is built at run
time, so no file holds it."""

import secrets

import pytest

from sds.modules.toolchain.spec_form_call import ask, read_reply, reply
from sds.modules.toolchain.spec_form_read import spec_form_at
from tests.modules.toolchain.conftest import NAME, manifest, with_spec
from tests.modules.toolchain.spec_form.conftest import COMMIT, holding


def _secret_shaped() -> str:
    return f"zz{secrets.token_hex(20)}"


def _manifests(secret: str) -> list[str]:
    url = f"git+https://made-up-user:{secret}@example.test/made-up.git"
    return [
        with_spec(url),
        manifest(description=secret, dependencies={NAME: "^1.0.0"}),
        manifest(description=secret, dependencies={"other": "1.0.0"}),
        manifest(workspaces=[secret], dependencies={NAME: "1.0.0"}),
        manifest(dependencies={NAME: "1.0.0"}, devDependencies={NAME: url}),
        manifest(dependencies=[secret]),
        f'{{"name": "{secret}", ',
    ]


@pytest.mark.parametrize("index", range(len(_manifests(""))))
def test_rule_23_no_answer_or_reply_holds_the_manifests_text(index):
    secret = _secret_shaped()
    answer = spec_form_at(NAME, COMMIT, holding(_manifests(secret)[index]))
    sent = reply(NAME, COMMIT, answer)
    read_back = read_reply(sent, ask(NAME, COMMIT))
    for text in (sent, repr(answer), str(answer), repr(read_back)):
        assert secret not in text
        assert "example.test" not in text
        assert "made-up-app" not in text
