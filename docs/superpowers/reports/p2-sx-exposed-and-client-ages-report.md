Outcome: done

## What I built
- **Exposure notices.** An exposed secret of the client's own (`CLIENTS_SECRETS`, today the model key) enters Intake through its own door, `sds.intake.exposure.an_exposure`. The door checks the fact whole, checks that a module reported it, and checks its client and member against the client's portfolio. It then starts one notice (`sds.orchestrator.exposures`: `Exposed`, `ToldOfExposure`, `MarkedRotated`). A notice is kept in the record of work, outside the flow; the runner never steps one. The same fact sent again, or a new fact about the same secret and member while a notice is open, finds that open notice.
- **Raising.** `ExposureLane` adds a telling at once and then once per interval until the client marks the notice rotated. When the Warden is told, the alert (`EXPOSED_CREDENTIAL`, one key per notice) is sent first, and the telling is kept only after the send succeeds. A failed send keeps nothing, and the next run raises it again. There are four settings: `exposure_raised_again_every` (default 86400, from 3600 to 86400), `exposure_raised_again_every_for` (per member, new `NumbersByName` kind), `exposure_tells_the_warden` (default true), and `exposure_warden_not_told_for`. A bad value refuses start and names the setting.
- **Marking rotated.** On the existing `POST /answers`, `{exposure, answer: "rotated"}` with the signed login token adds `MarkedRotated` by the person at the client. Change Manager's home lists the open notices with a "Mark rotated" form (`/exposures/rotated`).
- **Client ages.** `ClientAgesLane` reads when each `CLIENTS_SECRETS` secret last changed, from the client's own Bitwarden project. A secret at `rotation_age` or older raises `CLIENTS_SECRET_PAST_ITS_AGE`. A failed or missing read gives couldn't check, which is also an alert.

## Checks
- Touched-area tests (intake, instance, change_manager, record, orchestrator, identity_and_secrets, members_and_directives, modules/bitwarden, end_to_end, make, release), after merging main: 13,886 passed. Earlier, the remaining areas: 6,764 passed. CI runs the full suite.
- Non-test checks after the merge: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text and secret names all passed.
- `code-standards risk`: high-risk (secrets files). `/code-review` gave 4 nits: 2 fixed, 2 listed below.
- Vendor review: claude and codex ran; agy was off by configuration. Two high findings came from my change and are fixed, with new tests: a failed alert was kept as told, and the door didn't check the member against the portfolio. Both are labelled cited, not reproduced, because the fixes changed the code's shape and the old code can't run the new tests. The other two are concerns below.

## Concerns
- **Duplicate notices.** Two reports of the same secret arriving at the same moment can each start a notice, because the check for an open notice and the add aren't atomic. Then the client sees two notices and marks each. A new fact after the mark starts a new notice by design.
- **No exposure source yet.** No module reports exposures yet, and the handoff keeps the source as today. Exposed App Wardens' secrets, the landlord credential and the record password still have no path; the door refuses them as before.
- **The mark path's client check.** The mark path checks the notice's name and kind but not its client. Its read does: the read is unread if it holds any other client's notice.
- **Double walk.** `the_exposures` and `read_the_record` each walk the record, so one read walks it twice.
- **Docstring not updated.** `src/sds/record/__init__.py` (on the don't-touch list) doesn't mention exposure notices.
- **Defaults in docstrings.** The meanings of the settings say "default", consistent with `rotation_settings`.

## My calls
- **Its own door.** Exposures have their own door, which takes the portfolio, so the rotation door and its lane are unchanged from main. A rotated secret is refused here, and a client's secret is refused at the rotation door.
- **Notices only for the client's own secrets.** A notice is only for `CLIENTS_SECRETS`, the one kind the model says SDS can't rotate.
- **Kept in the record of work.** A notice is work-record entries outside the flow (rule 28, add-only), not a new table, so it needs no migration.
- **Marking on the existing path.** The mark uses the existing answers path as a new answer kind, not a new path.
- **A new setting kind.** `NumbersByName` is the shape for the per-member interval override.
- **Reused rotation settings.** The client-ages lane reuses `rotation_age` and `rotation_lane_every`.
- **One alert key.** Every telling uses the same alert key, so alert-hub counts each one after the first as a repeat.

## Rules followed
- 1, 2, 7: SDS only tells. It changes nothing, so no decision is needed, and only the client marks a notice rotated.
- 8: a notice is always raised to the client; settings narrow only how often it's raised and whether the Warden is told.
- 31: the mark is tied to the signed login token and recorded as the person's.
- 4: exposures enter at Intake's exposure door.
- 5, 6: a notice never enters the flow, and no stage is skipped for any work.
- 21: no telling is kept without its alert, a retry finds its notice, and a telling's name is its number.
- 25: no module acts on a notice.
- 30: the fact's fields, client and member are checked at the door, and the mark's fields at its path.
- 9, 36: no rollout is involved.
- 11: every entry names its actor: a module, the instance, or a person at the client.
- 28: only entries are added. The mark is a new entry.
- 12: the client's ages are read from that client's own project.
- 23: secrets are named by the store's name, and a fact holding a secret's shape is refused.
- 24: a secret SDS can't rotate is raised to the client and the Warden at once and at the interval until it's marked rotated.
- 26: Change Manager posts the mark only through the token-bearing path.
- 19: no member's app reaches the instance.
- 14: per-client behaviour comes only from settings.
- 15: the settings are in the dev example and the ops doc.
- 20, 32: bad settings refuse start with their names, and each range narrows.
- 33: no new dependency.
- 35: the lanes run only on a pass the stop allows, and they act on nothing.

## Standards followed
- Code Brain 3: logs are structlog to stdout.
- Code Brain 4: each caught error becomes couldn't check, named by its type, with a comment.
- Code Brain 5: no secret value, fact text or body is logged; only the store's names and the types of errors.
- Infra Brain 2 and 591–593, and the BWS standards: no secret or token was added. Ages are read by secret ID. The secrets scan passed.
- Memory: I ran the touched areas locally and leave the full suite to CI.
