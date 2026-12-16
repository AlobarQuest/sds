Outcome: done

# B2: rotation of Change Manager's credential (house rules 1 and 2, rule 16)

## Built
- **Intake:** an exposed-secret door (house rule 1) and `RotationLane`, which reports each secret past its rotation age (house rule 2). Both start one kind, `ROTATION`. The work's first entry is a `SecretToRotate`, which names the client and no member (HQ's answer). No migration was needed. The age (90 days), the lane's interval (1 hour), and Bitwarden's date of last change (`BitwardenAges`) are settings or reads, not constants in the flow.
- **Propose:** the module's version (D-120). An exposure tells the client on Propose's line (rule 24). **Decide:** house rules 1 and 2 cover the kind, so the approval is a machine's (rule 31). No footprint is read.
- **Make:** makes a temporary secret; its ID is in the record only. **Verify:** checks that both values are held and differ, that SDS can write the secret, and that the instance takes both.
- **Release:** places the new value, then checks at once (rule 16): healthy, the new value opens, the old is refused. A failure puts the old value back and goes round again. If it can't be put back, both stay listed and the work is stuck.
- **Watch and report:** confirms health after the set time, then deletes the temporary, named first (rule 25).
- **Change Manager:** a work with no member is shown as "your instance of SDS". `the_instances_own_works(record, client)` gives out such works; `read_the_record` leaves them out.

## Checks
- **`make check` (local): every check passes except tests, which are not green here.** 18434 collected, 17251 passed. The rest:
  - the database tests (`SDS_TEST_DATABASE` isn't set here; CI sets it);
  - the recorded landlord rule 33 failure;
  - `test_the_clean_tree_is_passed`, which runs `make check` on a copy and hits the same database tests.
  - **The handoff's "`make check` green" rests on CI.**
- **Rotation tests:** 50 in `identity_and_secrets/rotation`, 58 in `secret_store`, 23 in `members_and_directives/rotation`, 5 for the ages. All pass.
- **`/code-review` (high):**
  - Fixed: a retried switch could switch back; a delete after an unsure switch could lock Change Manager out.
  - Changed: an exposure during a rotation for its age (see calls).
  - Left: the age reset, under concerns.
- **`code-standards risk`: high-risk (secrets), so I ran `vendor-review`** (Claude and Codex; agy off by configuration). Both seats finished: 5 kept, 0 dropped.
  - Three reproduced; I fixed each and added a test: a refused place after an unwritten switch; a second exposure; another client's instance work.
  - Two are concerns below.

## Concerns
- **Verify resets the age the lane reads (both seats, high).** Its write-back moves Bitwarden's date of last change. A rotation that then fails at Release hides the secret from the lane for one rotation age. HQ should pick how a rotation is dated.
- **Concurrent reports (Codex, high).** Intake's open-rotation check and its add are two steps. Two threads reporting at once could start two rotations of one secret. This needs a per-secret claim in the record.
- **A past-age work that ended blocks its own fact.** Same fact, same work name, so the lane is refused until the Warden acts.
- **Edited rule tests:** rule 11 (the count), rule 23 (the fixed enumerations), propose rule 30 and CM rule 30 (`member` or its name may be None). Other edited tests: kinds of change, item kinds, `WhyReleaseFailed`, the kind checks, the credential's names (`relist`).
- **Edits outside stage files:** conveyor, next_move, stage_contract, place, entries. `ItemKind.SECRET` has no model word yet. A failed Release goes round again rather than being held.
- **Nothing is wired yet** (R6a hasn't merged; I stayed out of `src/sds/instance/`). For W-600:
  - Build `Rotation(client, store, writer, temporaries, place=<landlord place>, container=<CM's>, accepted=<the shared ChangeManagerCredential>, opens=<path probe>, health=<CM health>)` and pass it as `rotation=` to `SecretStoreStation`.
  - Run `RotationLane(client, works, ages=BitwardenAges(...), stop, by, rotation_age)` every `LANE_EVERY`.
  - At start, list the main secret's fingerprint plus any open rotation's temporary.
  - Serve `the_instances_own_works` on `/record` with `NAME: None`.

## Calls
- **The switch writes only the main secret,** so the temporary also holds the new value, not the old. The handoff's swap could switch back on a retry. The end state is the same, and the old value is kept nowhere.
- **Watch keeps the temporary** when the last switch didn't say whether the old value is back. Its line says so. The work isn't marked stuck, because the contract allows stuck only on a reply in the same round.
- **An exposure that finds another open rotation of the secret is couldn't check,** to be reported again: the open work may already hold the exposed value.
- **One kind for both rules,** and Decide's line names the rule.

## Rules followed
- **1, 2:** named end-to-end tests. **7, 8, 31:** a house rule approves, recorded as a machine; no client's cancel.
- **4, 5, 6:** a failed check puts the old value back and goes round again. **21:** steps and doors can be asked again; retries are named.
- **25:** the delete names the temporary first. **30:** strict readers, and the fact is checked whole. **9, 10:** the version is the module's.
- **16:** checks run at once after the switch. Couldn't check is never passed, and a person's reply never counts.
- **27, 34, 36:** read only the record and approved versions. **11:** one new entry kind. **28:** reads add nothing.
- **37, 12, 18:** only the secret store module acts on the store.
- **23:** no value in argv, a log, or the record (IDs only). **24:** an exposure is told on Propose's line. **35:** stuck work goes to the Warden.
- **Build qualities 1–8:** three-answer checks, no silent swallowing, strict readers.

## Standards followed
- **Code Brain 3:** nothing new logs. **4:** each `except` says why it isn't swallowed. **5:** no secret in a log or message.
- **Infra Brain 2, 3, 9, 211:** no secrets or `.env` files committed; no images or tags changed; based on `main`. **591–593:** no BWS token in a file or in history; the secrets check passes.
