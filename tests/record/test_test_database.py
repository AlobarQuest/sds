"""The tests run on a database that's a test's, or they say what's missing."""

import pytest

VARIABLE = "SDS_TEST_DATABASE"


@pytest.mark.parametrize("environment", [{}, {VARIABLE: ""}])
def test_there_is_no_default(read_address, environment):
    with pytest.raises(RuntimeError, match=f"{VARIABLE} isn't set"):
        read_address(environment)


@pytest.mark.parametrize(
    "address",
    [
        "postgresql://a-marker@localhost/postgres",
        "postgresql://a-marker@localhost/orchestrator_test_hq_w_1",
        "postgresql://a-marker@localhost/sds",
        "postgresql://a-marker@localhost/sds_testing",
        "postgresql://a-marker@localhost/my_sds_test",
        "postgresql://a-marker@localhost/sds_test_x; DROP",
        "postgresql://a-marker@localhost/",
        "postgresql://a-marker@localhost/sds_test?dbname=postgres",
        "postgresql:///sds_test",
    ],
)
def test_a_database_that_is_not_a_tests_is_refused_and_not_repeated(read_address, address):
    with pytest.raises(RuntimeError) as refused:
        read_address({VARIABLE: address})
    assert VARIABLE in str(refused.value)
    assert "a-marker" not in str(refused.value)


@pytest.mark.parametrize("name", ["sds_test", "sds_test_hq_w_361"])
def test_a_tests_database_is_taken(read_address, name):
    assert read_address({VARIABLE: f"postgresql://someone@localhost/{name}"}).database == name
