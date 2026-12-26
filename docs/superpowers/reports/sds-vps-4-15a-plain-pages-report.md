Outcome: done

# Change Manager's pages read as written for a business owner

**To approve the wording:** [every sentence a client reads, by page](sds-vps-4-15a-plain-pages-sentences.md), new ones marked. To see the pages, run `SDS_PAGES_FOLDER=/var/tmp/client-pages uv run --frozen pytest tests/change_manager/made_up_pages`, then open `index.html` there (`docs/operations/client-pages.md`).

## What was built

1. One command writes every client page and state, over 100, through the real page code with made-up data. Sign-in's own pages aren't among them.
2. Each of the 34 kinds of entry is a sentence that says what happened and who did it (`entry_text.py`). A kind with no sentence fails a test; an unknown one gets a plain fallback.
3. Stage, round, finished, stopped, cancelled, and closed are sentences, with the latest news.
4. Ids, fingerprints, commits, JSON, and entries' rows are in a `<details>`, closed at first. Everything an answer covers stays in plain view, new setting values included.
5. Footprint, fingerprint, dependency, directive, and rotate are explained where they're used. Processor limits are decimals, such as 0.5.
6. What waits for the client is first on the home page. A work goes by what it does. The instance's reply has a new `title`; a pair of different releases says couldn't check.
7. An update or patch from below 1.0 says it may change how the app behaves, and so does the directive's page. The kind is unchanged.
8. Already held on `main`: the prompt offers no setting's value, and a draft with one is refused, each by a test (`tests/propose/station/test_rule_22.py`, `tests/propose/draft/test_rule_22.py`). Nothing changed.

The test of every page was written first, and seen to fail.

## Checks

- `make check`: `all checks: passed`, with `main` as it is now merged in: 26696 tests collected, 26696 passed. The run before it failed on one test, the check of a clean copy, which ran past its 600-second limit while the machine was busy; the code was the same.
- `/code-review` (medium): five findings, all fixed. The risk check: `normal`.
- Not run: a real server, instance, or browser.

## Concerns

- **Some reasons are only in the technical detail**, because the record holds them as a line of text and not as a typed fact: a house rule switched off for the member, and a release that put nothing live because Deploy is off. The page points there and doesn't say the change is live. A typed fact would let it say so. That's two releases' work (rule 29).
- A model's draft can name a setting it may touch with no value. The page says "this proposal gives it no new value".
- The words of a secret's rotation are stored with its proposal and declared outside this task's files, so they're still technical.
- Change Manager and its instance have to be released together: until both are, the pages say couldn't check.
- No standard given covers accessibility or wording. No rule disagrees with the repository's CLAUDE.md.

## Calls

- The title is worked out in `src/sds/record/work_title.py`, outside the listed files: the page of works is read there. It's never stored.
- `propose/proposal_texts.py` takes a second text with the test that chooses it, since one text can't fit both sides of 1.0.
- Work that recurs, such as a backup, has the day it began in its title, so two can be told apart.
- Times are in UTC, in words. The exact time is in the technical detail.
- An id the hosting gives is in plain view only where the app or database has no name to show.
- The Warden's pages have the same sentences, say "the client", and keep each work's name.
- The sentences are in a file of their own, to keep this report short.

## Rules followed

- 1, 2, 7, 8: nothing about what approves work changed; the page names what did: the client, a directive, or a house rule.
- 31: an answer still covers the stored content by its fingerprint, and all of it is in plain view (`tests/change_manager/test_rule_31.py`).
- 4, 5: no door or stage changed. 6: each stage's line is a sentence, "nothing was needed" included.
- 21: what waits is first, and stuck, stopped, and held work says it was raised to the Warden.
- 30: the reply's new key is checked like the rest; without it, the read couldn't check.
- 9, 36: a failed release, a rollback, and a hold are each said, and whether the app was put back.
- 11: each sentence names who acted. 28: words are chosen when shown; nothing stored changed.
- 13, 22: no model call changed. 19, 26: no access or address changed.
- 23: no page gained a value the instance didn't already give. 24: the client still sees each exposed credential and its form.
- 14, 15, 33: no setting, install step, or image changed. 35: no stop changed.
- Build qualities: words have one home per kind; couldn't check is never "done"; tests hold each name to the record's; the old display code is gone; docs match.

## Standards followed

- Code Brain 3 and 5: no log line was added or changed. 4: each caught error shows a fallback on the page, with the reason in a comment.
- Infra Brain 2, 591, 593: no secret, token, or `.env` file. 3: no image.
- STANDARDS.md and CLAUDE.md: followed, with no suppression comment.

Outcome: done
