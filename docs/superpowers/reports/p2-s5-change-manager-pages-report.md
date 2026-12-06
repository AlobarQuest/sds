Outcome: done

# Report: Change Manager's pages (step 5, piece e3)

Worker W-460, branch `hq/p2-s5-change-manager-pages`, from `origin/main` at `90c6b1d`; PR #98
(open, not merged). `origin/main` had nothing new to merge when I fetched it before the push.

## What I built

- **`page_routes.py`** mounts three routes through an `APIRouter`:
  - `GET /`: signed out, a page whose only link is `/sign-in`. Signed in, every work from
    `caller.read(token)`, each linked to its page, then the unread works.
  - `GET /works/{work}`: one work's page from the same read. A name the read doesn't hold is a 404
    page.
  - `POST /works/{work}/versions/{number}/answer`: an `async def` that runs choice 7's steps in
    order. It checks the `Origin` (403, nothing read), then the session (401, before the body).
    Next it reads the body under the cap (413) as a strict url-encoded form (400). Last, the
    re-read and the answer run through `run_in_threadpool`.
  - The page routes are plain `def`, as bound methods of one small class, so ruff's complexity
    limit holds.
- **`pages.py`** builds HTML with the standard library. JSON can give a lone surrogate, which UTF-8
  can't encode. Each such character is shown as `?`, so one value can't turn a page into a 500. A
  work whose name holds one has no link. Every value that isn't fixed text goes
  through `html.escape(value, quote=True)`: names, members, place, entry column names and values,
  content parts, and the fingerprint. A value that isn't text is shown as JSON, then escaped.
  - The pages have no script, no style, and no template.
  - Every page and the 303 send `PAGE_HEADERS`: `Cache-Control: no-store`,
    `Referrer-Policy: same-origin`, choice 8's CSP, and `X-Content-Type-Options: nosniff`.
  - Signed-in pages carry the sign-out form.
- **`page_text.py`** holds every fixed text:
  - `PART_LABELS`, in `PARTS` order.
  - `CANT_ANSWER_TEXT`, keyed by each `CantAnswer` member's name and `CouldntRead`.
  - `UNREAD_TEXT`, keyed by each `Unreadable` member's name.
  - `REFUSED`, built by iterating `Refusal`: 403 for `LOGIN_REFUSED`, 409 for the rest, with a
    fixed fallback text.
  - The `CantAnswer` and `Unreadable` names are strings because `sds.decide` and `sds.record` are
    in the light-import test's `HEAVY`. Tests hold the key sets equal to the enums.
- **`answer_form.py`** holds the field names (`fingerprint`, `choice`, `reason`) that the page and
  the route share.
  - `is_a_form` accepts exactly one `Content-Type` of `application/x-www-form-urlencoded`, with no
    parameter but `charset=utf-8`.
  - `body_under_the_cap` counts while it reads `request.stream()` and stops at `MOST_BYTES`
    (200,000).
  - `posted_answer` parses with `parse_qsl(..., keep_blank_values=True, strict_parsing=True,
    encoding="utf-8", errors="strict", max_num_fields=3)` after a strict UTF-8 decode.
- **`sign_in_parts.py`** gains the following:
  - `WORKS_PATH`.
  - `is_its_own(path)`: `/`, `FIXED_PATHS`, `/works`, or a path under it. The callback path is
    judged by it, so `/works` and `/works/...` are refused, naming `change_manager_address` and
    never its value.
  - `SignInParts.origin`: `https://` plus `host_and_path`'s host, lowercased.
  - `from_its_own_origin(headers, origin)`, the one home of the check: exactly one `Origin`
    header, equal after lowercasing. An absent header, `null`, or another origin is refused.
- **`sign_in_routes.py`**: `_clear_cookie` is now the public `clear_cookie`, and the pages use it.
  `sign_in_routes` takes the `origin`. Sign-out refuses another origin before it reads the cookie,
  with a 403 `origin_refused` in e2c's one error shape, ending no session and clearing no cookie.
- **`application.py`** takes a `caller` part and mounts the pages. **`__init__.py`**'s "Takes in"
  and "Gives out" describe the pages.

## Small choices I made (the model leaves them open)

1. **A work's link** is `/works/` plus the whole name, percent-escaped with `quote(name, safe="")`.
   The routes use `{work:path}`, so a name holding `/`, spaces, quotes, or `%` still reaches its
   page. This covers a reported fact's work (`reported fact: [...]`) and a request named by what a
   person typed.
   - "Checked for its characters" means this: a name that's empty, `.`, or `..` can't be a link.
     A browser would rewrite it as a dot segment, or it names no page. Such a work is listed
     without a link and with fixed text, and its route gives 404.
   - Tests take a fact-shaped name, a name with spaces and `&`, and `made-up/../work` from link to
     page to form action.
2. **A read refused for a reason other than `LOGIN_REFUSED`** (on `/`, a work's page, or the
   re-read) gives that refusal's fixed text and status (409) and keeps the session.
3. **A re-read where the work or the version is gone**, or a version number that isn't ASCII
   digits, gives a 404 page and sends nothing.
4. **`LOGIN_REFUSED`** has four sites: `/`, a work's page, the re-read, and the answer. Each one
   ends the session, clears the cookie through `clear_cookie`, and gives a 403 page whose only
   link is `/sign-in`.
5. **The answer route doesn't check `may_answer` before sending.** The form shows only when
   `may_answer`, but on a POST the instance is the authority, and its refusal (`CANT_ANSWER`,
   `ANOTHER_ANSWER`) maps to fixed text.
6. **Status codes for the body:** a wrong content type is 400, the same as a form that isn't an
   answer. A body over the cap is 413.
7. **A blank reason is sent as `None`.** A browser always posts `reason=`, and the instance refuses
   a blank reason (`add_an_answer` requires `None` or text that isn't blank).
8. **`MOST_BYTES` is 200,000**, a constant in `answer_form.py` and not a setting. It fits the
   instance's 64 KiB reason with each byte escaped as three.
9. **An `Origin`-refused answer** gets an HTML 403 page with a sign-in link, so the route reads
   nothing, not even the session. Sign-out's refusal stays in e2c's JSON error shape, as choice 12
   says.

## Tests and checks

- **Base:** 7,957 tests collected at `90c6b1d` (`pytest --collect-only`). **Now:** 8,101.
- **Failing before the code**, each one seen. One exception: I wrote the `sign_in_parts.py` change
  before its tests. To show the tests failing, I set the change aside in a copy, ran them against
  the file at `90c6b1d`, then put the change back.
  - `test_rule_20.py`'s two new `/works` cases failed against the old `sign_in_parts.py`:
    `2 failed, 29 passed`.
  - The new `test_sign_in_parts.py` and `test_sign_in_routes.py` tests stopped at collection with
    `ImportError` (`WORKS_PATH`, `is_its_own`, `from_its_own_origin`). With the new parts but the
    old routes, the three sign-out `Origin` refusals and the own-paths test failed.
  - `test_pages.py` and `test_answer_route.py` stopped at collection with `ModuleNotFoundError:
    No module named 'sds.change_manager.answer_form'`. The "done when" test is in
    `test_answer_route.py`.
  - The new `test_rule_23.py` function and every call site given `caller=` failed on the old
    application with an unexpected keyword. The `LOADED` test failed on the missing modules.
  - After `/code-review`, the three `test_a_form_type_with_another_charset_or_parameter_is_a_400`
    cases failed before `is_a_form` changed: `3 failed, 1 passed`.
  - `test_the_origin_is_judged_before_the_session` (another origin, no session: 403, no body read)
    failed with the two checks swapped in the route (`1 failed`). It passes as built. Before it,
    no test told the two orders apart.
  - `test_a_value_utf_8_cant_hold_is_shown_replaced_and_its_work_has_no_link` failed with a 500
    (`UnicodeEncodeError`) before `pages.py` replaced such characters.
  - Two tests passed when first written, proving behavior that was already there: a work named
    `made-up/versions/1/answer` goes from link to page and is answered under its own name, and
    an answer route's page has `PAGE_HEADERS`.
- **The "done when" test**
  (`test_done_when_a_signed_in_person_approves_and_the_record_holds_it_as_theirs`) goes through the
  real instance with `real_caller_checking_logins`. It does the following:
  1. Signs in at the made-up login service: the start, a token the service signs with the start's
     nonce, then the callback.
  2. Gets the work's page and parses its form out of the HTML.
  3. Posts exactly those fields with Change Manager's `Origin`.
  4. Asserts the record's `Answered` entry: `by == Actor(PERSON_AT_THE_CLIENT, LOGIN)`, `APPROVE`,
     number 1, and its fingerprint equal to the one parsed from the page.
- **Rule 23** (`test_rule_23_no_page_or_log_holds_the_token_session_id_credential_or_reason`, four
  instance answers): the token, the session id, Change Manager's credential, and the posted reason
  reach no page, header, stdout, stderr, or `caplog` line at INFO.
  - The positive control is the caller's own `path=/answers` log line, which the test asserts was
    captured.
  - **I quieted only the `httpx` logger, to `WARNING`**, as #96 and #97 do: the test client's
    request line is the test's log, not the application's.
- **`make check` locally** on `3fdb369`, the last code commit, with `SDS_TEST_DATABASE` naming my
  own database `sds_test_hq_w_460`, ended with `all checks: passed`. Without the database, the
  record's tests error in setup. The commit that follows changes only this report.
- **`make check` in CI** on PR #98 (run `47631654898`, head `3fdb369`) ended with
  `all checks: passed`. These lines are from the job log:
  - `tests: passed (8101 tests collected, 8101 passed: ...)`
  - `recorded failures: 0 failed`
  - `areas: passed (588 files of code)`
  - `words: passed (596 files)`
  - `secrets: passed (708 files, and 1318 versions of files and 132 commits)`
  - lint, format, types, and secret files: passed.
- **`code-standards risk --repo . --base origin/main --json`** (`origin/main` is its default base):
  `{"high_risk": false, "matches": [], "governance_skipped": false, "empty": false}`. It isn't
  high-risk, so `vendor-review` wasn't needed and didn't run.
- **`/code-review`, first round** (medium) gave four findings. I'd given it `main...HEAD`, and my
  local `main` was stale; the findings were all on this piece's files.
  - **Fixed:** the charset finding. `is_a_form` had accepted any parameter; now only an absent
    charset or UTF-8's.
  - **Not real here:** an explicit `:443` or user in the address breaking the origin. The
    `change_manager_address` setting refuses a port or user at start; an origin test with a port
    failed on that refusal.
  - **Not real here:** a version's content lacking a part (a `KeyError`). `reading.py` builds every
    `Version` through `encoding_of`, which refuses content without exactly `PARTS`.
  - **Left as is (nit):** an `Origin`-refused page offers a sign-in link to a person who may still
    be signed in. The route reads nothing before that check, by design.
- **`/code-review`, second round** (medium, `origin/main...HEAD`, after every fix) gave three nits:
  - The address's port, again: not real, as in the first round.
  - A quoted `charset="utf-8"` is refused. Left as is: a browser's form sends no charset.
  - A work named like the answer path's own suffix. I added the test above: the greedy `{work:path}`
    gives the name whole, and the answer is sent under it.

## Files changed

- Source, `src/sds/change_manager/`: `__init__.py`, `application.py`, `sign_in_parts.py`,
  `sign_in_routes.py`, and the new `page_routes.py`, `pages.py`, `page_text.py`, and
  `answer_form.py`.
- Tests, `tests/change_manager/`: `conftest.py`, the new `test_pages.py` and
  `test_answer_route.py`, `test_rule_20.py`, `test_rule_23.py`, `test_sign_in_parts.py`,
  `test_sign_in_routes.py`, and `test_light_settings_and_application.py`.
- This report.

## Self-review

- The fingerprint the form posts is `FINGERPRINT_PREFIX + version.fingerprint.sha256`, computed from
  the content the caller checked. The route compares it with the re-read version's, and the caller
  sends that `Version` object, so the page and the instance can't disagree on what was approved.
- No route logs or catches anything. `posted_answer` turns `parse_qsl`'s `ValueError`, which
  includes `UnicodeDecodeError`, into a 400, with the repository's "Not swallowed" comment.
- `_refused` keeps one branch for a refused answer with no refusal, which `IntakeAnswer` doesn't
  allow; the type is `Refusal | None`. It gives the fallback text and isn't tested, because it
  can't be reached.

## Concerns

1. **Edits beyond the files and lines the handoff names.** Each one was needed for a named change.
   No existing assertion changed except in the two pre-authorized tests.
   - In `test_sign_in_routes.py`, `sent_with` now merges headers when it adds the cookie. Before,
     it replaced them, which would drop the `Origin` the two named sign-out tests now pass.
   - In `test_sign_in_routes.py`, `every_answer` (used by
     `test_every_sign_in_routes_answer_is_never_stored_or_referred`) posts sign-out with
     Change Manager's `Origin`. Without it, that POST is a 403, and the pinned status list
     `[303, 303, 303, 403, 503, 503]` would break. The assertion is unchanged.
   - I renamed `test_change_managers_own_paths_are_its_routes_and_home_isnt_mounted_yet` to
     `test_change_managers_own_paths_are_its_routes`. The old name would be false. It now checks
     `/` with the other paths, and adds that a route under `/works/` is mounted.
     `test_every_path_change_manager_mounts_but_the_callbacks_is_one_of_its_own` keeps its name
     and judges paths with `is_its_own`. HQ rechecks these names at merge.
   - In `sign_in_routes.py`, sign-out's body moved into a module-level `_signed_out` with the
     `Origin` check. Adding the check inside the closure pushed `sign_in_routes` over ruff's C901
     limit (11 > 10). Its behavior is otherwise unchanged.
   - `SignInParts` gained an `origin` field, computed in `sign_in_parts()`, so choice 8's origin
     has one home.
2. **`real_caller_checking_logins` repeats most of `real_caller`'s body.** The handoff keeps
   `real_caller` unchanged, so I couldn't factor out the shared part. A later piece can.
3. **`AnswersAfterReading`** is an addition to `conftest.py`: the made-up instance, giving one
   reply to an answer and another to a read. It changes no fixture.
4. **A work named `""`, `.`, or `..` can't be answered through Change Manager.** It's listed
   without a link. Intake can store a request under such a name, so HQ may want Intake to refuse
   it.
5. **A work name holding `/` or `%` depends on the proxy.** The link escapes them as `%2F` and
   `%25`, and the route gets them decoded. Whatever e4 puts in front of Change Manager must pass
   those escapes through unchanged. The test client can't show that.
6. **The `/tmp` paths.** My first check logs went to plain `/tmp/w460-check-*.log` files, not a new
   directory. Later ones went to new `mktemp` directories. All are my own throwaway files.
7. **No standard covers HTML output or cross-site requests.** HQ's standards section says so too.
   Choices 7 and 8 are HQ's, and I followed them as written.

## Rules followed

- **1. No change without a decision:** the answer route records only the person's explicit choice;
  nothing here approves on anyone's behalf.
- **2. SDS acts alone only where something covers the act:** Change Manager does nothing on its own;
  every answer is a person's POST.
- **5. The flow runs one way:** pages read the record and add an answer through Decide's door; nothing
  moves a work backward.
- **6. Every stage is accounted for:** the instance's Decide writes the line; the page only adds the
  person's answer.
- **7. Only the client approves the client's work:** the instance checks the token is the client's
  login. The "done when" test proves the entry names that person, and `LOGIN_REFUSED` ends the
  session.
- **8. House rules:** not touched; no house rule is read or changed here.
- **9. A change that breaks the app never rolled out:** doesn't apply; nothing here releases.
- **11. The record names who acted:** the answer is recorded with the actor the instance's checker
  names; the test asserts `by == Actor(PERSON_AT_THE_CLIENT, LOGIN)`.
- **12. An instance holds only its own client's secrets:** Change Manager holds only sessions; the
  credential stays in the caller.
- **14. Instances differ only in settings and secrets:** the origin comes from the existing
  `change_manager_address` setting; no instance-specific code.
- **15. One repeatable process:** doesn't apply; e4 builds the parts.
- **19. A member's app can't reach its instance:** doesn't apply; Change Manager reaches the instance
  only through its caller.
- **20. Settings checked at start, naming the setting:** a callback path at or under `/works` is
  refused at start naming `change_manager_address`, never its value (`test_rule_20.py`).
- **21. Work never waits silently:** doesn't apply to these pages; a page shows "Waiting for your
  answer" where the client may answer.
- **23. A secret goes from the store to the thing that uses it:** no page, header, or log line holds
  the token, the session id, the credential, or the posted reason (the new rule-23 test, with a
  positive control).
- **24. An exposed secret is dealt with at once:** an `A_SECRET` refusal says in fixed text that
  nothing was recorded, and never echoes the reason.
- **25. A module acts only on what its piece of work names:** the caller's permit is unchanged; the
  route sends only to the version the re-read names by work and number.
- **26. Only the access its job needs:** the pages use the caller's two allowed calls and nothing
  more.
- **28. SDS only adds to the record:** the answer is one added entry; nothing edits a row.
- **30. Everything from outside is checked before it's used:** the `Origin`, the session, the body's
  size, type, UTF-8, and fields, the path's number, and the work's name are each checked before
  use; the read's reply is checked by `reading.py`.
- **31. An approval is proven, tied to identity and fingerprint:** the form posts the fingerprint
  the read gave, the route sends only when it equals the re-read version's, the instance checks it
  again, and the "done when" test ties the entry to the person and the page's fingerprint.
- **32. A setting can only narrow:** `is_its_own` narrows which callback paths the setting may name.
- **33. Everything an instance runs is pinned:** no new dependency; `pyproject.toml` and `uv.lock`
  are unchanged.
- **35. The Warden's stop outranks everything:** not touched; the instance's own checks still apply
  to every answer.
- **36. A rolled-back change is held:** doesn't apply; nothing here rolls back.

## Build qualities

1. **One home for each fact:** the field names live in `answer_form.py`, the fixed text in
   `page_text.py`, the origin and its check in `sign_in_parts.py`, the own paths in `is_its_own`,
   cookie clearing in `clear_cookie`, and the headers in `PAGE_HEADERS`. The `CantAnswer` and
   `Unreadable` names are copied as strings for light import; tests pin them to their enums.
2. **"Couldn't check" isn't "fine":** a read that couldn't check is a 503 on both pages, never an
   empty list or a 404. An answer, or its re-read, that couldn't check is a 503 saying "Your answer
   wasn't recorded."
3. **One part, one job:** text, HTML, the form, and the routes are four small modules.
4. **Stated contracts, checked:** the page's form and the route share field names, and the "done
   when" test posts the fields parsed from the page through the real instance.
5. **Tests prove behavior, and they run:** 144 new tests, all collected and passing in
   `make check`, locally and in CI.
6. **Nothing dead stays:** the one unreachable branch is under Self-review.
7. **A document says what the code does:** the module docstrings and `__init__.py`'s "Takes in" and
   "Gives out" describe the routes, statuses, and headers as built.
8. **A standard that matters is checked by a machine:** the escaping, headers, `Origin` order, and
   secret absences are each pinned by tests that run in `make check`.

## Standards followed

- **Code Brain 5 (BLOCK, no secrets or full bodies in logs):** the routes log nothing. The rule-23
  test proves the token, session id, credential, and posted body reach no log line.
- **Code Brain 4 (BLOCK, no silent swallowing):** the routes catch nothing. The one `except` is
  `posted_answer`'s `ValueError`, which becomes a 400, and it carries a comment. What escapes goes
  to e2c0's `ServerErrorAnswer`.
- **Code Brain 3 (BLOCK, structured logs):** this piece adds no log line.
- **Code Brain 8 (WARN, generic text to the person):** every page shows fixed text, never a refusal
  name, a reason, or an exception. Tests assert that refusal names are absent.
- **Code Brain lesson 6:** no access log here; e4 carries it.
- **Road `modern-web-platform`:** native `<form method="post">`, a `<label>` for each radio button
  and for the reason, a `<fieldset>` with a `<legend>`, and a `<button>`. I didn't consult the
  modern-web-guidance skill.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** ruff lint and format and pyright
  pass through `make check`. The tests are behavioral, and the complexity limit holds without a
  suppression comment.
