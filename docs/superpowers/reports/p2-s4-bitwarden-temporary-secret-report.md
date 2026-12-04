Outcome: done

# Report: a rotation's temporary secret in the secret store

Worker W-409. Branch `hq/p2-s4-bitwarden-temporary-secret`, PR AlobarQuest/sds#50 (open, not merged). The branch was built from `aed4698`, with
`origin/main` (`3e6a9b2`, #49) merged in before the final push; a fetch before that push found no newer commit. Head: `1b148b1`, plus
this report.

## What I built

- **The contract** (`identity_and_secrets/store.py`, vendor-free). It adds a `TemporarySecrets` protocol and four entry points:
  `create_temporary`, `read_temporary`, `write_temporary`, and `delete_temporary`.
  - Before the store is asked, each entry point checks its inputs. The work must be non-blank text, the main secret's name has
    `read`'s shape and client checks, the ID must be non-blank text, and any value must be a `SecretValue`. No refusal repeats the
    work or the ID.
  - Each checks the store's reply. A reply that raises, isn't the operation's answer, or answers for another name gives couldn't check.
    So does a create or write reply whose reason holds the value sent.
  - The answers are `CreateAnswer` (created with the ID, refused, or couldn't check), `TemporaryReadAnswer` (the value, refused, or
    couldn't check), `WriteAnswer` (reused as is), and `DeleteAnswer` (deleted, refused, not there, or couldn't check).
  - `read` and `write` now go through the same reply-check helper (`_answer_for`), so the reply checks have one home. Their behavior
    and reasons are unchanged.
- **The Bitwarden part** (`modules/bitwarden/temporary.py`, `BitwardenTemporarySecrets`). It's built from the writer's parts: SDS's own
  project for the client, the map of main secrets' names to IDs, and the writable set. Each operation refuses a main secret's name
  outside the writable set before Bitwarden is asked.
  - **Create (Make).** It lists the organization's secrets and keeps those with the temporary key whose `project_ids` is exactly
    SDS's own project.
    - None found: it creates the secret with that key, no note, and the value, in SDS's own project. It checks the reply's shape,
      organization, project, key, note, and value, and that the new ID isn't one of the map's IDs. Then it lists again. Unless the new
      ID is the only secret holding that key, the answer is couldn't check. A list that doesn't show the new secret gets its own reason,
      and a list that shows another one gets "more than one".
    - So a create that answers created names a secret with that key, in SDS's own project, that was the only one listed with that key
      when it answered. That doesn't rule out a create for the same work and name at the same time writing a different value into it,
      or making a second secret later. One create for each work and name at a time is the caller's to ensure: Make's piece must claim the step in the record first (see the concerns).
    - One found: it reads that secret by `get`, checks the key and project, and writes the value through the writer's write path.
    - More than one: couldn't check, and nothing is sent.
    - A list that fails or is malformed is couldn't check, never "none found".
  - **Read and write by ID (Release).** Before anything is sent, each refuses an ID that isn't a lowercase UUID or that is one of the
    map's IDs. It then reads the secret and refuses one outside SDS's own project (another project, no project, or another
    organization) or whose key isn't the temporary key for that work and name. An ID the token can't read is refused, as for a write
    by name. The write by ID uses the writer's `write_into`.
  - **Delete (Watch and report).** It applies the same guards and the same read, then sends `delete([id])`. Done means the reply shows
    exactly that ID with `error` None. An ID the token can't read answers `Delete.NOT_THERE`, which compares unequal to deleted, so a
    retry after a delete that landed does no harm. Any failure after the delete is sent is couldn't check.
- **Shared pieces.**
  - `sdk.py` adds `list_secrets`, `create`, and `delete` to the `Sdk` protocol and `RealSdk`. The SDK pin is unchanged.
  - `account.py` adds `identifiers()`, `create()`, and `delete()`. With `update`, they share one `_sent` helper: a 404 keeps the
    session, any other failure drops it, and a reason names only the error's type. `_is_an_id` became `is_an_id`.
  - `replies.py` adds `Elsewhere`, a subclass of `Unusable` raised for another organization, another project, or no project. Reads and
    writes by name still catch it as `Unusable` and answer couldn't check, unchanged; by-ID steps catch it and refuse. It also adds
    `identifiers_in`, `created_in`, and `check_deleted`.
  - `writer.py` adds `write_into`, the single update-and-check step that a write by name and a write by ID share. `checked_writable` is
    now public, so the temporary part reuses it.

### Choices the handoff left to me

- **Where reads by ID sit.** They sit on a third part, `BitwardenTemporarySecrets`, built on SDS's own project, not on the writer or a
  second reader. One part covers the temporary secret's whole life. The writer keeps its one job, so its docstring's "never makes or
  deletes" stays true. The by-name reader never gets it (rule 26).
- **Who reads the main secret by name for the swap.** A `BitwardenStore` built on SDS's own project, with the map of SDS's own
  secrets. That's the existing reader. `test_the_swap_reads_the_main_secret_by_name_and_the_temporary_secret_by_id` shows both reads in
  SDS's own project. It also shows that in the client's other project neither read gives a value: the by-name read answers couldn't
  check (its existing behavior) and the by-ID read answers refused.
- **What the key holds.** `sds-temporary-<main secret's name>-<SHA-256 of the work's name, hex>`. It holds no value and nothing secret.
  It doesn't hold the work's name itself, which can be text a client typed. It has no space around it, so the SDK's trim can't change
  it, and its length is fixed for a given name. No new glossary word was needed. "Temporary secret" and "SDS's own project" are the
  model's words; "temporary key" appears only in code and docstrings as a description.
- **Four answers for a delete.** The handoff's item 4 says three answers, and item 3 asks for an answer for an unreadable ID that can't
  be mistaken for deleted. I added `Delete.NOT_THERE`, the word `Read` already uses, as a value a caller compares with `is`. Read and
  write by ID answer an unreadable ID with refused, as the write by name does.
- **The vendor review's directory.** The handoff asked for it under the worktree. `review-prepare` refuses any directory inside the
  repository ("--out must be outside the repository"). I used sibling directories that aren't in `/tmp`:
  `/Users/devon/Projects/sds/.worktrees/hq-W-409-vendor-review` and `…-vendor-review-2`.

## Tests and checks

- **`make check` on `1b148b1`** with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_409`: `all checks: passed`. Lint, format,
  types, tests, areas, words, secrets, and secret files all passed. `tests: passed (4786 tests collected, 4785 passed)`, and the one
  failure is rule 2's listed recorded failure.
- **CI on PR #50:** see "CI on the final head" at the end.
- **Collected tests:** 4,585 at `aed4698`, 4,786 at head. This change adds 188: `test_store_temporary.py` 86, `test_temporary.py` 101,
  and `test_sdk.py` 1. The other 13 came with the merge of `origin/main`.
- **SDK stop point cleared:** `test_the_real_sdk_sends_a_create_in_one_project_a_list_and_a_delete_of_one_id` asserts that
  `bitwarden-sdk` 2.1.0 sends a create naming one project, a list naming the organization, and a delete of exactly one ID. The
  `SecretIdentifierResponse` and `SecretDeleteResponse` shapes come from `schemas.py`.

### Mutations

The following table lists each mutation, applied alone to the code and run against `tests/modules/bitwarden` and
`tests/identity_and_secrets`. Each was then restored from the commit.

| Mutation | Result |
|---|---|
| The create skips the list (`found = []`) | 20 failed, including `test_a_create_repeated_after_its_reply_was_lost_makes_no_second_secret` |
| The create names another project (`[UUID(organization_id)]`) | 3 failed, including `test_a_create_lists_then_makes_the_temporary_secret_in_sdss_own_project` |
| A by-ID step uses a secret in another project (the `Elsewhere` refusal removed) | 11 failed, including the read, write, and delete cases of `test_by_id_a_secret_outside_sdss_own_project_is_refused_after_the_read_only` |
| A main secret's ID is sent (the map-ID guard removed) | 6 failed: `test_by_id_a_main_secrets_id_is_refused_and_bitwarden_isnt_asked`, two main secrets times read, write, and delete |
| A by-ID step uses a secret whose key isn't the temporary key (the key check removed) | 13 failed, including `test_by_id_a_secret_whose_key_isnt_the_temporary_key_is_refused_after_the_read_only` |
| An unreadable ID on delete answers deleted | 2 failed: `test_a_delete_of_an_id_the_token_cant_read_is_not_there_never_deleted`, `test_a_delete_repeated_after_it_landed_does_no_harm` |
| A delete reply with an `error` gives deleted (`error=None` changed to `error=_`) | 1 failed: `test_a_delete_that_fails_once_sent_couldnt_check[with an error-…]` |
| A failure after the create is sent gives refused | 27 failed |
| A failure after a write is sent gives refused (in `write_into`) | 18 failed, including `test_a_write_by_id_that_fails_once_sent_couldnt_check_and_is_never_refused` |
| A failure after the delete is sent gives refused | 9 failed |
| The contract lets a reason hold the value | 4 failed: `test_a_reason_that_holds_the_value_sent_couldnt_check[create…]` and `[write…]`, among others |
| The adapter's reason holds the error's text | 6 failed, including `test_a_reason_never_holds_the_value_or_the_token` |
| The list after a create is removed | 3 failed, including `test_a_create_whose_list_after_shows_a_second_secret_couldnt_check` (named `test_two_creates_at_once_never_both_answer_created` when the mutation ran) |

The first 12 rows ran on `6c639d8`. Removing the "didn't show the new secret" check on `1b148b1` makes
`test_a_create_the_list_after_doesnt_show_couldnt_check` fail, since that create then gets the "more than one" reason. The last row and a rerun of the first row (20 failed) ran on `b9bceb0`, after the list after a
create was added.

### Reviews

- **`code-standards risk`:** `high-risk`. It matched the secrets rules for `identity_and_secrets/__init__.py`, `store.py`, and
  `test_store_temporary.py`, so I ran both `/code-review` and `vendor-review`.
- **`/code-review` (high):** one important finding and four nits; I changed no code for them. The important finding was the
  overlapping creates, which I took up after the vendor review (see the next item). The nits:
  - A create whose reply shows another project leaves a secret a retry can't find. The handoff says to keep only matches in exactly
    SDS's own project.
  - A 404 on the delete after the read gives couldn't check. The handoff says any failure after the delete is sent is couldn't check.
  - A one-character value inside an ordinary reason is reported as "held the value". `write` already behaves this way.
  - The adapter doesn't check the work itself. The contract functions are the only way in, as for names.
- **`vendor-review`, first run** (on `90f292a`): Claude and Codex both ran; agy was off by configuration. Both seats raised one finding
  and nothing was dropped: two creates at once for one work and name can each list none and each create. I reproduced it with a test
  in the review directory's `repro/`, run inside the repo's test tree and removed after: two secrets were held, and both answered
  created. The fix is `b9bceb0`. A create now lists again after creating and answers couldn't check unless its new ID is the only one
  with the key. That catches the case where both creates make a secret, but it doesn't stop two creates from both answering created:
  a second create that runs between the first's create and its list after finds the first's secret and writes its own value into it,
  and both answer created with one ID (HQ's review, fix round 1; see concern 1).
- **`vendor-review`, second run** (on `99da4ac`, new directory; `1b148b1` came after it and changes only a reason, a test, and
  the area statement): Claude and Codex both ran; agy was off by configuration. Both raised
  the same issue, now at the list after the create: duplicates are caught but not prevented. Codex rated it high and recommended
  durable serialization for each work and name. Its `report.md` gives the verdicts: claude approve, codex needs-attention, so the
  vendor review didn't approve. I labeled the finding `cited`, not `reproduced`: I wrote no failing repro for that run, and
  `test_a_create_whose_list_after_shows_a_second_secret_couldnt_check` (named `test_two_creates_at_once_never_both_answer_created`
  until fix round 1) shows the case where a second secret lands with a passing test. I'm reporting it as a concern rather than blocking,
  because the remedy is in the caller's piece, which the handoff leaves out.

## Files changed

The following files are changed in `src/sds/`:

- `identity_and_secrets/store.py`
- `identity_and_secrets/__init__.py`
- `modules/__init__.py` (the Bitwarden lines only)
- `modules/bitwarden/__init__.py`
- `modules/bitwarden/account.py`
- `modules/bitwarden/replies.py`
- `modules/bitwarden/sdk.py`
- `modules/bitwarden/store.py` (docstring only)
- `modules/bitwarden/writer.py`
- `modules/bitwarden/temporary.py` (new)

The following files are changed in `tests/`:

- `identity_and_secrets/test_store_temporary.py` (new)
- `modules/bitwarden/test_temporary.py` (new)
- `modules/bitwarden/conftest.py`: the fake SDK gains a list, a create, a delete, and a second project.
- `modules/bitwarden/test_sdk.py`

Nothing of W-408's is touched, nor any file on the handoff's do-not-touch list.

## Self-review

- No suppression comments. An early draft of a test had a `# type: ignore`, which I removed before the first commit.
- No logging. No reason holds a value, a token, an SDK error's text, the work's name, or the ID.
- Each deliberate catch carries a "Not swallowed" comment that says why.
- `Elsewhere` changes no by-name behavior: the existing tests pass unchanged.
- Prose: the "Gives out" text for the temporary secrets' part in `modules/__init__.py` didn't land at first, because my scripted
  replacement didn't match and failed silently. I found the gap and added the text in `1b148b1`.
- Prose: both area statements, the Bitwarden module's docstring, and the docstrings of `sdk.py`, `account.py`, `replies.py`, `store.py`,
  `writer.py`, and `temporary.py` say what's created, read, written, and deleted, and in which project. `temporary.py`'s docstring
  says the caller writes the delete's record entry first (rule 25), and keeps the ID in the record, never in settings.
- A slip I made and fixed: during the mutation check, I ran `git checkout -- temporary.py` once before committing `b9bceb0`'s edit,
  which dropped that uncommitted edit. I reapplied it from the same script, and the tests and both mutations confirmed it.
- I created `sds_test_hq_w_409` on the local PostgreSQL and left it in place. Drop it with `dropdb sds_test_hq_w_409`. The two
  vendor-review directories are beside the worktree, as listed under "Choices the handoff left to me".

## Concerns

1. **Overlapping creates aren't prevented, and not every outcome is caught.** Both review seats raised this; Codex rated it high, and
   HQ's review of `b64c544` found the case the first wording missed. Bitwarden's create has no condition. A create that answers
   created names a secret with the temporary key, in SDS's own project, that was the only one listed with that key when it answered.
   Two creates for the same work and name at the same time can still go any of the following ways:
   - **Both answer created, with one ID.** One create lists none and makes its secret; the other lists, finds that secret, and writes
     its own value into it; the first's list after shows only its secret. The secret holds whichever value was written last, not
     necessarily the value the first create sent, and nothing answers couldn't check.
     `test_a_create_inside_anothers_create_writes_into_its_secret_and_both_answer_created` shows it.
   - **Both answer couldn't check, and two secrets exist.** Each lists none and each creates; each list after shows two.
   - **One answers created, and the other later makes a second secret and answers couldn't check.**

   After either of the last two, every later create answers couldn't check ("more than one") until a person removes one, and one of
   them has no ID in the record. Prevention needs one create for each work and name at a time, across processes, and that's the
   caller's to ensure. It belongs to the record entry that creates the temporary secret, or to Make's step, which this handoff leaves
   out. I recommend Make's piece claim the step in the record before calling `create_temporary`, and raise an alert on its couldn't
   check.
2. **A by-name read in the other project answers couldn't check, not refused.** The handoff asked for a test that "refuses both in
   the client's other project". The by-ID read refuses. The existing by-name read answers couldn't check, and I left that alone
   because changing it would change the reader's contract. Neither gives a value.
3. **Four answers for a delete,** against item 4's "three values". See the choices.
4. **The vendor-review directory sits outside the worktree,** because the tool refuses one inside the repository. See the choices.
5. **No standard covers serializing calls to a vendor with no conditional create.** That's the gap behind concern 1.

## Rules followed

- **5 (the flow runs one way):** Doesn't apply. Nothing here moves work between stages.
- **6 (every stage is accounted for):** Doesn't apply. The stages' record entries are the callers' pieces.
- **21 (a retry is always safe):**
  - A create looks for the temporary key first and writes into the one it finds, so a retry after a lost reply makes no second
    secret (`test_a_create_repeated_after_its_reply_was_lost_makes_no_second_secret`).
  - A delete repeated after it landed answers not there (`test_a_delete_repeated_after_it_landed_does_no_harm`).
  - Writes are safe to repeat, as before.
  - Overlapping creates are concern 1.
- **25 (a module acts only on what its work names):**
  - Each step names the work and the main secret's name, which must be in the writable set.
  - A by-ID step acts only on a secret whose key is that pair's temporary key, in SDS's own project, and never on a main secret's ID.
  - A delete sends exactly one ID.
  - The record entry that says what will be deleted is the caller's, and `temporary.py`'s docstring says so.
- **26 (each part has only the access its job needs):** The by-name reader still only reads, and the writer still never makes or
  deletes. The temporary part is separate, and creates, writes, and deletes only in SDS's own project for the client.
  `test_the_temporary_secrets_part_never_reads_by_name_or_writes_by_name` checks each part's operations.
- **30 (everything from outside is checked before use):**
  - Every list identifier is checked by type and organization.
  - Every get, create, update, and delete reply is checked: its shape, ID, organization, project, key, note, value, and for a delete,
    the per-ID `error`.
  - At the contract level, every adapter reply is checked.
- **23 (a secret goes from the store to what uses it):**
  - A value leaves `SecretValue` only in the SDK call.
  - Reasons name only an error's type, with the token scrubbed.
  - The contract turns a reason holding the value sent into couldn't check.
  - The key holds the work's fingerprint, not a value.
- **12 (an instance holds only its own client's secrets):** The project check keeps each step inside the client's own project. I
  tested it with ordinary tests and wrote no rule test, as the handoff says (step 6).
- **11, 28 (the record names who acted, and only adds):** Don't apply. This code writes nothing to the record.
- **9, 10, 16, 18, 19, 27, 34, 35, 36, 37:** Don't apply. Rule 16's check of the new and old values is Release's piece.
- **14, 15 (instances differ only in settings):** Nothing here is client-specific. **33 (everything is pinned):** The SDK pin is
  unchanged, and no dependency was added.
- **Build quality 1 (one home):**
  - The reply checks share `_answer_for`, the update-and-check step is `write_into`, and the vendor send step is `Account._sent`.
  - The UUID check is `is_an_id`, the writable-set check is `checked_writable`, and the key is `temporary_key`.
- **Build quality 2 (couldn't check is never fine):**
  - Couldn't check is its own answer everywhere, and every failure after a send is couldn't check.
  - A failed list is never "none".
  - Not there is never deleted.
- **Build quality 3 (one part, one job):** Each step has its own part, and `temporary.py` is about 250 lines.
- **Build quality 4 (a stated contract that something checks):** The `TemporarySecrets` protocol and the four contract functions
  check every reply.
- **Build quality 5 (tests prove behavior, and they run):** 188 new tests, and the mutation table.
- **Build quality 6 (nothing dead stays):** No dead code was left.
- **Build quality 7 (a document says what the code does):** See the self-review.
- **Build quality 8 (a standard that matters is checked by a machine):** No new standard was introduced.

## Standards followed

- **Code Brain 4 (never swallow an exception silently):** Each catch that turns an SDK error into couldn't check or refused carries an
  inline "Not swallowed" reason, as `writer.py` does.
- **Code Brain 5 (never log secrets):** Nothing logs. No reason holds a value, a token, or an SDK error's text.
- **Code Brain 3 (structured JSON logs):** No logging was added.
- **Infra Brain 591, 592, 593 (no Bitwarden token in a tracked file, in history, or inline):** Test tokens, IDs, and values are made at
  run time. The `secrets` check passed over 656 versions of files and 53 commits.
- **Infra Brain 595 (reference secrets by stable ID):** Every Bitwarden call reaches a secret by its ID. The list is used only to find
  an ID by key, and is then confirmed by `get`.
- **Infra Brain 3035 (a secret holds only its value):** The temporary secret holds only the new value, with an empty note. Its key holds
  the main secret's name and a fingerprint.
- **Infra Brain 598 (least privilege):** Creates, writes, and deletes happen only in SDS's own project for the client, and the update
  and create always send that project.
- **Security standards:** No secret is printed, logged, committed, or put on a command line.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** `make check` passes locally and in CI, with tests in the area's
  test directories and no skips.

## CI on the final head

The `make check` job on PR #50 for `1b148b1` (run 47248757539) succeeded. Its log shows `tests: passed (4786 tests collected,
4785 passed` and `all checks: passed`. Earlier runs passed on `99da4ac` (run 47244863575) and on `844b313` (run 47247216189).
