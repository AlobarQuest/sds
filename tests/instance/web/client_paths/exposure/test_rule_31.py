"""Rule 31: an answer is tied to the proven identity of whoever gave it. The client's mark that an
exposed credential is rotated names the person the login check names, and a token the check refuses
records nothing."""

from tests.decide.conftest import WHO_ANSWERED


def test_rule_31_the_mark_names_the_person_the_login_names(post, mark_body, marks):
    response = post("/answers", mark_body())

    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    [mark] = marks()
    assert mark.by == WHO_ANSWERED


def test_rule_31_a_refused_login_records_no_mark(post, headers, mark_body, marks):
    response = post("/answers", mark_body(), sent_headers=headers(authorization="Bearer made-up"))

    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )
    assert marks() == []
