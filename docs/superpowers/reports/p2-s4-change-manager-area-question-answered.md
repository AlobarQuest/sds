# Question: p2-s4-change-manager-area

I hit the stop point "`words` fails on a phrase the model itself uses".

- **What failed:** the words check failed on `carry` at `src/sds/change_manager/__init__.py:4`. The
  word list marks `carry` as one not to use (use: Intake). The statement's `Takes in:` paragraph had
  "a client's answer, which carries the client's signed login token". The model's "Change Manager"
  section says "Each answer carries the client's signed login token", and the handoff's item 2 says
  "carrying their signed login token".
- **What's on the branch:** I reworded before asking, to "a client's answer, with the client's signed
  login token". With that wording, `make check` passed every check on `dd103be` (2027 tests collected,
  2027 passed). PR #11 is open against `main` and not merged.

**Question:** Does the reword stand? Or do you want the model's wording kept, with the model or the
word list fixed first?

If the reword stands, I'll change the report's first line to `Outcome: done` and change nothing else.
