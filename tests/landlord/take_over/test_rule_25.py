"""Rule 25, the takeover's part: what it will remove is said before it's made and before it's
removed, and only a throwaway container of its own is ever removed."""

from sds.checks.result import Answer
from sds.landlord.docker_proof import NewProof
from tests.landlord.conftest import log_lines
from tests.landlord.take_over.conftest import DATABASE, IMAGE, proof_labels


def test_rule_25_the_container_is_named_before_its_made_and_before_its_removed(taking, capsys):
    said = {}
    for what in ("create_proof", "remove_container"):
        real = getattr(taking.docker, what)

        def told(name, *rest, what=what, real=real):
            lines = log_lines(capsys.readouterr())
            said[what] = [line["event"] for line in lines if line.get("name") == name]
            return real(name, *rest)

        setattr(taking.docker, what, told)
    assert taking.run().answer is Answer.PASSED
    assert "is removed with its data" in said["create_proof"][-1]
    assert said["remove_container"][-1].startswith("removing a throwaway container and its data")


def test_rule_25_a_container_that_only_looks_like_a_proofs_is_left(taking):
    named_so = "proof-of-something-else"
    for name in (named_so, DATABASE + "x"):
        taking.docker.proofs[name] = NewProof(IMAGE, {}, proof_labels(), 1, 1)
    assert taking.run().answer is Answer.PASSED
    assert set(taking.docker.proofs) == {named_so, DATABASE + "x"}
