# Question: p2-s4-spec-form-read (W-564)

The rest of the piece is built and its tests pass: the decode split, `manifest_text` apart from
its not-there case, `spec_form_call.py`, `spec_form_read.py`, the docs, and the tests. The work is
in a WIP commit on `hq/p2-s4-spec-form-read`, which isn't pushed yet. I've hit two stop points.

## 1. The word check refuses `MANIFEST: Final = "package.json"` in `reader.py`

"package" is a listed word. The handoff has me read the root `package.json`, so the name has to be
written once. The lock file's name got past the check the same way this one would:
`word_exceptions.toml` has `[[exception]] file = "src/sds/modules/github/reader.py"`,
`phrase = "LOCK_FILE: Final = \"package-lock.json\""`. But `word_exceptions.toml` is on the
handoff's touch-nothing list, and "the word check refuses a new file or name" is a stop point.

**What I'd do:** add one `[[exception]]` with `file = "src/sds/modules/github/reader.py"`,
`phrase = "MANIFEST: Final = \"package.json\""`, and
`reason = "npm names its manifest so; this is the one place the name is written."`. Tests use the
constant, so no test needs the word. May I edit `word_exceptions.toml` for that one entry?

## 2. When the manifest is not there: the handoff's fallback breaks a rule the reader documents

The lock read has no not-there case for a missing file. A 404 is couldn't check, by
`replies.object_from`, and `test_locked_version.py::test_a_missing_file_is_couldnt_check` holds it.
So the handoff's fallback would apply: "a GitHub 404 for the path is not there". But the reader's
docstring states the opposite as its rule: "Not there is given only where GitHub's reply proves
absence. A 404 never does: GitHub gives it both for what's absent and for what the token can't
see." `replies.NOT_FOUND` says the same. Under the literal fallback, a token that can't see the
repository would read as `NO_MANIFEST`: a definite answer where the truth is couldn't check
(build quality 2).

Options:

- **A (my recommendation):** a 404 for the manifest is not there only once GitHub shows the commit
  exists. One GET of `commits/<commit>`, with the same token and permit, has to name that commit.
  This is the reader's own way of proving absence: `check_run` and `workflow_runs` call
  `_prove_commit` before they answer not there. If the token can read the commit, it can read the
  repository's contents at that commit, so the 404 is about the path. Any other reply, including a
  404 for the commit, is couldn't check. It means one small private change in the reader: a GET
  that gives None on a 404 instead of raising, built from `_send_get`. The lock read keeps its
  behavior byte for byte, and the reader's docstring gains a line for this case.
- **B, the handoff's literal fallback:** a 404 alone is not there. The reader's docstring rule
  would have to be reworded to make an exception for the manifest.
- **C:** never not there. A 404 is couldn't check, as it is for the lock read. Then `NO_MANIFEST`
  can never be given, which is dead code (build quality 6) and goes against D-165's "the module
  refuses the member's manifest".

Which one: A, B, or C?
