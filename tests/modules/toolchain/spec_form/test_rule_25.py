"""Rule 25, the spec form read's part: the module acts only on what its piece of work names. It
reads the manifest at the commit asked for, and its reply names the ask's dependency and commit,
which Make checks."""

import json

import pytest

from sds.modules.github.answers import CouldntCheck
from sds.modules.toolchain.npm import SpecForm
from sds.modules.toolchain.spec_form_call import ask, asked, read_reply, reply
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead, spec_form_at
from tests.modules.toolchain.conftest import NAME, SCOPED, manifest
from tests.modules.toolchain.spec_form.conftest import COMMIT, OTHER_COMMIT, holding


def test_rule_25_the_module_reads_only_the_commit_asked_for():
    name, commit = asked(ask(NAME, OTHER_COMMIT))
    reader = holding(manifest(dependencies={NAME: "^1.0.0"}))
    spec_form_at(name, commit, reader)
    assert reader.asked_for == [OTHER_COMMIT]


def test_rule_25_the_reply_names_the_asks_dependency_and_commit():
    name, commit = asked(ask(SCOPED, COMMIT))
    answer = spec_form_at(name, commit, holding(manifest(dependencies={SCOPED: "~2.0.0"})))
    sent = json.loads(reply(name, commit, answer))
    assert (sent["name"], sent["commit"]) == (SCOPED, COMMIT)


def test_rule_25_the_form_is_the_named_dependencys_not_anothers():
    text = manifest(dependencies={NAME: "^1.0.0", SCOPED: "~2.0.0"})
    answer = spec_form_at(SCOPED, COMMIT, holding(text))
    read_back = read_reply(reply(SCOPED, COMMIT, answer), ask(SCOPED, COMMIT))
    assert read_back == SpecFormAnswer(SpecFormRead.FORM, form=SpecForm.TILDE)


@pytest.mark.parametrize(("name", "commit"), [(SCOPED, COMMIT), (NAME, OTHER_COMMIT)])
def test_rule_25_a_reply_for_another_dependency_or_commit_is_refused(name, commit):
    answer = spec_form_at(name, commit, holding(manifest(dependencies={name: "1.0.0"})))
    with pytest.raises(CouldntCheck):
        read_reply(reply(name, commit, answer), ask(NAME, COMMIT))
