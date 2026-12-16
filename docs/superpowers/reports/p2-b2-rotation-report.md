Outcome: done

# B2: rotation of Change Manager's credential (house rules 1 and 2, rule 16)

## Built
- **Intake:** two ways in, both starting one kind of change, `ROTATION`. The work's first entry is a `SecretToRotate`, which names the client and no member (HQ's answer).
  - `a_secret_to_rotate` takes an exposed secret (house rule 1).
  - `RotationLane` reports each secret past its rotation age (house rule 2). The age defaults to 90 days and the lane's interval to 1 hour; both are settings.
  - A secret's age is Bitwarden's date of last change (`BitwardenAges`).
- **Propose:** the reporting module writes the version (D-120). For an exposure, Propose's line tells the client (rule 24).
- **Decide:** house rules 1 and 2 cover the kind, so approval is recorded as a machine's (rule 31). No member's footprint is read.
- **Make:** the secret store module makes a temporary secret. Its ID lives only in the record.
- **Verify:** the module checks that both values are held and differ, that SDS can write the secret, and that the instance takes both values.
- **Release:** places the new value through the landlord, then checks at once (rule 16): Change Manager is healthy, the new value opens the paths, the old one is refused.
  - A failure puts the old value back and goes round again.
  - If the old value can't be put back, both stay listed and the work is stuck.
- **Watch and report:** confirms Change Manager's health after the set time, then deletes the temporary secret, which the call names first (rule 25).
- **Change Manager:** a work with no member is shown as "your instance of SDS".
- **The record:** `the_instances_own_works` gives out the instance's own works, and `read_the_record` leaves them out. No migration was needed: entry bodies are JSON.

## Checks
- **`make check` (local): lint, format, types, areas, words, secrets, pins and exception text pass. Tests do not:** 18434 collected, 17251 passed.
  - The rest are the database tests (`SDS_TEST_DATABASE` isn't set here; CI sets it).
  - Plus the recorded landlord rule 33 failure.
  - Plus `test_the_clean_tree_is_passed`, which runs `make check` on a copy and so also hits the database tests.
  - **The handoff's "`make check` green" rests on CI**, which runs the database tests.
- **Rotation tests:** 49 in `identity_and_secrets/rotation`, 58 in `secret_store`, 21 in `members_and_directives/rotation`, and 5 for the ages. All pass.
- **`/code-review` (high):**
  - Four important findings. I fixed two and changed the behaviour around a third (see below).
  - The fourth, Verify resetting the age, is under concerns.
- **`code-standards risk`:** high-risk (secrets), so I ran `vendor-review`. Results are below.

## Concerns
- **Verify resets the age the lane reads.** Verify writes the old value back into the secret, which moves Bitwarden's date of last change. A rotation that fails at Release then hides that secret from the lane for one full rotation age.
- **Concurrent reports (Codex, high).** Intake checks for an open rotation and then adds the work in two steps. Two reports in different threads could start two rotations of one secret. This needs a per-secret claim at the record level.
- **A past-age work that ended blocks its own fact.** The same fact gets the same work name, so every later lane run is refused until the Warden acts.
- **Edited rule tests:**
  - rule 11 (the entry-kind count);
  - rule 23 (the fixed enumerations);
  - propose rule 30 (`member` may now be None);
  - CM rule 30 (a None member name is now read).
- **Edited other tests:** kinds of change, item kinds, `WhyReleaseFailed`, the kind checks, and the credential's public names (it gains `relist`).
- **Changes outside the stage files:** conveyor, next_move, stage_contract, place, entries.
- **New item kind:** `ItemKind.SECRET`, "a secret SDS makes for itself", has no model word yet.
- **A failed Release goes round again** under the budget rather than being held.
- **Nothing is wired yet** (R6a hasn't merged, and I stayed out of `src/sds/instance/`). Wiring lines for W-600:
  - Build `Rotation(client, store, writer, temporaries=BitwardenTemporarySecrets, place=station.place_secret, container=<CM's container>, accepted=<the shared ChangeManagerCredential>, opens=<probe of the paths>, health=<CM health reader>)`, and pass it as `rotation=` to `SecretStoreStation`.
  - Run `RotationLane(client, works=record, ages=BitwardenAges(...), stop, by=<store module actor>, rotation_age=<setting>)` every `LANE_EVERY`.
  - At start, list the main secret's fingerprint, plus the temporary secret of any open rotation.
  - In `/record`, add `the_instances_own_works(record, client)` with `MEMBER: {CLIENT: work.client, NAME: None}`.

## Calls
- **The switch writes only the main secret,** so the temporary secret ends up holding the new value too, not the old one. The handoff's swap could switch back on a retry. The end state is the same (main holds the new value, temporary deleted), and the old value isn't kept anywhere.
- **Watch keeps the temporary secret** when the last switch didn't say whether the old value is back. Its line says so, and the work isn't marked stuck, because the stage contract only allows stuck on a reply in the same round.
- **An exposure that finds another open rotation of the secret is answered "couldn't check"** and is reported again once that work ends. The open work may already have switched to the exposed value. The same fact sent again finds its own work.
- **One kind of change for both rules,** and Decide's line names the rule. The lane's interval and the age are settings. CM's wording is "your instance of SDS".

## Rules followed
- **1, 2:** each has a named end-to-end test (`test_house_rule_1.py`, `test_house_rule_2.py`).
- **7, 8:** Decide approves by house rule. The work has no client's cancel.
- **31:** approval is recorded as `Approval.A_HOUSE_RULE`.
- **4, 5, 6:** a failed check puts the old value back and the work goes round again.
- **21:** each step is safe to ask again, and so is each door. Retries are named.
- **25:** the delete names the temporary secret as `may_delete` before it runs.
- **30:** asks and replies are read strictly, and the door checks the fact whole.
- **9, 10:** the version is the module's (D-120).
- **16:** the checks run at once after the switch. Couldn't check is never read as passed. A person's reply never counts.
- **27, 34, 36:** stages read only the record and approved versions.
- **11:** the record gains one kind (the count test was updated).
- **28:** the reads add nothing.
- **37, 12, 18:** the secret store module is the only actor on the store.
- **23:** no value appears in argv, a log or the record. The record holds fingerprints and IDs only.
- **24:** an exposure is told on Propose's line.
- **35:** stuck work comes to the Warden.
- **Build qualities 1–8:** three-answer checks; no silent swallowing; strict readers.

## Standards followed
- **Code Brain 3:** nothing new logs.
- **Code Brain 4:** every `except` says why it isn't swallowed.
- **Code Brain 5:** no secret in a log or message.
- **Infra Brain 2, 3, 9, 211:** no secrets or `.env` files committed; no new images or tags; branch is off `main`.
- **Infra Brain 591–593:** no BWS token in a file or in history. The secrets check passes.
