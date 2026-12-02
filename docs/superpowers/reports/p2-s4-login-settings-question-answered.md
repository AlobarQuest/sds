# Question: can a `BoundedName` keep `kinds.py`'s promise that no kind holds a secret's value?

Worker W-390, handoff `p2-s4-login-settings`. Branch `hq/p2-s4-login-settings`, PR
[AlobarQuest/sds#34](https://github.com/AlobarQuest/sds/pull/34) (open, not merged), at `148b39d`.
`make check` passes; CI passed on `ffbe550`. Everything else in the handoff is built. A draft report
is in the branch history at `5a4efa1`; I took it off the branch until you answer.

## What the handoff asks

Item 1: keep `kinds.py`'s promise ("no kind holds a secret's value") and have its docstring say why
neither new kind can hold a secret. The stop condition covers "a kind you need would hold free
text".

## What I found

A check on a value's form can't tell an identifier from a secret of the same characters:

- Authentik's audience is the client ID: by default 40 random `[A-Za-z0-9]`, in a field of up to
  255 characters. Its client secret is the same alphabet, 128 long (`generate_id(128)`).
- The `login` (subject) defaults to a 64-character hex SHA-256.
- `vendor-review` reproduced it: a 128-character random letters-and-digits value passes
  `BoundedName(longest=255).allows`.

Setting values reach the record (`compare_settings` reads them back), so rule 23 depends on the
answer.

## What I built

- `BoundedName`: ASCII letters, digits, and `. _ - @ +`, up to a declared `longest` of at most 255.
- Both kinds refuse every shape in `sds.checks.secret_shapes`, and no refusal or `WrongTypeError`
  repeats a value. Tested under rules 23 and 32.
- The `kinds.py` docstring says what the code does: the kinds are declared for hosts, paths, and
  identifiers, which the model calls settings; they refuse every listed secret shape; and a secret
  with no listed shape can't be told from a name, and fits a `BoundedName`.

## The options I see

1. **Accept the reworded promise.** No kind is a secret's home, every known secret shape is
   refused, and no value is repeated, but an unprefixed random secret can't be refused by form. I
   finish the report as built.
2. **Shorten `longest` for each setting** so a secret is less likely to fit: for example 64 for
   `login` (the hashed id, a UUID, a number) and 40 for `change_manager` (the default client ID).
   This narrows, but doesn't close, the gap: a 40-character token still fits. It also refuses a
   longer admin-typed client ID, an email, or a username sub.
3. **A different design** that you choose, for example a setting that holds a fingerprint of the
   value rather than the value. That would need a change to `login_tokens.py`, which is out of
   scope.

Which one? If it's option 2, give the caps you want for `login` and `change_manager`.
