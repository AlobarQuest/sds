"""Rule 21, the spec form read's part: a retry is always safe. The read only reads, so asking twice
gives the same reply, byte for byte."""

import pytest

from sds.modules.toolchain.spec_form_call import ask, asked, reply
from sds.modules.toolchain.spec_form_read import spec_form_at
from tests.modules.toolchain.conftest import NAME, manifest, with_spec
from tests.modules.toolchain.spec_form.conftest import COMMIT, couldnt_read, holding, not_there


@pytest.mark.parametrize(
    "reader",
    [
        holding(with_spec("^1.0.0")),
        holding(manifest(workspaces=["a"])),
        holding("not json"),
        not_there(),
        couldnt_read(),
    ],
)
def test_rule_21_asking_twice_gives_the_same_reply(reader):
    name, commit = asked(ask(NAME, COMMIT))
    first = reply(name, commit, spec_form_at(name, commit, reader))
    second = reply(name, commit, spec_form_at(name, commit, reader))
    assert first == second
    assert reader.asked_for == [COMMIT, COMMIT]
