"""The wire's names have one home, `sds.instance.web.wire`, which the instance's paths and Change
Manager's caller both import, and which pulls in nothing but the standard library and the answers
Intake gives (build quality 1)."""

import json
import subprocess
import sys

from sds.instance.web import arriving, client_paths, record_reply, wardens_read, wire
from sds.intake.answers import Taken
from sds.orchestrator.entries import Answer
from sds.record.work_pages import WaitsFor

# What importing the wire may add to `sys.modules` from this repository.
ITS_OWN = frozenset(
    {
        "sds",
        "sds.instance",
        "sds.instance.web",
        "sds.instance.web.wire",
        "sds.intake",
        "sds.intake.answers",
    }
)

WHAT_IT_PULLS_IN = """
import json, sys
before = set(sys.modules)
import sds.instance.web.wire
print(json.dumps(sorted(set(sys.modules) - before)))
"""


def pulled_in():
    ran = subprocess.run(
        [sys.executable, "-c", WHAT_IT_PULLS_IN], capture_output=True, text=True, timeout=60
    )
    assert ran.returncode == 0, ran.stderr[-500:]
    return json.loads(ran.stdout)


def test_the_wire_pulls_in_nothing_but_the_standard_library_and_intakes_answers():
    added = pulled_in()
    ours = {name for name in added if name.split(".")[0] == "sds"}
    others = {name.split(".")[0] for name in added} - {"sds"} - sys.stdlib_module_names
    assert ours <= ITS_OWN
    assert "sds.instance.web.wire" in ours
    assert others == set()


def test_the_instances_steps_use_the_wires_names():
    assert arriving.CREDENTIAL_HEADER is wire.CREDENTIAL_HEADER
    assert arriving.BEARER is wire.BEARER
    assert arriving.STATUSES is wire.STATUSES


def test_the_client_paths_use_the_wires_names():
    for name in (
        "ANSWERS",
        "REQUESTS",
        "ANSWER_FIELDS",
        "REQUEST_FIELDS",
        "FINGERPRINT_PREFIX",
    ):
        assert getattr(client_paths, name) is getattr(wire, name), name


def test_the_read_reply_is_made_of_the_wires_keys():
    assert record_reply.WORKS is wire.WORKS
    assert record_reply.VERSIONS is wire.VERSIONS
    assert record_reply.FINGERPRINT is wire.FINGERPRINT


def test_the_reads_are_the_wires_paths_and_the_people_the_records():
    """The reply names a person by the record's `WaitsFor` value, which the caller can't import."""
    assert client_paths.CLIENTS_READS is wire.CLIENTS_READS
    assert wardens_read.WARDENS_READS is wire.WARDENS_READS
    assert {wire.THE_CLIENT, wire.THE_WARDEN} == {person.value for person in WaitsFor}


def test_each_status_is_one_answers_own():
    assert set(wire.STATUSES) == set(Taken)
    assert len(set(wire.STATUSES.values())) == len(Taken)
    assert wire.CREDENTIAL_REFUSED not in wire.STATUSES.values()


def test_an_answers_choices_on_the_wire_are_the_records():
    """The two choices are the record's `Answer` values, which the caller can't import."""
    assert {wire.APPROVE, wire.REFUSE} == {answer.value for answer in Answer}
