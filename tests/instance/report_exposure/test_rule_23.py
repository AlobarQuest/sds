"""Rule 23: a secret never appears in the record or a log. A value given where a name belongs is
refused, and what the command says doesn't repeat it."""

import json

import pytest

from sds.identity_and_secrets.inventory import MODEL_SECRET, RECORD_PASSWORD
from sds.instance.report_exposure import COULDNT_CHECK, REFUSED, main
from sds.record.secret_samples import SECRET_SAMPLES

SHAPED = SECRET_SAMPLES[1][1]


@pytest.mark.parametrize("given", ["a_name_the_inventory_doesnt_hold", SHAPED])
def test_rule_23_a_name_the_inventory_doesnt_hold_is_refused_and_not_repeated(report, parts, given):
    done = report(given)

    assert done.code == REFUSED and given not in done.said
    assert parts.record.kept == []


def test_rule_23_a_value_given_as_the_wardens_name_is_refused_and_not_repeated(report, parts):
    done = report(RECORD_PASSWORD, by=SHAPED)

    assert done.code == REFUSED and SHAPED not in done.said
    assert parts.record.kept == []


VALUE = "a-made-up-value-of-no-shape"


@pytest.mark.parametrize(
    "more",
    [
        [VALUE],
        [f"--{VALUE}"],
        [f"--secrets={VALUE}"],
        ["--value", VALUE],
        [f"-{VALUE}"],
        ["--secret", VALUE],
        ["--secret"],
        ["--member", VALUE],
        ["--settings", VALUE],
        ["--settings", f"/{VALUE}\0"],
    ],
)
def test_rule_23_a_value_given_anywhere_is_in_neither_output_stream(
    settings_file, parts, capsys, more
):
    argv = ["--settings", str(settings_file), "--secret", MODEL_SECRET, "--by", "a Warden", *more]

    assert main(argv, parts_of=lambda settings: parts) == REFUSED

    out, err = capsys.readouterr()
    assert VALUE not in out + err and err == ""
    assert "refused" in json.loads(out.splitlines()[-1])["event"]
    assert parts.record.kept == []


def test_rule_23_a_password_that_cant_be_read_is_couldnt_check_by_its_errors_type(
    settings_file, capsys
):
    class MadeUpUnreadError(Exception):
        pass

    def no_parts(settings):
        raise MadeUpUnreadError(VALUE)

    argv = ["--settings", str(settings_file), "--secret", RECORD_PASSWORD, "--by", "a Warden"]
    assert main(argv, parts_of=no_parts) == COULDNT_CHECK

    out, err = capsys.readouterr()
    assert VALUE not in out + err and err == ""
    assert json.loads(out.splitlines()[-1])["reason"] == MadeUpUnreadError.__name__
