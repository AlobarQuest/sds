Outcome: done

# The Warden and the client can end or retry work that's stuck

## What was built

- **The Warden's close** takes unfinished work that's stopped or past its time limit, at every stage, and it ends.
  Work under way within its limit is refused.
- **The client's cancel:** `POST /cancels` on the instance, and a form on the work's page until its release starts.
- **The Warden's page of a work** has a form to close, retry, or lift, each only where the act has an effect. Work past
  its limit is listed as waiting for the Warden.
- **Each form has a box to confirm it,** which the server checks. Each read says what its reader may do (`may_do`).
- **A retry at Propose is read:** the draft gets its tries and its time limit again, and the tries' numbers go on.
  Nothing writes one.

## Checks

- `make check`: `all checks: passed`, with 24,436 tests passed and 0 failed.
- `/code-review`: four small findings, all handled. A review by Claude and Codex (a third seat is off by
  configuration): three findings, none reproduced as a test first. Two led to a check that an old form never acts on a
  record that has changed since; the third is the first concern below.

## Concerns

- **While only one image is new,** Change Manager's pages say the works couldn't be read (503), as in earlier releases.
- **After a step back to the last release,** work that was stopped and then closed before Make shows as stopped again.
  It starts nothing. `release-of-sds.md` says so.
- **At Intake, before its line says who asked,** a cancel is couldn't check, and the page shows no form (D-109).
- The handoff's standards covered the task, and no rule in it disagreed with `CLAUDE.md`.

## What the second PR must change, once a release that reads the retry is out

- `retrying.refusal_to_retry`: allow it at Propose for a request past its limit whose drafts used every try since the
  last retry, with no reply kept; remove `CantRetry.AT_PROPOSE`.
- `retry_the_work._Retry.made`: name the round's last `DraftTried` there.
- The docs of `entries.Retried`, `retrying.py`, and `wardens_paths.py`, and the tests that say it's refused
  (`tests/propose/retried/`, `tests/orchestrator/retry/`, `tests/change_manager/acts/`). The page then offers it.

## My calls

- `work_pages.py` and the calls around `_waits_for_the_warden` changed too: else late work isn't found on every page.
- Late work at Decide or Verify is the Warden's in their list, and still the client's in the client's.
- An answer to work closed at Decide is refused as finished, so no new refusal was needed.
- A retry at Propose names the last try by its number, so there's no new field.
- A Warden's form names how many entries the page showed; a cancel's doesn't, since work under way adds entries.
- The acts' text is in a file of its own, `act_text.py`.

## Rules followed

- **1, 2:** no act approves anything. **7:** the Warden's page has no form that answers, approves, or accepts.
- **8:** a house rule's work has no cancel form, and the instance refuses one. **31:** approvals are unchanged.
- **5, 6:** ended work goes on, never back, and each stage from Make on still gives its line.
- **21:** any late work can be ended, and an act sent twice adds one entry. **30:** each form and body is checked first.
- **9, 10, 16, 27, 34:** Verify, acceptance, and the candidate are unchanged. **36:** a hold ends only by a lift.
- **11:** each entry names the person the login check names. **28:** entries are only added.
- **37:** a retry gives the fixed number of tries again, and no more. **18, 19:** not touched.
- **23:** no token or credential is logged or shown. **24:** a stuck rotation can be retried or closed from the page.
- **26:** the client's login is refused on the Warden's acts, and the Warden's on the cancel.
- **14, 15, 33:** no setting, step, or dependency is new. **35:** the Warden's stop is unchanged.

## Standards followed

- **Code Brain 3:** the new paths log through the same JSON logger. **4:** no exception is swallowed.
- **Code Brain 5:** logs name the path and the answer, never a secret or a body.
- **Infra Brain 2:** no secret is committed; tests make theirs. **6:** there's no migration, and no image changed.

Outcome: done
