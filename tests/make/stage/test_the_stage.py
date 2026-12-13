"""Make's stage for a dependency update, up to the install's reply: the default branch's head, the
dependency's spec form at that head, a launch started at that head, and the install run in it, each
a call with its ask's exact shape, given back until its reply is in. A finished install raises by
name, since the rest of Make for an update isn't built."""

from dataclasses import replace

import pytest

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.errors import NoMakePartError, NotAnUpdateError, RestNotBuiltError
from sds.make.stage import MakeStage
from sds.modules.github import head_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.toolchain import spec_form_call
from sds.modules.toolchain.npm import SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import (
    DEPENDENCY,
    HEAD,
    HEAD_READ,
    INSTALL,
    MEMBER,
    RUN_ANSWERS,
    SPEC_FORM,
    STAGE,
    START_CALL,
    AtMake,
    approved_version,
    form_reply,
    head_reply,
    run_asked,
    run_reply,
    start_asked,
    start_reply,
)


def test_the_stage_is_makes():
    assert MakeStage.stage is Stage.MAKE


def test_the_first_call_reads_the_default_branchs_head_with_no_commit(at_make):
    call = at_make.call()
    assert (call.name, call.module, call.ask) == (HEAD_READ, GITHUB, head_call.ask_no_commit())
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_after_the_head_it_asks_the_spec_form_at_the_head(at_make):
    call = at_make.to_the_spec_form().call()
    asked = spec_form_call.ask(DEPENDENCY.name, HEAD)
    assert (call.name, call.module, call.ask) == (SPEC_FORM, spec_form_call.MODULE, asked)
    assert (call.may_act_on, call.may_delete) == ((), ())


@pytest.mark.parametrize("head", ["c" * 40, "d" * 40])
def test_the_spec_form_and_the_launch_are_at_the_head_read(head):
    at = AtMake().reply(HEAD_READ, head_reply(head))
    assert spec_form_call.asked(at.call().ask) == (DEPENDENCY.name, head)
    at.reply(SPEC_FORM, form_reply(head=head))
    assert launch_call.start_asked(at.call().ask).commit == head


def test_after_the_form_it_starts_launch_one_at_the_head_on_the_members_repository(at_make):
    call = at_make.to_the_start().call()
    asked = launch_call.start_ask(start_asked(number=1))
    assert (call.name, call.module, call.ask) == (START_CALL, SECRET_STORE, asked)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


def test_after_the_start_it_runs_the_install_as_step_one_in_the_launch(at_make):
    call = at_make.to_the_install().call()
    asked = launch_run_call.run_ask(run_asked())
    assert (call.name, call.module, call.ask) == (INSTALL, SECRET_STORE, asked)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


@pytest.mark.parametrize("form", list(SpecForm))
def test_the_install_keeps_the_spec_form_read(form):
    answer = SpecFormAnswer(SpecFormRead.FORM, form=form)
    at = AtMake().to_the_spec_form().reply(SPEC_FORM, form_reply(answer))
    at.reply(START_CALL, start_reply())
    assert launch_run_call.run_asked(at.call().ask) == run_asked(form=form)


def test_the_same_given_gives_the_same_call(at_make):
    given = at_make.to_the_start().given()
    assert replace(STAGE).run(given) == replace(STAGE).run(given)


def test_a_finished_install_with_exit_code_zero_raises_that_makes_rest_isnt_built(at_make):
    at_make.to_the_install().reply(INSTALL, run_reply(RUN_ANSWERS["installed"]))
    at_make.raised(RestNotBuiltError)


def test_no_approved_version_is_refused_by_name_with_no_call():
    AtMake(version=None).raised(NotAnUpdateError)


def test_a_version_with_no_dependency_is_refused_by_name_with_no_call():
    AtMake(version=approved_version(dependency=None)).raised(NotAnUpdateError)


def test_no_make_part_is_refused_by_name_with_no_call():
    AtMake(part=None).raised(NoMakePartError)


@pytest.mark.parametrize(
    "changed",
    [
        {"image": ""},
        {"cpu_millicores": 0},
        {"cpu_millicores": 64_001},
        {"memory_mib": 0},
        {"memory_mib": 65_537},
        {"launch_time_limit_s": 0},
        {"launch_time_limit_s": 86_401},
        {"install_time_limit_s": 0},
        {"install_time_limit_s": 86_401},
        {"cpu_millicores": True},
        {"install_time_limit_s": 1.5},
    ],
)
def test_a_field_the_landlords_contract_refuses_is_refused(changed):
    with pytest.raises(ValueError):
        replace(STAGE, **changed)


def test_an_image_not_pinned_by_its_digest_is_refused_in_words_that_dont_repeat_it():
    image = "registry.example/sds/zz-image-marker:latest"
    with pytest.raises(ValueError) as raised:
        replace(STAGE, image=image)
    assert "zz-image-marker" not in str(raised.value)
