"""The pins check, on trees built under `tmp_path`.

The lock's key for its entries is a word the model lists, so every lock here is built with the
check's own constant for it.
"""

import json

import pytest

from sds.checks.pins_check import ENTRIES_KEY, LOCK_FILE, PROJECT_FILE, check_pins
from sds.checks.result import Answer
from sds.checks.run_check import run_check

HASH = "sha256:" + "a1" * 32
REGISTRY = '{ registry = "https://pypi.example/simple" }'
SDIST = f'{{ url = "https://example.test/a.tar.gz", hash = "{HASH}" }}'
WHEEL = f'{{ url = "https://example.test/a.whl", hash = "{HASH}" }}'
PROJECT_ENTRY = (
    f'[[{ENTRIES_KEY}]]\nname = "demo"\nversion = "0.1.0"\nsource = {{ editable = "." }}\n'
)


def entry(
    name="idna",
    version="3.10",
    source: str | None = REGISTRY,
    sdist: str | None = SDIST,
    wheels: tuple[str, ...] | None = (WHEEL,),
):
    lines = [f"[[{ENTRIES_KEY}]]", f'name = "{name}"', f'version = "{version}"']
    lines += [f"source = {source}"] if source is not None else []
    lines += [f"sdist = {sdist}"] if sdist is not None else []
    lines += [f"wheels = [{', '.join(wheels)}]"] if wheels is not None else []
    return "\n".join(lines) + "\n"


def project(dependencies=("idna==3.10",), dev=()):
    return (
        f'[project]\nname = "demo"\ndependencies = {json.dumps(list(dependencies))}\n\n'
        f"[dependency-groups]\ndev = {json.dumps(list(dev))}\n"
    )


def lock(*entries, version="1"):
    return f"version = {version}\n\n" + "\n".join((PROJECT_ENTRY, *entries))


@pytest.fixture
def check(tmp_path):
    """Write the two files, then run the check on the tree."""

    def write_and_check(project_text=None, lock_text=None):
        (tmp_path / PROJECT_FILE).write_text(project() if project_text is None else project_text)
        (tmp_path / LOCK_FILE).write_text(lock(entry()) if lock_text is None else lock_text)
        return run_check("pins", lambda: check_pins(tmp_path))

    return write_and_check


def assert_failed(checked, *parts):
    assert checked.answer is Answer.FAILED, checked
    for part in parts:
        assert part in checked.reason


def assert_couldnt_check(checked, *parts):
    assert checked.answer is Answer.COULDNT_CHECK, checked
    for part in parts:
        assert part in checked.reason


def test_a_tree_pinned_by_version_and_hash_passes(check):
    checked = check()

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined == "2 locked dependencies and direct requirements"


def test_a_requirement_with_extras_and_a_marker_passes(check):
    requirement = 'psycopg[binary, pool]==3.3.9 ; python_version >= "3.12"'

    checked = check(project((requirement,)), lock(entry("psycopg", "3.3.9")))

    assert checked.answer is Answer.PASSED, checked


def test_names_are_compared_as_pep_503_normalizes_them(check):
    checked = check(project(("Foo.Bar__baz==1.0",)), lock(entry("foo-bar-baz", "1.0")))

    assert checked.answer is Answer.PASSED, checked


def test_a_dependency_with_wheels_only_passes(check):
    checked = check(lock_text=lock(entry(sdist=None)))

    assert checked.answer is Answer.PASSED, checked


def test_a_name_locked_twice_passes_when_the_pin_is_one_of_its_versions(check):
    checked = check(lock_text=lock(entry(version="3.9"), entry()))

    assert checked.answer is Answer.PASSED, checked


UNPINNED = [
    "idna>=3.10",
    "idna~=3.10",
    "idna",
    "idna[x]",
    "idna @ https://example.test/idna-3.10.whl#sha256=" + "b2" * 32,
    "idna==3.*",
    "idna==3.10,<4",
    "idna<4,==3.10",
    "idna===3.10",
    "idna!=3.10",
]


@pytest.mark.parametrize("requirement", UNPINNED)
def test_a_direct_requirement_not_pinned_to_one_version_fails(check, requirement):
    checked = check(project((requirement,)))

    assert_failed(checked, f"{PROJECT_FILE}: idna in [project].dependencies isn't pinned")
    assert "https" not in checked.reason
    assert "b2b2" not in checked.reason


def test_a_dev_requirement_not_pinned_fails(check):
    checked = check(project(dev=("pytest>=9",)), lock(entry(), entry("pytest", "9.2.0")))

    assert_failed(checked, "pytest in [dependency-groups].dev isn't pinned")


def test_a_requirement_with_no_name_is_named_by_its_place(check):
    checked = check(project(("idna==3.10", "==1.0")))

    assert_failed(checked, "requirement 2 in [project].dependencies isn't pinned")


def test_a_pin_the_lock_holds_at_another_version_fails(check):
    checked = check(lock_text=lock(entry(version="3.9")))

    assert_failed(checked, f"idna is pinned to 3.10, but {LOCK_FILE} holds 3.9")


def test_a_pin_the_lock_doesnt_hold_fails(check):
    checked = check(project(("idna==3.10", "httpx==0.29.0")))

    assert_failed(checked, f"httpx is pinned to 0.29.0, but {LOCK_FILE} doesn't hold it")


@pytest.mark.parametrize(
    "source",
    [
        '{ git = "https://example.test/idna.git?rev=1#abc" }',
        '{ url = "https://example.test/idna.whl" }',
        '{ path = "idna.whl" }',
        '{ directory = "idna" }',
        '{ editable = "." }',
        '{ registry = "https://pypi.example/simple", git = "x" }',
        "{ registry = 3 }",
    ],
)
def test_a_dependency_not_from_a_registry_fails(check, source):
    checked = check(lock_text=lock(entry(source=source)))

    assert_failed(checked, f"{LOCK_FILE}: idna 3.10 isn't from a registry")


@pytest.mark.parametrize("wheels", [None, ()])
def test_a_dependency_with_no_sdist_or_wheel_fails(check, wheels):
    checked = check(lock_text=lock(entry(sdist=None, wheels=wheels)))

    assert_failed(checked, f"{LOCK_FILE}: idna 3.10 has no sdist or wheel")


@pytest.mark.parametrize(
    "unhashed",
    [
        '{ url = "https://example.test/a.tar.gz" }',
        '{ url = "https://example.test/a.tar.gz", hash = "sha256:" }',
        '{ url = "https://example.test/a.tar.gz", hash = "md5:' + "c3" * 16 + '" }',
        '{ url = "https://example.test/a.tar.gz", hash = "sha256:' + "C3" * 32 + '" }',
        '{ url = "https://example.test/a.tar.gz", hash = 7 }',
    ],
)
def test_an_sdist_without_a_sha256_hash_fails(check, unhashed):
    checked = check(lock_text=lock(entry(sdist=unhashed)))

    assert_failed(checked, f"{LOCK_FILE}: idna 3.10 has an sdist without a sha256 hash")
    assert "c3c3" not in checked.reason.lower()


@pytest.mark.parametrize(("bare", "counted"), [(1, "a wheel"), (2, "2 wheels")])
def test_each_wheel_without_a_sha256_hash_is_counted(check, bare, counted):
    wheels = (WHEEL, *['{ url = "https://example.test/b.whl" }'] * bare)

    checked = check(lock_text=lock(entry(wheels=wheels)))

    assert_failed(checked, f"{LOCK_FILE}: idna 3.10 has {counted} without a sha256 hash")


def test_the_project_itself_is_left_out(check):
    checked = check(lock_text=lock(entry()).replace("demo", "Demo"))

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined.startswith("2 ")


def test_a_tree_with_nothing_to_examine_couldnt_check(check):
    checked = check(project(()), lock())

    assert_couldnt_check(checked, "examined no")


@pytest.mark.parametrize("name", [PROJECT_FILE, LOCK_FILE])
def test_a_missing_file_couldnt_check(check, tmp_path, name):
    check()
    (tmp_path / name).unlink()

    checked = run_check("pins", lambda: check_pins(tmp_path))

    assert_couldnt_check(checked, f"{name} is missing")


def test_a_file_that_cant_be_read_couldnt_check(check, tmp_path):
    check()
    (tmp_path / LOCK_FILE).unlink()
    (tmp_path / LOCK_FILE).mkdir()

    checked = run_check("pins", lambda: check_pins(tmp_path))

    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == f"{LOCK_FILE} can't be read: IsADirectoryError"


@pytest.mark.parametrize(
    ("name", "text", "error"),
    [
        (PROJECT_FILE, '[project\nname = "demo"', "TOMLDecodeError"),
        (LOCK_FILE, b"version = 1\n# \xff\n", "UnicodeDecodeError"),
    ],
)
def test_a_file_that_isnt_valid_toml_couldnt_check(check, tmp_path, name, text, error):
    check()
    target = tmp_path / name
    target.write_bytes(text if isinstance(text, bytes) else text.encode())

    checked = run_check("pins", lambda: check_pins(tmp_path))

    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == f"{name} isn't valid TOML: {error}"


@pytest.mark.parametrize("version", ["2", "true", "1.0", '"1"'])
def test_a_lock_of_another_version_couldnt_check(check, version):
    checked = check(lock_text=lock(entry(), version=version))

    assert_couldnt_check(checked, f"{LOCK_FILE} is version ", "reads only version 1")


def test_a_lock_with_no_version_couldnt_check(check):
    checked = check(lock_text=lock(entry()).replace("version = 1\n", ""))

    assert_couldnt_check(checked, f"{LOCK_FILE} has no version")


BAD_PROJECTS = [
    ('name = "demo"\n', "[project]"),
    ("[project]\ndependencies = []\n", "[project].name"),
    ('[project]\nname = "demo"\ndependencies = "idna==3.10"\n', "[project].dependencies"),
    ('[project]\nname = "demo"\ndependencies = [1]\n', "[project].dependencies"),
    (
        '[project]\nname = "demo"\ndependencies = []\n'
        '[dependency-groups]\ndev = [{ include-group = "x" }]\n',
        "[dependency-groups].dev",
    ),
    ('dependency-groups = 3\n[project]\nname = "demo"\ndependencies = []\n', "[dependency-groups]"),
]


@pytest.mark.parametrize(("text", "key"), BAD_PROJECTS)
def test_a_project_file_of_another_shape_couldnt_check(check, text, key):
    checked = check(project_text=text)

    assert_couldnt_check(checked, f"{PROJECT_FILE}: {key} isn't")


BAD_ENTRIES = [
    (f'[[{ENTRIES_KEY}]]\nversion = "1"\n', f"{ENTRIES_KEY}[1].name"),
    (f'[[{ENTRIES_KEY}]]\nname = "idna"\n', f"{ENTRIES_KEY}[1].version"),
    (entry(source=None), f"{ENTRIES_KEY}[1].source"),
    (entry(source='"pypi"'), f"{ENTRIES_KEY}[1].source"),
    (entry(sdist='"a.tar.gz"'), f"{ENTRIES_KEY}[1].sdist"),
    (entry(wheels=('"a.whl"',)), f"{ENTRIES_KEY}[1].wheels"),
]


@pytest.mark.parametrize(("text", "key"), BAD_ENTRIES)
def test_a_lock_entry_of_another_shape_couldnt_check(check, text, key):
    checked = check(lock_text=lock(text))

    assert_couldnt_check(checked, f"{LOCK_FILE}: {key} isn't")


def test_a_lock_without_entries_couldnt_check(check):
    checked = check(lock_text="version = 1\n")

    assert_couldnt_check(checked, f"{LOCK_FILE}: {ENTRIES_KEY} isn't")


def test_a_lock_entry_that_isnt_a_table_couldnt_check(check):
    checked = check(lock_text=f"version = 1\n{ENTRIES_KEY} = [1]\n")

    assert_couldnt_check(checked, f"{LOCK_FILE}: {ENTRIES_KEY}[0] isn't")


def test_wheels_that_arent_a_list_couldnt_check(check):
    text = entry(wheels=None) + f"wheels = {WHEEL}\n"

    checked = check(lock_text=lock(text))

    assert_couldnt_check(checked, f"{LOCK_FILE}: {ENTRIES_KEY}[1].wheels isn't")


def test_the_project_built_from_a_virtual_source_is_left_out(check):
    text = lock(entry()).replace('editable = "."', 'virtual = "."')

    checked = check(lock_text=text)

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined.startswith("2 ")


def test_a_registry_copy_under_the_projects_name_is_examined(check):
    checked = check(lock_text=lock(entry(), entry("Demo", "0.1.0")))

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined.startswith("3 ")


@pytest.mark.parametrize(
    "source",
    ['{ git = "https://example.test/demo.git" }', '{ editable = "demo" }', '{ virtual = "src" }'],
)
def test_another_source_under_the_projects_name_fails(check, source):
    checked = check(lock_text=lock(entry(), entry("demo", "0.2.0", source=source)))

    assert_failed(checked, f"{LOCK_FILE}: demo 0.2.0 isn't from a registry")


def test_missing_direct_requirements_couldnt_check(check):
    checked = check(project_text='[project]\nname = "demo"\n')

    assert checked.answer is Answer.COULDNT_CHECK, checked
    assert checked.reason == f"{PROJECT_FILE}: [project].dependencies is missing"


@pytest.mark.parametrize("key", ["dependencies", "optional-dependencies"])
def test_requirements_read_from_outside_the_file_couldnt_check(check, key):
    text = f'[project]\nname = "demo"\ndynamic = ["version", "{key}"]\ndependencies = []\n'

    checked = check(project_text=text)

    assert checked.answer is Answer.COULDNT_CHECK, checked
    assert checked.reason == (
        f"{PROJECT_FILE}: [project].dynamic names {key}, so they aren't in {PROJECT_FILE}"
    )


def test_a_project_with_no_groups_or_extras_passes(check):
    checked = check(project_text='[project]\nname = "demo"\ndependencies = ["idna==3.10"]\n')

    assert checked.answer is Answer.PASSED, checked


def test_a_requirement_in_any_group_is_checked(check):
    text = project(dev=("idna==3.10",)) + 'lint = ["ruff>=1"]\n'

    checked = check(project_text=text)

    assert_failed(checked, "ruff in [dependency-groups].lint isn't pinned")


def test_a_requirement_in_an_extra_is_checked(check):
    text = project() + '\n[project.optional-dependencies]\nfast = ["idna==3.10", "orjson"]\n'

    checked = check(project_text=text)

    assert_failed(checked, "orjson in [project.optional-dependencies].fast isn't pinned")


def test_pinned_extras_and_groups_are_counted_and_pass(check):
    text = (
        project(dev=("idna==3.10",))
        + 'lint = ["idna==3.10"]\n\n[project.optional-dependencies]\nfast = ["idna==3.10"]\n'
    )

    checked = check(project_text=text)

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined.startswith("5 ")


BAD_REQUIREMENT_LISTS = [
    ('dynamic = "dependencies"\n', "[project].dynamic"),
    ("optional-dependencies = 3\n", "[project.optional-dependencies]"),
    ('optional-dependencies = { fast = "idna==3.10" }\n', "[project.optional-dependencies].fast"),
    ("optional-dependencies = { fast = [1] }\n", "[project.optional-dependencies].fast"),
]


@pytest.mark.parametrize(("line", "key"), BAD_REQUIREMENT_LISTS)
def test_a_requirement_list_of_another_shape_couldnt_check(check, line, key):
    text = '[project]\nname = "demo"\ndependencies = []\n' + line

    checked = check(project_text=text)

    assert_couldnt_check(checked, f"{PROJECT_FILE}: {key} isn't")


def test_a_group_that_isnt_a_list_couldnt_check(check):
    checked = check(project_text=project() + 'lint = "ruff==1"\n')

    assert_couldnt_check(checked, f"{PROJECT_FILE}: [dependency-groups].lint isn't")
