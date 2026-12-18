"""The secret names check: every name the code asks the secret store for is in the inventory, and
every entry in the inventory is used."""

from pathlib import Path
from textwrap import dedent

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.secret_names_check import check_secret_names
from sds.identity_and_secrets.inventory import Kind, Placed, Reached, Secret

ROOT = Path(__file__).parents[2]
ASKED = Secret("made_up_token", Kind.SDS_MAKES, Reached.BY_NAME, ("sds.somewhere.asker",))
PLACED = Secret(
    "made_up_placed",
    Kind.LANDLORD_CREDENTIAL,
    Reached.PLACED,
    ("sds.somewhere.asker",),
    (Placed("the instance's container", Path("/run/made-up/placed")),),
)
ASKER = """
    from pathlib import Path
    from typing import Final

    from sds.identity_and_secrets.store import read
    from sds.somewhere.places import PLACED_FILE

    TOKEN: Final = "made_up_token"


    def token(store, client):
        return read(store, client, TOKEN)
"""
PLACES = """
    from pathlib import Path

    ROOT = Path("/run/made-up")
    PLACED_FILE = ROOT / "placed"
"""


@pytest.fixture
def tree(tmp_path):
    def write(**modules: str) -> Path:
        for name, text in ({"asker": ASKER, "places": PLACES} | modules).items():
            path = tmp_path / "src" / "sds" / "somewhere" / f"{name}.py"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(dedent(text))
        return tmp_path

    return write


def result(root, inventory=(ASKED, PLACED)):
    return run_check("secret names", lambda: check_secret_names(root, inventory))


def test_names_asked_and_entries_used_are_passed(tree):
    checked = result(tree())
    assert checked.answer is Answer.PASSED
    assert checked.examined == "1 asks of the secret store, against 2 secrets in the inventory"


def test_a_name_asked_that_isnt_in_the_inventory_is_failed(tree):
    other = """
        from sds.identity_and_secrets.store import write as put

        def put_it(store, client, value):
            put(store, client, "made_up_other", value)
    """
    checked = result(tree(other=other))
    assert checked.answer is Answer.FAILED
    assert checked.reason == (
        "src/sds/somewhere/other.py:5 asks the secret store for made_up_other,"
        " which the inventory doesn't list"
    )


def test_a_name_asked_through_an_import_is_followed(tree):
    other = """
        from sds.identity_and_secrets.secret_ages import changed_at
        from sds.somewhere.names import ELSEWHERE

        def age(store, client):
            return changed_at(store, client, name=ELSEWHERE)
    """
    names = 'ELSEWHERE = "made_up_elsewhere"\n'
    checked = result(tree(other=other, names=names))
    assert checked.answer is Answer.FAILED
    assert "asks the secret store for made_up_elsewhere" in checked.reason


def test_an_entry_nothing_asks_for_is_failed(tree):
    asker = ASKER.replace("return read(store, client, TOKEN)", "return TOKEN")
    asker += "\n    def other(store, client):\n        return read(store, client, 'made_up_x')\n"
    unused = Secret("made_up_x", Kind.SDS_MAKES, Reached.BY_NAME, ("sds.somewhere.asker",))
    checked = result(tree(asker=asker), (ASKED, PLACED, unused))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "made_up_token is in the inventory, and nothing asks the store for it"


def test_a_placed_entry_whose_file_nothing_reads_is_failed(tree):
    asker = ASKER.replace("from sds.somewhere.places import PLACED_FILE\n", "")
    checked = result(tree(asker=asker))
    assert checked.answer is Answer.FAILED
    assert checked.reason == (
        "made_up_placed is in the inventory, and nothing refers to where it's placed"
    )


def test_an_entry_used_by_a_part_that_isnt_there_is_failed(tree):
    gone = Secret("made_up_token", Kind.SDS_MAKES, Reached.BY_NAME, ("sds.somewhere.gone",))
    checked = result(tree(), (gone, PLACED))
    assert checked.answer is Answer.FAILED
    assert checked.reason == "made_up_token is used by sds.somewhere.gone, which isn't there"


def test_an_ask_whose_name_comes_from_its_caller_is_couldnt_check(tree):
    passed_on = """
        from sds.identity_and_secrets.store import read

        def passes_on(store, client, secret):
            return read(store, client, secret)
    """
    checked = result(tree(passed_on=passed_on))
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == (
        "src/sds/somewhere/passed_on.py:5 takes the secret's name from a parameter or a local"
        " name that no guard holds to a list, which this check can't follow"
    )


GUARDED = """
    from sds.identity_and_secrets.store import read

    NAMES = {"made_up_token": "its file"}

    def asks(store, client, secret):
        \"\"\"A docstring comes before the guard.\"\"\"
        GUARD
        return read(store, client, secret)
"""


def test_a_parameter_a_guard_holds_to_a_list_is_followed(tree):
    inline = GUARDED.replace("GUARD", "if secret not in NAMES:\n            raise ValueError")
    checked = result(tree(guarded=inline))
    assert checked.answer is Answer.PASSED
    assert checked.examined.startswith("2 asks of the secret store")


def test_a_guard_function_imported_from_another_module_is_followed(tree):
    guards = """
        NAMES = ("made_up_token", "made_up_unlisted")

        def check_named(name):
            if name not in NAMES:
                raise ValueError("not named")
    """
    called = GUARDED.replace("GUARD", "check_named(secret)").replace(
        "NAMES = {", "from sds.somewhere.guards import check_named\n    UNUSED = {"
    )
    checked = result(tree(guarded=called, guards=guards))
    assert checked.answer is Answer.FAILED
    assert checked.reason == (
        "src/sds/somewhere/guarded.py:10 asks the secret store for made_up_unlisted,"
        " which the inventory doesn't list"
    )


@pytest.mark.parametrize(
    "guard",
    [
        "print(secret)\n        if secret not in NAMES:\n            raise ValueError",
        "if secret not in NAMES:\n            pass",
        "if secret not in NAMES:\n            raise ValueError\n        secret = 'made_up_other'",
        "if secret not in names():\n            raise ValueError",
    ],
)
def test_a_guard_that_doesnt_hold_the_name_isnt_followed(tree, guard):
    checked = result(tree(guarded=GUARDED.replace("GUARD", guard)))
    assert checked.answer is Answer.COULDNT_CHECK
    assert "src/sds/somewhere/guarded.py" in checked.reason


def test_a_name_with_a_secrets_shape_isnt_repeated(tree):
    shaped = "sk-" + "a" * 24
    other = f"""
        from sds.identity_and_secrets.store import read

        def leak(store, client):
            return read(store, client, "{shaped}")
    """
    checked = result(tree(other=other))
    assert checked.answer is Answer.FAILED
    assert shaped not in checked.reason


def test_a_file_that_isnt_python_is_couldnt_check(tree):
    root = tree(broken="def (:\n")
    checked = result(root)
    assert checked.answer is Answer.COULDNT_CHECK
    assert "src/sds/somewhere/broken.py can't be read" in checked.reason


def test_no_asks_is_couldnt_check(tree):
    asker = ASKER.replace("return read(store, client, TOKEN)", "return TOKEN")
    assert result(tree(asker=asker), (PLACED,)).answer is Answer.COULDNT_CHECK


def test_this_repository_passes():
    found = check_secret_names(ROOT)
    assert (found.problems, found.unchecked) == ((), ())


@pytest.mark.parametrize(
    "asking",
    [
        "from sds.identity_and_secrets import store\n\ndef b(s, c):\n    store.read(s, c, X)\n",
        "import sds.identity_and_secrets.store\n\n"
        "def b(s, c):\n    sds.identity_and_secrets.store.read(s, c, X)\n",
        "def b(s, c):\n    from sds.identity_and_secrets.store import read\n    read(s, c, X)\n",
    ],
)
def test_an_ask_through_the_module_or_a_local_import_is_seen(tree, asking):
    other = asking.replace("X", '"made_up_unlisted"')
    checked = result(tree(other=other))
    assert checked.answer is Answer.FAILED
    assert "asks the secret store for made_up_unlisted" in checked.reason


def test_a_parameter_named_as_a_constant_isnt_followed(tree):
    shadows = """
        from sds.identity_and_secrets.store import read

        TOKEN = "made_up_token"

        def passes_on(store, client, TOKEN):
            return read(store, client, TOKEN)
    """
    checked = result(tree(shadows=shadows))
    assert checked.answer is Answer.COULDNT_CHECK
    assert "src/sds/somewhere/shadows.py:7 takes the secret's name" in checked.reason


def test_a_name_read_off_an_imported_module_is_followed(tree):
    other = """
        from sds.identity_and_secrets.store import read
        from sds.somewhere import names

        def ask(store, client):
            return read(store, client, names.ELSEWHERE)
    """
    checked = result(tree(other=other, names='ELSEWHERE = "made_up_elsewhere"\n'))
    assert checked.answer is Answer.FAILED
    assert "asks the secret store for made_up_elsewhere" in checked.reason
