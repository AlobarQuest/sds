# Question: p2-s4-make-update-after-install (W-568)

## The question

Item 1 says: "For the remove, which deletes a launch: name the launch in `may_delete` if
`ModuleCall` and the contract accept it there without a change outside this handoff's files;
otherwise stop and ask." The contract doesn't accept it, so I'm asking.

**Which of these should the remove's call use?**

- **A. `may_delete=()`, `may_act_on=(member,)`.** The remove's ask names the launch it removes
  before it's sent (`launch_call.remove_ask`: "which names it before it's sent"), and that ask is
  kept in the record as the `Called` entry. Under this option the ask meets rule 25's "says what it
  will delete before it does". This needs no change outside the handoff's files. The call's own
  `may_delete` would name nothing. The secret store module's station sets no `Reply.deleted` today,
  so `calls.reply_problem` would still accept its reply. A later station that reports
  `deleted=(launch,)` would have its reply refused.
- **B. `may_delete=(launch,)`, `may_act_on=(member, launch)`.** This needs `Given.named()`
  (`orchestrator/stage_contract.py:118`) to name, at Make, the launches this round's start replies
  give, as it names the round branches at Watch and report (D-148). That's a change to
  `orchestrator/stage_contract.py`, which is outside this handoff's files, plus its tests.
- **C. Something else HQ prefers.**

My recommendation is **A** for this piece, because it's within the handoff's files and the ask
already names the launch in the record. B, if wanted, can be its own piece. I'll follow whichever
HQ picks.

## Why the contract refuses B as things stand

`stage_contract._kind_of_call_problems` (:455-471) refuses a `ModuleCall` whose
`may_act_on ⊄ given.named()`, and whose `may_delete ⊄ may_act_on`. `Given.named()` (:118-140)
is the member that the work's first entry names, plus the names on Intake's and Propose's lines,
plus the round branches at Watch and report. A launch's name (the landlord's, from the start's
reply) is none of these. So `may_delete=(launch,)` must also be in `may_act_on`, and that fails
the `named()` check: the conveyor refuses the step.

## Where the work stands (branch `hq/p2-s4-make-update-after-install`, not pushed)

Everything else in the handoff is built, tests first, in separate commits (`f40487c`, `c649337`
tests; `c82d445` code):
- The close (secret store), then the round's write (GitHub, at the head read, with the fixed
  message `SDS's update for <work>, round <round>`). The stage then gives back `MADE` with
  `Making(reply=<write's reply name>, candidate=Candidate(commit, base=head))` on `WRITTEN` or
  `ALREADY_THERE`.
- On the next run, with the round's candidate in the record, the remove runs, then done:
  `Make made the candidate <commit>, on the base <head>, and the launch was removed` (or
  `was already gone`), as `Outcome.DONE`.
- Stuck on close `GONE`/`REFUSED` and on write `GONE`/`REFUSED`/`UNWRITABLE`, in fixed lines.
  Couldn't check is asked again to `TRIES`, then `CouldntCheckError`. The write's `RUNNING` is asked
  again under a counting name and doesn't use a try. Retries restart from the start with a new
  launch number.
- `NothingChangedNotBuiltError` and `LaunchLeftNotBuiltError`. `RestNotBuiltError` is removed.
- The stage account at Make for stuck work, and the docstrings in items 6 and 7.

The remove's call currently has `may_delete=()` and `may_act_on=(member,)` (option A), and its
test asserts only its name, module, ask, and `may_act_on`. If HQ picks A, I add the assertion
`may_delete == ()` and finish the report and PR. If HQ picks B, I'll need the extra file.

## One small choice I made, for HQ to see now

The handoff's item 5 says the close account at Make reads what the stuck line said. If the record's
stuck call can't be placed or read again, my code doesn't raise. The account then says
`SDS couldn't read again why the work is stuck at Make` (build quality 2: it says it couldn't, not a
guess). That way the Warden's close of stuck work is never refused for it. Existing tests in
`tests/orchestrator/stuck_at_make/` close work stuck on a made-up call. Raising there would have
broken them, and they aren't on the pre-authorized list.
