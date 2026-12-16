"""D-161's firewall rule on the dev server: `deploy/dev/firewall.sh`, run against a fake iptables."""

import pytest

RANGE = "10.240.0.0/16"
RULE = (
    f"INPUT -s {RANGE} -m addrtype --dst-type LOCAL -m conntrack --ctstate NEW"
    " -m comment --comment sds-d161 -j REJECT"
)


def test_a_missing_rule_is_put_first_in_input_and_checked_again(fakes):
    ran = fakes.run("firewall.sh", RANGE)
    assert ran.code == 0
    assert ran.calls == [
        f"iptables -w -C {RULE}",
        f"iptables -w -I {RULE.replace('INPUT', 'INPUT 1', 1)}",
        f"iptables -w -C {RULE}",
    ]
    assert ran.lines[-1] == {
        "step": "firewall",
        "range": RANGE,
        "changed": True,
        "answer": "passed",
    }


def test_a_rule_in_place_is_left_as_it_is(fakes):
    (fakes.folder / "rule").touch()
    ran = fakes.run("firewall.sh", RANGE)
    assert ran.code == 0
    assert ran.calls == [f"iptables -w -C {RULE}"]
    assert ran.lines[-1]["changed"] is False
    assert ran.lines[-1]["answer"] == "passed"


@pytest.mark.parametrize("given", ["10.240.0.0", "10.240.0.0/40", "10.240.0.0/16; true", "", "x"])
def test_a_range_of_another_shape_is_couldnt_check_and_changes_nothing(fakes, given):
    ran = fakes.run("firewall.sh", given)
    assert ran.code == 3
    assert ran.calls == []
    assert ran.lines[-1]["answer"] == "couldn't check"


def test_a_check_that_errors_is_couldnt_check_and_changes_nothing(fakes):
    ran = fakes.run("firewall.sh", RANGE, CHECK_EXIT="4")
    assert ran.code == 3
    assert not any(" -I " in call for call in ran.calls)
    assert ran.lines[-1]["answer"] == "couldn't check"


def test_an_insert_that_fails_is_failed(fakes):
    ran = fakes.run("firewall.sh", RANGE, INSERT_EXIT="1")
    assert ran.code == 1
    assert ran.lines[-1]["answer"] == "failed"


def test_an_insert_the_check_doesnt_find_is_failed(fakes):
    ran = fakes.run("firewall.sh", RANGE, INSERT_DOES_NOTHING="1")
    assert ran.code == 1
    assert ran.lines[-1]["answer"] == "failed"


def test_no_iptables_is_couldnt_check(fakes):
    (fakes.folder / "bin" / "iptables").unlink()
    ran = fakes.run("firewall.sh", RANGE, PATH=str(fakes.folder / "bin"))
    assert ran.code == 3
    assert ran.lines[-1]["answer"] == "couldn't check"
