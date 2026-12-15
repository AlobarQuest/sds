# Question: p2-s4-placed-token-and-cm-credential

Worker W-580. Nothing has been changed or committed yet; the branch is still at `8202bc9`.

## The stop point

Items 3 and 4 have the Bitwarden `Account` (with the store, writer, and temporary part) and Change
Manager's `Caller` take a `PlacedCredential`. Annotating those parameters makes
`src/sds/modules/bitwarden/{account,store,writer,temporary}.py` and `src/sds/change_manager/caller.py`
name `PlacedCredential`.

The existing test
`tests/identity_and_secrets/landlord/test_rule_26.py::test_rule_26_no_part_outside_identity_and_secrets_names_the_placed_credential`
scans every file under `src/sds` with `ast`. It fails if any file outside `identity_and_secrets/`
imports `PlacedCredential`, names it, or reaches it through a module (`SOURCE_NAME = "PlacedCredential"`).
Its assertion is `all(name.startswith("identity_and_secrets/") ...)`. Once items 3 and 4 are built,
that assertion fails. The handoff says to stop if an existing assertion must change.

There's no honest way around it. Reaching the name through a module alias is caught on purpose by
`ast.Attribute`, and declaring a second Protocol in `modules/bitwarden/` or `change_manager/` would
copy the contract, which breaks build quality 1. Annotating with `object`, or with nothing, would
drop the stated contract, which breaks build quality 4.

The test's purpose is rule 26: only the secret store module holds the *landlord* credential. Item 1
makes `PlacedCredential` the contract for *any* placed value, so naming the type no longer gives
anyone the landlord credential. What gives it is a `PlacedFile` built with the landlord credential's
path, and that wiring isn't in this piece.

## Options

- **A (recommended).** Change that one assertion so the allowed homes are `identity_and_secrets/`
  (the landlord caller), `modules/bitwarden/` (the secret store module's Bitwarden side, the
  Bitwarden token), and `change_manager/` (Change Manager's own credential). The test's name and
  docstring would change to say that only those parts name a placed source, and why. The
  scan-mechanics test and the other two tests in the file stay unchanged.
- **B.** Keep the assertion. Narrow the scan to what actually reaches the landlord credential
  (`read_credential` and building a `LandlordCaller`). This changes the test's subject, not only its
  allowed homes, and the `names_the_source` helper's test would change with it.
- **C.** Something else HQ prefers, such as leaving this rule-26 guard to the wiring piece that
  fixes the paths.

## Checked so far (no stop)

- The area check only places files; it has no import allowlist, so `change_manager` may import
  `identity_and_secrets.placed_file`. `placed_file` imports only `store` and `values` from
  `identity_and_secrets`, so `tests/change_manager/test_light_import.py` (no web framework, record,
  Decide, or orchestrator) should stay green once `CredentialAnswer` moves into it.
- Every other import of `CredentialAnswer` and `PlacedCredential` goes through
  `sds.identity_and_secrets.landlord`'s re-export, or through `landlord_replies`. I would keep the
  re-export in `landlord.py`, now coming from `placed_file`. Imports in `tests/` would change only
  where they name `landlord_replies` directly.

Which option should I take?
