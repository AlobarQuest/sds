# See every client page with made-up data

One command writes every page a client can see in Change Manager, in each state it can be in, as
HTML files. The real page code makes them, from a made-up client. It needs no server, no database,
and no sign-in.

```sh
SDS_PAGES_FOLDER=/var/tmp/client-pages uv run --frozen pytest tests/change_manager/made_up_pages
```

Then open `index.html` in that folder. It links every page. The command makes the folder if it isn't
there, and replaces the pages it wrote before. Don't commit the files.

## What's there

- `home`: the works, onboardings, and exposed credentials that wait for the client come first.
- `work-…`: a work at each stage, and one that waits, is stuck, stopped, held, refused, expired,
  cancelled, closed, or finished. `work-with-every-kind-of-entry` has a sentence for each kind.
- `onboarding-…`: an onboarding in each form.
- `directives-…`: the directives and version limits.
- `after-a-form-…` and `after-a-directives-form-…`: the page after a form that wasn't taken.
- `error-…` and `signed-out-home`: what couldn't be read or found, and the page before sign-in.
- `sign-in-…`: signing in and out as the client: a sign-in that was refused or couldn't be checked,
  the pages after signing out, and an address or a request that Change Manager can't answer.
- `typed-…`: for each form with typed text, the page when the session has ended
  (`…-signed-out`), the form opened again with the text in it (`…-filled-in`), the page when the
  text was refused (`…-not-taken`), and, where the form can go, the page once it has gone
  (`…-form-gone`).
- `warden-…`: the Warden's versions of the last two, and the Warden's pages signed out. The rest of
  the Warden's pages aren't there.

## Add a page or a state

- Tell a new made-up work in `tests/change_manager/made_up_works/conftest.py`.
- Name its page in `tests/change_manager/made_up_pages/conftest.py`.
- Use made-up names only.

The same command checks each page. It fails when a page shows the name of a kind of entry, `true`,
`false`, `null`, JSON, a fingerprint, or a commit hash outside the closed technical detail.

## Where the words are

All in `src/sds/change_manager/`:

- `page_text.py`, `directive_text.py`, and `act_text.py`: the fixed text.
- `entry_text.py`: the sentence for each kind of entry. A new kind needs one, or a test fails.
- `version_shown.py`: a proposal version's parts.

A page's words are chosen when it's shown, so a change to them changes older work's pages too. A
proposal's own words are stored, so a change to those (`src/sds/intake/*_texts.py`) applies to new
versions only.
