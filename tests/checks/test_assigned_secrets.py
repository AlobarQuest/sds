"""Each value here is joined from pieces shorter than the shape's shortest value when the tests run,
so that this file holds none: the secrets check examines it too."""

import pytest

from sds.checks.assigned_secrets import KIND, holds_an_assigned_secret, redacted

# A 32-hex provider key, and a mixed password, neither with a prefix of its own.
HEX_KEY = "9f86d081" + "884c7d65" + "9a2feaa0" + "c55ad015"
MIXED = "Xk9fL2pQ" + "7mR4vT8w"


@pytest.mark.parametrize(
    "text",
    [
        "API" + "_KEY=" + HEX_KEY,
        "export GITHUB" + "_TOKEN=" + HEX_KEY,
        "password" + ' = "' + MIXED + '"',
        "db_pass" + "word: " + MIXED,
        '{"client' + '_secret": "' + MIXED + '"}',
        "const apiKey" + " = '" + MIXED + "';",
        "SECRET" + "_KEY := `" + HEX_KEY + "`",
    ],
    ids=["env", "export", "python", "yaml", "json", "javascript", "go"],
)
def test_a_secret_named_key_assigned_a_random_literal_is_found(text):
    assert holds_an_assigned_secret(text)


@pytest.mark.parametrize(
    "text",
    [
        "password" + ' = ""',
        "API" + "_KEY=${API" + "_KEY}",
        "password: {{ vault" + ".db }}",
        "API" + "_KEY=<your" + "-key>",
        "password" + ' = "change' + 'me12345678"',
        "api" + '_key = "your-api-' + 'key-here-1"',
        "TOKEN" + "=example" + "Token1234",
        "password" + ' = "test' + 'Pass12345"',
        "password" + ' = "dummy' + 'Value12345"',
        "SECRET" + "=xxxxxxxx" + "xxxx1234",
    ],
    ids=[
        "empty",
        "variable",
        "template",
        "angle",
        "changeme",
        "your",
        "example",
        "test",
        "dummy",
        "x",
    ],
)
def test_a_placeholder_is_left_alone(text):
    assert not holds_an_assigned_secret(text)


@pytest.mark.parametrize(
    "text",
    [
        "password" + ' = "Ab1' + 'cD2"',
        "TOKEN" + "=aaaa1111" + "aaaa1111",
        "token" + " = self.github" + "_token_value",
        "password" + ' = os.environ["DB' + '_PASSWORD"]',
        "api" + "_key = settings" + ".get('key1')",
        "version" + " = " + HEX_KEY,
        "tokenizer" + ' = "' + MIXED + '"',
        "if token" + ' == "' + MIXED + '":',
    ],
    ids=[
        "short",
        "low entropy",
        "no digit",
        "a lookup",
        "a call",
        "not secret-named",
        "longer name",
        "comparison",
    ],
)
def test_what_isnt_a_literal_secret_is_left_alone(text):
    assert not holds_an_assigned_secret(text)


@pytest.mark.parametrize(
    "text",
    [
        "OBSERVER" + '_SECRET = "' + "3f2a9c1e-" + "7b4d-4e8a-" + "9c1f-" + "2d8e6a4b0c9f" + '"',
        "const token" + " = process.env" + ".APP_TOKEN_V2;",
        "claim" + "_token=claim1" + ".other_thing",
        "CSRF" + '_SECRET="dev-only-' + 'csrf-value-32"',
    ],
    ids=["a secret's id", "a dotted reference", "an attribute", "words"],
)
def test_an_id_a_reference_or_words_is_left_alone(text):
    """A secret's id is how the estate names a secret in code, not the secret."""
    assert not holds_an_assigned_secret(text)


def test_a_key_with_a_readable_prefix_is_still_found():
    assert holds_an_assigned_secret("API" + "_KEY=live_" + MIXED + "Zq7")


@pytest.mark.parametrize(
    "text",
    [
        "token" + " = process.env" + ".SERVICE2_API2" + "_TOKEN2;",
        "api" + "_key = config2" + ".keys3.main4",
    ],
    ids=["environment", "attributes"],
)
def test_a_dotted_reference_with_digits_is_left_alone(text):
    assert not holds_an_assigned_secret(text)


def test_a_dotted_literal_with_a_long_first_part_is_still_found():
    assert holds_an_assigned_secret("token" + "=" + MIXED + "Zq7aB2c9dE4" + "." + MIXED)


def test_an_assigned_secret_is_redacted_by_its_kind():
    text = "path/API" + "_KEY=" + HEX_KEY + ".yml"
    assert redacted(text) == "path/API" + f"_KEY=<{KIND}>"
    assert redacted("path/API" + "_KEY=${API" + "_KEY}") == "path/API" + "_KEY=${API" + "_KEY}"
