Outcome: done

## What I built
- **Bitwarden.** The SDK's native part runs in a child process (`stoppable.py`, `sdk_child.py`), one for each logged-in session. A call past its limit is couldn't check and the process is killed; the next call logs in again. The token and values go over a pipe, and the child's output goes nowhere.
- **HTTPS.** One limit covers a whole request: name lookup, connection, headers, and body (`time_limit.py`). Past it the connection is shut and nothing more is sent. The redirect reader uses the same limit.
- **Body cap.** `Outbound.send` takes `largest_body`; 0 reads none of the body. The health read uses 0, so only the status counts.
- **Database.** Connecting has a limit, and so does each statement, kept by the server. If the server goes silent, the client gives up 5 seconds after the statement limit and connects again next time.
- **Settings.** `bitwarden_time_limit` (30, from 1 to 120), `record_connect_time_limit` (10, from 2 to 60), and `record_statement_time_limit` (30, from 1 to 300). HTTPS keeps `read_timeout`, which now covers the whole request.

## Each fault, confirmed on main first
- Bitwarden: against a silent server the whole process, a second thread included, stayed frozen for over 100 seconds, when I stopped it.
- HTTPS and the redirect reader: with a 1-second limit, slow headers and a slow body were still being read at 10 seconds or more.
- Database: `statement_timeout` was 0, and connecting to a silent server was still waiting at 15 seconds.

## Checks
- `make check`: `all checks: passed`, 20,640 of 20,640 tests. Earlier tries on this shared machine gave no answer: one was ended from outside, and others ran out of time in the types check while other workers were running theirs.
- New tests use a server that never answers and one that sends a byte at a time, each with a second thread that has to keep running: for HTTPS, the redirect reader, and Bitwarden. The database's use a silent server and one that goes silent midway.
- `code-standards risk`: high-risk (secrets files). `/code-review`: 4 findings; 2 fixed, 2 under concerns.
- Vendor review: claude and codex ran; agy was off by configuration. Three findings, none dropped. High, reproduced: a stuck name lookup leaves its thread until the lookup ends. High, reproduced: a settings file without the new lines refuses to start. Low, cited: queued logins. I fixed none; all three are concerns below.

## Concerns
- **Settings files need three new lines before this is deployed.** Like every setting, the three are required, so an instance without them refuses to start and names them. The dev example and the runbook's table have them.
- **Memory.** Each logged-in session keeps one child process, about 13 MB of its own memory (28 MB resident). An instance has up to seven.
- **Queued logins.** While Bitwarden is stalled, callers sharing one account log in one after another, so the last of several waits several limits. Each still ends as couldn't check.
- **A child that can't start** is reported as `SdkEnded`, with no more detail, because its error output is discarded.
- **Stuck name lookups.** Nothing can stop a lookup from outside, so its thread stays until the lookup ends. The caller still goes on at the limit. I left the number of such threads without a cap, since the system's resolver gives up by itself.
- **Tries.** The outbound guard still tries a GET up to three times, so a stalled app takes up to three limits and two pauses.
- **Other workers' areas.** The sender's new optional argument needed a one-line change in the test fakes, including those under `tests/landlord/` and `tests/change_manager/`. Neither source folder changed.

## My calls
- "Settings with defaults" follows the repository's convention: the default is a named constant, and the settings file gives the value (rule 20).
- A call that waits its turn waits at most one limit, then has a whole limit of its own, so a write is never cut short by the call before it. The two together can take twice the setting.
- The commands that apply or check migrations have a fixed 30-minute statement limit, since a migration can rewrite a table.
- The connect limit is for each address the host has, which is how the driver applies it.
- I also changed `src/sds/modules/https_redirect/` and the settings' wiring in `src/sds/instance/`, which the work needed but the handoff's file list doesn't name.

## Rules followed
- 21: every Bitwarden, HTTPS, and database wait has a limit, and a stalled one freezes nothing else.
- 23: the token and values reach the child over a pipe, never an argument, the environment, or a log; a test checks each.
- 30: replies go through the same checks as before, and a body can be capped.
- 25: no call reaches anything new. 26: the child gets only the commands its account sends.
- 12: each child serves one client's account.
- 14, 15: the limits are settings, the same in every instance, and are in the dev example and runbook.
- 33: no new dependency; the child runs the same pinned code.
- 9, 36: a health read that gets no status is still couldn't check, never passed.
- 5, 6, 11, 28, 19, 35: don't apply; no stage, record entry, path into the instance, or stop changed.

## Standards followed
- Code Brain 3: no new log lines; the existing JSON logging is unchanged.
- Code Brain 4: each caught error is raised, answered as couldn't check, or has a comment saying why nothing is left to do.
- Code Brain 5: no token, value, header, or body is logged; reasons name an error's type alone.
- Infra Brain 591-593 and the BWS standards: no token in a file or in history; the secrets check passed.
- `STANDARDS.md`: no new suppression comments.
