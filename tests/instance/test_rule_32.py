"""Rule 32: a setting can only narrow what the code allows. One that can't be read refuses."""

from typing import Any

import pytest

from sds.instance.declarations import Declarations
from sds.instance.kinds import (
    LONGEST_ADDRESS,
    LONGEST_NAME,
    BitwardenId,
    BoundedName,
    Choices,
    DeclarationRefusedError,
    HttpsAddress,
    PrivateName,
    SecretName,
    Switch,
    WholeNumber,
    WholeNumberOrNone,
    WrongTypeError,
)
from sds.record.secret_samples import SECRET_SAMPLES

NUMBERS = (WholeNumber, WholeNumberOrNone)


def number(kind: Any = WholeNumber, **changes: Any):
    said = {"lowest": 2, "highest": 5, "zero_allowed": False} | changes
    return kind(name="limit", meaning="How many.", **said)


def choices(**changes: Any):
    said = {"allowed": frozenset({"a", "b"}), "none_allowed": False} | changes
    return Choices(name="letters", meaning="Which letters.", **said)


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize("value", [2, 3, 5])
def test_rule_32_a_number_inside_its_limits_is_accepted(read, kind, value):
    setting = number(kind)
    assert read(f"limit = {value}", setting).value_of(setting) == value


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize("value", [-3, -1, 0, 1, 6, 10**18])
def test_rule_32_a_number_outside_its_limits_refuses(refused, kind, value):
    (problem,) = refused(f"limit = {value}", number(kind))
    assert problem.startswith("limit: it's outside what the code allows: from 2 to 5")


@pytest.mark.parametrize("kind", NUMBERS)
def test_rule_32_zero_is_accepted_only_where_the_declaration_says_so(read, refused, kind):
    allows = number(kind, zero_allowed=True)
    assert read("limit = 0", allows).value_of(allows) == 0
    assert refused("limit = 0", number(kind))
    assert refused("limit = 1", allows)


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize(("lowest", "highest"), [(0, 5), (-5, 0), (-1, 1), (0, 0)])
def test_rule_32_limits_that_hold_zero_have_to_say_so(read, kind, lowest, highest):
    with pytest.raises(DeclarationRefusedError, match="limit"):
        number(kind, lowest=lowest, highest=highest)
    allows = number(kind, lowest=lowest, highest=highest, zero_allowed=True)
    assert read("limit = 0", allows).value_of(allows) == 0


def test_rule_32_none_is_accepted_only_where_the_declaration_says_so(read, refused):
    allows = number(WholeNumberOrNone)
    assert read('limit = "none"', allows).value_of(allows) is None
    assert refused('limit = "none"', number(WholeNumber))


@pytest.mark.parametrize(("value", "given"), [('["a"]', {"a"}), ('["b", "a"]', {"a", "b"})])
def test_rule_32_allowed_choices_are_accepted(read, value, given):
    setting = choices()
    assert read(f"letters = {value}", setting).value_of(setting) == given


@pytest.mark.parametrize("value", ['["c"]', '["a", "c"]', '["A"]', '["a "]', '[""]'])
def test_rule_32_a_choice_that_is_not_allowed_refuses(refused, value):
    (problem,) = refused(f"letters = {value}", choices())
    assert problem.startswith("letters: it's outside what the code allows")


def test_rule_32_no_choices_is_accepted_only_where_the_declaration_says_so(read, refused):
    allows = choices(none_allowed=True)
    assert read("letters = []", allows).value_of(allows) == frozenset()
    assert refused("letters = []", choices())


def test_rule_32_a_switch_leaves_what_the_code_allows_or_turns_it_off(read):
    setting = Switch(name="restarts", meaning="Whether it restarts.")
    assert read("restarts = true", setting).value_of(setting) is True
    assert read("restarts = false", setting).value_of(setting) is False


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize(
    "missing_limit",
    [
        {"lowest": None},
        {"highest": None},
        {"lowest": float("-inf")},
        {"highest": float("inf")},
        {"highest": float("nan")},
        {"highest": True},
        {"lowest": 6},
        {"zero_allowed": None},
        {"zero_allowed": 1},
    ],
)
def test_rule_32_a_number_that_does_not_say_its_limits_is_refused(kind, missing_limit):
    with pytest.raises(DeclarationRefusedError, match="limit"):
        number(kind, **missing_limit)


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize("left_out", ["lowest", "highest", "zero_allowed"])
def test_rule_32_no_limit_is_assumed_for_a_number(kind, left_out):
    said = {"lowest": 2, "highest": 5, "zero_allowed": False}
    del said[left_out]
    with pytest.raises(TypeError, match=left_out):
        kind(name="limit", meaning="How many.", **said)


@pytest.mark.parametrize(
    "missing_limit",
    [
        {"allowed": None},
        {"allowed": frozenset()},
        {"allowed": {"a"}},
        {"allowed": ["a"]},
        {"allowed": "ab"},
        {"allowed": frozenset({1})},
        {"allowed": frozenset({" "})},
        {"none_allowed": None},
    ],
)
def test_rule_32_choices_that_do_not_say_what_is_allowed_are_refused(missing_limit):
    with pytest.raises(DeclarationRefusedError, match="letters"):
        choices(**missing_limit)


@pytest.mark.parametrize("left_out", ["allowed", "none_allowed"])
def test_rule_32_no_limit_is_assumed_for_choices(left_out):
    said = {"allowed": frozenset({"a"}), "none_allowed": False}
    del said[left_out]
    with pytest.raises(TypeError, match=left_out):
        Choices(name="letters", meaning="Which letters.", **said)


@pytest.mark.parametrize("allowed", [None, frozenset(), {"first"}, "first", frozenset({1})])
def test_rule_32_a_secret_name_that_does_not_say_which_names_is_refused(allowed):
    with pytest.raises(DeclarationRefusedError, match="login"):
        SecretName(name="login", meaning="Which secret.", allowed=allowed)


class Anything(WholeNumber):
    """A kind that accepts every number."""

    def allows(self, value):
        return True


@pytest.mark.parametrize(
    "declared",
    [
        "limit",
        None,
        5,
        WholeNumber,
        Anything(name="limit", meaning="How many.", lowest=2, highest=5, zero_allowed=False),
    ],
)
def test_rule_32_a_kind_that_does_not_say_how_it_narrows_is_refused(declared):
    with pytest.raises(DeclarationRefusedError):
        Declarations([declared])


@pytest.mark.parametrize("text", ["", "limit = \n", "limit = true\n", "limit = [2]\n"])
def test_rule_32_a_setting_that_cannot_be_read_refuses(refused, text):
    (problem,) = refused(text, number())
    assert problem.startswith("limit: ")


# An https address and a bounded name: each narrows to one value of a form the code fixes.

ADDRESS = HttpsAddress(name="service", meaning="Where the service is.")


CONTAINER = PrivateName(name="container", meaning="Which container.")


@pytest.mark.parametrize("value", ["landlord-k0w4c8", "devtest-instance", "a", "a" * 63])
def test_rule_32_a_containers_name_is_accepted(read, value):
    assert read(f'container = "{value}"', CONTAINER).value_of(CONTAINER) == value


@pytest.mark.parametrize(
    "value",
    [
        "landlord.example.test",
        "https://landlord",
        "landlord:8080",
        "landlord/health",
        "10.0.0.1",
        "2130706433",
        "Landlord",
        "landlord-",
        "land_lord",
        "",
        "a" * 64,
    ],
)
def test_rule_32_a_public_host_a_port_or_an_address_is_no_containers_name(refused, value):
    (problem,) = refused(f'container = "{value}"', CONTAINER)
    assert problem == f"container: it's outside what the code allows: {CONTAINER.limit}"


def bounded(longest: Any = 64):
    return BoundedName(name="who", meaning="Which one.", longest=longest)


@pytest.mark.parametrize(
    "value",
    [
        "https://login.example.test",
        "https://login.example.test/",
        "https://login.example.test/application/o/made-up/",
        "https://login.example.test/application/o/made-up/jwks/",
        "https://login.example.test/a%20b/",
    ],
)
def test_rule_32_an_https_address_of_the_allowed_form_is_accepted(read, value):
    assert read(f'service = "{value}"', ADDRESS).value_of(ADDRESS) == value


@pytest.mark.parametrize(
    "value",
    [
        "http://login.example.test/a/",
        "ftp://login.example.test/a/",
        "login.example.test/a/",
        "https:///a/",
        "https://",
        "https://someone@login.example.test/a/",
        "https://someone:word@login.example.test/a/",
        "https://@login.example.test/a/",
        "https://login.example.test:8443/a/",
        "https://login.example.test:/a/",
        "https://login.example.test:x/a/",
        "https://[::1]/a/",
        "https://[/a/",
        "https://a[b/",
        "https://login.example.test]/",
        "https://login.example.test/a[b]/",
        "HTTPS://login.example.test/a/",
        "Https://login.example.test/a/",
        "https:login.example.test/a/",
        "https:/login.example.test/a/",
        "https://login.example.test/a%00b/",
        "https://login.example.test/a%0a/",
        "https://login.example.test/a%0D%0A/",
        "https://login.example.test/a%1f/",
        "https://login.example.test/a%7F/",
        "https://login.example.test/a/?query=1",
        "https://login.example.test/a/?",
        "https://login.example.test/a/#part",
        "https://login.example.test/a/#",
        " https://login.example.test/a/",
        "https://login.example.test/a/ ",
        "https://login.example.test/a b/",
        "https://login.example.test/a/\\t",
        "https://login.example.test/a/\\n",
        "https://login.example.\\ttest/a/",
        "https://login.example.test/a/\\u0000",
        "https://login.example.test/a/\\u007f",
        "https://login.example.test/\\u00e9/",
        "",
        f"https://login.example.test/{'a' * LONGEST_ADDRESS}/",
    ],
)
def test_rule_32_an_address_outside_the_allowed_form_refuses(refused, value):
    (problem,) = refused(f'service = "{value}"', ADDRESS)
    assert problem == f"service: it's outside what the code allows: {ADDRESS.limit}"


def test_rule_32_an_address_says_its_limit():
    assert ADDRESS.limit == (
        f"an https:// address of at most {LONGEST_ADDRESS} characters, with a host, and no user,"
        " port, query, fragment, bracket, space, control character, non-ASCII character, or"
        " secret's shape"
    )


@pytest.mark.parametrize(
    "value",
    [
        "a",
        "made-up-change-manager-client",
        "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        "8b2e4f2c-1d3a-4b5c-9e8f-7a6b5c4d3e2f",
        "42",
        "someone.made-up+tag@example.test",
        "Some_Login",
        "a" * 64,
    ],
)
def test_rule_32_a_name_of_the_allowed_form_is_accepted(read, value):
    setting = bounded()
    assert read(f'who = "{value}"', setting).value_of(setting) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        " a",
        "a ",
        "a b",
        "a\\tb",
        "a\\nb",
        "a\\u0000",
        "a\\u007f",
        "caf\\u00e9",
        "a/b",
        "a:b",
        "a=b",
        "a#b",
        "a" * 65,
    ],
)
def test_rule_32_a_name_outside_the_allowed_form_refuses(refused, value):
    (problem,) = refused(f'who = "{value}"', bounded())
    assert problem == f"who: it's outside what the code allows: {bounded().limit}"


def test_rule_32_a_name_says_its_limit():
    assert bounded().limit == (
        "from 1 to 64 of ASCII letters, digits, and . _ - @ +, with no secret's shape"
    )


@pytest.mark.parametrize("longest", [None, 0, -1, LONGEST_NAME + 1, True, 2.0, "20"])
def test_rule_32_a_name_that_does_not_say_its_longest_within_the_kinds_is_refused(longest):
    with pytest.raises(DeclarationRefusedError, match="who"):
        bounded(longest)


def test_rule_32_no_limit_is_assumed_for_a_name():
    said: dict[str, Any] = {}
    with pytest.raises(TypeError, match="longest"):
        BoundedName(name="who", meaning="Which one.", **said)


def test_rule_32_the_longest_a_name_can_be_holds_a_login_services_longest_client_id(read):
    # Alobar ID (Authentik) gives a client ID of up to 255 characters, and an email up to 254.
    setting = bounded(LONGEST_NAME)
    assert LONGEST_NAME == 255
    assert read(f'who = "{"a" * 255}"', setting).value_of(setting) == "a" * 255


def _in(setting, text):
    return text if setting is not ADDRESS else f"https://login.example.test/{text}/"


@pytest.mark.parametrize("setting", [ADDRESS, bounded(LONGEST_NAME)], ids=["address", "name"])
@pytest.mark.parametrize(
    "shape", range(len(SECRET_SAMPLES)), ids=[kind for kind, _ in SECRET_SAMPLES]
)
def test_rule_32_a_value_with_a_secrets_shape_refuses(setting, shape):
    _, sample = SECRET_SAMPLES[shape]
    assert setting.allows(_in(setting, sample)) is False
    # Of the same length and form, without the shape, it's accepted: the shape is what refuses.
    if " " not in sample:
        assert setting.allows(_in(setting, "a" * len(sample))) is True


# A Bitwarden ID: one UUID in lowercase hex, the form Bitwarden gives every ID.

ID = BitwardenId(name="project", meaning="Which project.")
# Made-up IDs, of the form `uuid.uuid4` gives.
AN_ID = "8b2e4f2c-1d3a-4b5c-9e8f-7a6b5c4d3e2f"


@pytest.mark.parametrize(
    "value", [AN_ID, "00000000-0000-0000-0000-000000000000", "ffffffff-ffff-ffff-ffff-ffffffffffff"]
)
def test_rule_32_a_bitwarden_id_of_the_allowed_form_is_accepted(read, value):
    assert read(f'project = "{value}"', ID).value_of(ID) == value


@pytest.mark.parametrize(
    "value",
    [
        AN_ID.upper(),
        f"{{{AN_ID}}}",
        AN_ID.rpartition("-")[0],
        AN_ID.replace("-", ""),
        f"{AN_ID} ",
        f" {AN_ID}",
        f"{AN_ID}\\n",
        f"{AN_ID}a",
        f"a{AN_ID}",
        f"urn:uuid:{AN_ID}",
        AN_ID.replace("8", "g", 1),
        "",
    ],
)
def test_rule_32_a_bitwarden_id_outside_the_allowed_form_refuses(refused, value):
    (problem,) = refused(f'project = "{value}"', ID)
    assert problem == f"project: it's outside what the code allows: {ID.limit}"
    if value:
        assert value not in problem


def test_rule_32_a_bitwarden_id_says_its_limit():
    assert ID.limit == "a UUID in lowercase hex"


@pytest.mark.parametrize("value", [None, 1, True, [AN_ID], {"id": AN_ID}, AN_ID.encode()])
def test_rule_32_a_bitwarden_id_that_is_not_text_is_the_wrong_type(value):
    with pytest.raises(WrongTypeError):
        ID.typed(value)
