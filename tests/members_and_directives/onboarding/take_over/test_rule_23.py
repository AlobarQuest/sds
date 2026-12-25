"""Rule 23: a secret is never in a log or in the record. A list that holds an address with a login
in it is refused, and the refusal never repeats it."""

import pytest

from sds.members_and_directives.onboarding_file import OnboardingFileError
from tests.members_and_directives.onboarding.take_over.conftest import (
    DATABASE_ID,
    TAKES_OVER,
    proof,
    text_of,
)

LOGIN = "zz-made-up-login"


def in_the_repository(kept, address):
    kept["list"]["source"]["repository"] = address


def in_a_domain(kept, address):
    kept["list"]["domains"].append(address)


def in_a_host(kept, address):
    kept["list"]["other_database_hosts"][address] = ["CACHE_URL"]


def in_a_reason(kept, address):
    kept["proofs"] = [proof(DATABASE_ID, "failed", f"no answer at {address}")]


@pytest.mark.parametrize(
    ("put", "address"),
    [
        (in_the_repository, f"https://{LOGIN}@git.example.test/a/b"),
        (in_the_repository, f"{LOGIN}:x@git.example.test/b"),
        (in_a_domain, f"https://name:{LOGIN}@app.example.test"),
        (in_a_domain, f"https://{LOGIN}@app.example.test/x"),
        (in_a_domain, f"https://name%3A{LOGIN}%40app.example.test"),
        (in_a_domain, f"https://app.example.test/?key={LOGIN}"),
        (in_a_domain, f"https://name:{LOGIN}"),
        (in_a_host, f"name:{LOGIN}@db.example.test"),
        (in_a_host, f"postgres://name:{LOGIN}@db.example.test"),
        (in_a_host, f"name:{LOGIN}"),
        (in_a_reason, f"postgres://name:{LOGIN}@db.example.test"),
    ],
)
def test_rule_23_a_login_in_an_address_is_refused_and_never_repeated(
    run, record, landlord, kept, put, address
):
    put(kept, address)
    with pytest.raises(OnboardingFileError) as refusal:
        run(TAKES_OVER, kept=text_of(kept))
    assert "login" in str(refusal.value)
    assert LOGIN not in str(refusal.value)
    assert (landlord.asked, record.kept) == ([], [])
