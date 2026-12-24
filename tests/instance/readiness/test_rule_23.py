"""Rule 23: a secret goes from the store to the thing that uses it, and is never printed."""

import json

from sds.modules.github.reader import LOCK_FILE, MANIFEST
from tests.instance.readiness.conftest import HOST, LOCK_TEXT, git

# Made up here, and joined so that no file holds a secret's shape.
VALUE = "Zq7" + "vK2mP9xW4tR8"
TOKEN = "gh" + "p_" + "a1B2" * 10
FILES = {
    MANIFEST: json.dumps(
        {
            "scripts": {"test": f"KEY={VALUE} node --test"},
            "dependencies": {"ms": f"https://{TOKEN}@example.test/ms"},
        }
    ),
    LOCK_FILE: LOCK_TEXT,
    ".env.local": f'QUOTED="a\\"b\n{VALUE.upper()}=\n\\"{VALUE.upper()}A=\n"\n',
    ".env": f'API_KEY={VALUE}\nexport OTHER="{VALUE}\nHIDDEN{VALUE.upper()}=\n"\nLAST=1\n',
    "Dockerfile": f"FROM node\nENV API_KEY={VALUE}\nEXPOSE {VALUE}\n",
    "server.js": f'get("/{TOKEN}/health"); const key = "{VALUE}"; process.env.API_KEY;\n',
    f"{TOKEN}.js": 'get("/commit");\n',
    ".github/workflows/deploy.yml": f"env:\n  KEY: {VALUE}\n  B: ${{{{ secrets.DEPLOY_KEY }}}}\n",
}


def test_rule_23_a_secret_in_the_apps_files_is_in_no_file_or_line_and_its_setting_is_named(
    clone_of, run
):
    clone = clone_of(FILES)
    git("remote", "set-url", "origin", f"https://a:{TOKEN}@github.com/example-owner/b", at=clone)

    ran = run(clone, HOST)

    assert ran.code == 0
    for text in (ran.said, ran.draft, ran.report):
        assert VALUE.lower() not in text.lower()
        assert TOKEN not in text
    assert "`API_KEY`, `LAST`, `OTHER`, `QUOTED`" in ran.report
    assert "DEPLOY_KEY" in ran.draft
    assert 'repository = "b"' in ran.draft


def test_rule_23_an_address_that_holds_a_credential_is_refused_and_never_repeated(clone_of, run):
    ran = run(clone_of({}), f"https://a:{TOKEN}@{HOST}")

    assert ran.code == 2
    assert TOKEN not in ran.said
    assert not ran.out.exists()
