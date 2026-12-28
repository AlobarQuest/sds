"""What a person typed in a form survives signing in again. The page that says the form wasn't taken
holds the text, escaped, with a button back to the form; the button opens the page again, read
afresh, with the text filled in, and records nothing until the person answers there (rule 31)."""

import re
from urllib.parse import quote

import pytest

from sds.change_manager.answer_form import MOST_BYTES
from sds.change_manager.page_text import SECRET_STILL_HERE, SIGN_IN_THEN_GO_BACK, STILL_HERE
from sds.instance.web import wire
from sds.intake.answers import Refusal
from tests.change_manager.conftest import WORK
from tests.change_manager.signing_in.conftest import (
    CLIENTS,
    DEPENDENCY,
    FORMS,
    ONE_LINE,
    TYPED,
    WARDENS,
    WORKS_PAGE,
    is_a_page,
    version_answer,
    without_the_form,
)

EACH_FORM = pytest.mark.parametrize("form", FORMS.values(), ids=FORMS.keys())


@pytest.fixture
def body_for(instance, read_body):
    """Has the instance give what the form's page reads, and gives it."""

    def give(form):
        body = form.body(read_body)
        instance.replies(200, body)
        return body

    return give


def as_a_browser_sends(text):
    """A browser writes each line end of a text box as a carriage return and a line feed."""
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


def lines(text):
    return text.replace("\r\n", "\n")


def holds_the_text(page, form):
    """The page's form back holds just the text, and what names the form it was typed in."""
    back = page.form_to("/again")
    assert back["action"] == f"{form.action}/again"
    held = {lines(each) for each in back["fields"].values()}
    assert {lines(text) for text in form.boxes.values()} <= held
    choices = {"fingerprint", "choice", "acceptance", "changes", "answer", "on"}
    assert not choices & set(back["fields"])
    return back


def is_back_at_the_form(person, form, back):
    """The button opens the form's page with the text in its boxes, and no choice made."""
    fields = {name: as_a_browser_sends(text) for name, text in back["fields"].items()}
    response = person.post(back["action"], fields)
    page = is_a_page(response, 200)
    assert "What you typed is filled in below" in page.text
    for box, text in form.boxes.items():
        assert lines(page.boxes[box]) == lines(text), box
    assert not re.search(r"<input[^>]* checked", response.text)


@EACH_FORM
def test_an_expired_session_keeps_the_text_through_signing_in_until_the_person_answers(
    person, instance, body_for, form
):
    body = body_for(form)
    person.signs_in(form.door)
    person.session_ends(form.door)

    page = is_a_page(person.post(form.action, form.fields(body)), 401)
    assert "Nothing was recorded this time" in page.text
    assert SIGN_IN_THEN_GO_BACK in page.text
    back = holds_the_text(page, form)
    [(link, given)] = page.links.items()
    assert given["target"] == "_blank"

    # A second try without signing in gives the same page again.
    again = is_a_page(person.post(back["action"], back["fields"]), 401)
    assert holds_the_text(again, form)["fields"].keys() == back["fields"].keys()
    assert instance.sent == []

    assert person.signs_in(form.door, link) == form.page
    is_back_at_the_form(person, form, back)
    assert instance.answers_sent() == []

    # The person answers there, and only then is anything sent.
    assert person.post(form.action, form.fields(body)).status_code == 303
    assert len(instance.answers_sent()) == 1


@EACH_FORM
@pytest.mark.parametrize(
    ("status", "answer", "shown"),
    [
        (400, {wire.TAKEN: "refused", wire.REFUSAL: Refusal.CANT_BE_KEPT.name}, 409),
        (400, {wire.TAKEN: "refused", wire.REFUSAL: Refusal.CHANGED_SINCE.name}, 409),
        (400, {wire.TAKEN: "refused", wire.REFUSAL: Refusal.LOGIN_REFUSED.name}, 403),
        (503, {wire.TAKEN: "couldn't check"}, 503),
    ],
    ids=["too long", "changed", "login refused", "couldn't check"],
)
def test_a_form_that_wasnt_taken_keeps_the_text(
    person, instance, body_for, form, status, answer, shown
):
    body = body_for(form)
    person.signs_in(form.door)
    instance.answers(status, answer)
    page = is_a_page(person.post(form.action, form.fields(body)), shown)
    back = holds_the_text(page, form)
    if shown == 403:
        person.signs_in(form.door)
    is_back_at_the_form(person, form, back)
    assert len(instance.answers_sent()) == 1


@EACH_FORM
@pytest.mark.parametrize(
    ("refusal", "said", "unsaid"),
    [
        (Refusal.A_SECRET, SECRET_STILL_HERE, STILL_HERE),
        (Refusal.CANT_BE_KEPT, STILL_HERE, SECRET_STILL_HERE),
    ],
    ids=["a secret", "too long"],
)
def test_a_refused_secret_is_kept_to_be_taken_out_and_not_to_send_again(
    person, instance, body_for, form, refusal, said, unsaid
):
    body = body_for(form)
    person.signs_in(form.door)
    instance.answers(400, {wire.TAKEN: "refused", wire.REFUSAL: refusal.name})
    page = is_a_page(person.post(form.action, form.fields(body)), 409)
    holds_the_text(page, form)
    assert said in page.text
    assert unsaid not in page.text


@EACH_FORM
def test_a_read_that_couldnt_check_keeps_the_text_on_the_way_out_and_back(
    person, instance, body_for, form
):
    body = body_for(form)
    person.signs_in(form.door)
    instance.replies(503, {wire.TAKEN: "couldn't check"})
    instance.answers(503, {wire.TAKEN: "couldn't check"})
    back = holds_the_text(is_a_page(person.post(form.action, form.fields(body)), 503), form)
    still = is_a_page(person.post(back["action"], back["fields"]), 503)
    back = holds_the_text(still, form)
    body_for(form)
    is_back_at_the_form(person, form, back)


@EACH_FORM
def test_a_post_from_elsewhere_or_with_more_than_the_forms_fields_gets_no_text_back(
    person, body_for, form
):
    fields = form.fields(body_for(form))
    refused = [
        (403, person.post(form.action, fields, Origin="https://elsewhere.example.test")),
        (403, person.post(f"{form.action}/again", fields, Origin="null")),
        (401, person.post(form.action, fields | {"another": "field"})),
        (401, person.post(form.action, fields, **{"Content-Type": "text/plain"})),
        (401, person.post(form.action, b"reason=" + b"zz-typed" * MOST_BYTES)),
    ]
    for status, response in refused:
        page = is_a_page(response, status)
        assert "zz-typed" not in response.text
        assert page.forms == []


@EACH_FORM
def test_the_way_back_takes_only_its_own_fields_and_the_size_limit(person, body_for, form):
    body_for(form)
    person.signs_in(form.door)
    again = f"{form.action}/again"
    is_a_page(person.post(again, {"another": "field"}), 400)
    is_a_page(person.post(again, b"reason=" + b"a" * MOST_BYTES), 413)


@EACH_FORM
def test_no_text_is_in_a_log_an_address_a_cookie_or_a_header(
    person, body_for, form, capsys, caplog
):
    body = body_for(form)
    person.signs_in(form.door)
    person.session_ends(form.door)
    expired = person.post(form.action, form.fields(body))
    page = is_a_page(expired, 401)
    person.signs_in(form.door, next(iter(page.links)))
    back = page.form_to("/again")
    shown = person.post(back["action"], back["fields"])
    said = capsys.readouterr()
    everything = [said.out, said.err, caplog.text, str(person.cookies), *page.links, back["action"]]
    for response in (expired, shown):
        everything += [str(response.headers), str(response.request.url)]
    assert not [each for each in everything if "zz-typed" in each]


def test_text_with_html_in_it_is_shown_as_text(person, body_for):
    form = FORMS["an answer"]
    expired = person.post(form.action, form.fields(body_for(form)))
    assert "&lt;b&gt;zz-typed&lt;/b&gt;" in expired.text
    assert "<b>" not in expired.text and "<script" not in expired.text


@pytest.mark.parametrize("name", ["an answer", "not accepting a result", "an onboarding's answer"])
def test_a_page_without_the_form_now_still_shows_the_text(person, instance, body_for, name):
    form = FORMS[name]
    body = body_for(form)
    person.signs_in(form.door)
    instance.replies(200, without_the_form(body))
    page = is_a_page(person.post(f"{form.action}/again", {"reason": TYPED}), 200)
    assert "isn't on this page now" in page.text
    assert lines(TYPED) in {lines(text) for text in page.boxes.values()}
    assert not set(form.boxes) & set(page.boxes)


def test_text_for_a_member_or_a_version_that_isnt_there_is_still_shown(person, body_for):
    limit = FORMS["a new version limit"]
    body_for(limit)
    person.signs_in(CLIENTS)
    fields = {"member": "another", "version_limit": DEPENDENCY, "below": ONE_LINE}
    page = is_a_page(person.post(f"{limit.action}/again", fields), 200)
    assert {DEPENDENCY, ONE_LINE} <= set(page.boxes.values())
    body_for(FORMS["an answer"])
    odd = quote('9"x', safe="")
    response = person.post(f"{WORKS_PAGE}/versions/{odd}/answer/again", {"reason": "zz"})
    assert "zz" in is_a_page(response, 200).boxes.values()


def test_a_reason_about_one_round_is_never_put_in_the_form_for_another(person, body_for):
    body_for(FORMS["not accepting a result"])
    person.signs_in(CLIENTS)
    response = person.post(f"{WORKS_PAGE}/rounds/2/acceptance/again", {"reason": "zz-typed"})
    page = is_a_page(response, 200)
    assert page.boxes["acceptance-reason-1"] == ""
    assert "isn't on this page now" in page.text
    assert "zz-typed" in page.boxes.values()


@EACH_FORM
def test_signed_out_a_form_too_long_to_read_says_where_its_text_may_be(person, form):
    page = is_a_page(person.post(form.action, b"reason=" + b"zz-typed" * MOST_BYTES), 401)
    assert "too long" in page.text and "Go back in your browser" in page.text


def test_a_form_with_nothing_typed_gives_the_plain_page_and_its_sign_in_comes_back(
    person, body_for
):
    fields = version_answer(body_for(FORMS["an answer"])) | {"reason": "  "}
    page = is_a_page(person.post(f"{WORKS_PAGE}/versions/1/answer", fields), 401)
    assert page.forms == []
    [link] = page.links
    assert person.signs_in(CLIENTS, link) == WORKS_PAGE


@pytest.mark.parametrize(
    ("door", "path", "page"),
    [
        (CLIENTS, f"{WORKS_PAGE}/cancel", WORKS_PAGE),
        (CLIENTS, "/exposures/rotated", "/"),
        (WARDENS, f"/warden/works/{WORK}/seen/0/close", f"/warden/works/{WORK}"),
    ],
)
def test_a_form_that_holds_no_text_has_a_sign_in_that_comes_back(person, door, path, page):
    [link] = is_a_page(person.post(path, {"confirm": "yes"}), 401).links
    assert person.signs_in(door, link) == page
