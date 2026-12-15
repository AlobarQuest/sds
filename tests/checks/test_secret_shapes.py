"""The BWS access token's shape is declared once, as `BWS_ACCESS_TOKEN`, and the list of secret
shapes holds that one pattern. Each token here is joined from pieces when the tests run, so that
this file holds none."""

from sds.checks.secret_shapes import BWS_ACCESS_TOKEN, SECRET_SHAPES, redacted

# A made-up token of the shape: "0.", a UUID, ".", and a client secret and key.
TOKEN = "0" + "." + "12345678-1234-1234-1234-123456789abc" + "." + "madeup" + ":" + "a1" * 8


def test_the_list_holds_the_bws_access_tokens_one_pattern():
    assert ("BWS access token", BWS_ACCESS_TOKEN) in SECRET_SHAPES
    assert [kind for kind, pattern in SECRET_SHAPES if pattern is BWS_ACCESS_TOKEN] == [
        "BWS access token"
    ]


def test_the_patterns_text_is_the_one_copied_from_security_standards():
    assert BWS_ACCESS_TOKEN.pattern == r"0\.[0-9a-f-]{36}\.[A-Za-z0-9+/=:_-]{20,}"


def test_a_made_up_token_is_of_the_shape_and_is_redacted():
    assert BWS_ACCESS_TOKEN.fullmatch(TOKEN) is not None
    assert redacted(f"login with {TOKEN} failed") == "login with <BWS access token> failed"
