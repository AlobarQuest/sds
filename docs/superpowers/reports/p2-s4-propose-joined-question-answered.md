# Question: p2-s4-propose-joined (W-410)

## The stop point

Item 3 asks for the size limit as a new constructor value on `Orchestrator`, "checked like its other
values". Every other value is required, and `src/sds/propose/size_limit.py` says the setting has no
default (rule 20).

A required value breaks two `Orchestrator(...)` calls outside the files I own:

- `tests/record/test_the_conveyor_on_the_record.py:70` (the `orchestrator` helper).
- `tests/instance/conftest.py:153` (the `orchestrator` fixture).

Neither is in W-409's areas. The handoff names "a file outside the ones listed here is needed" as a
stop point, so I'm asking before I build.

## Options

- **(a), which I recommend:** permission to add one argument, `size_limit=<a value the setting
  allows>`, at each of the two sites. Nothing else in those files changes. The value stays required,
  like the orchestrator's other values, and is checked against `SIZE_LIMIT` when the orchestrator is
  built.
- **(b):** an optional value (`size_limit: int | None = None`). The draft step stops the work by name
  when it's absent. No outside file changes, but the orchestrator then has a value that isn't checked
  like the others, and a missing setting is found only when work reaches Propose.

## Already settled by reading, so not asked

- A person can't stand in for a `ModelCall` (`Stations.stands_in_for` covers only a `ModuleCall`, and
  `who_may_reply` allows only a model), so the draft's `Replied` is always by a model.
- No `StepKind` member is needed: after the draft step adds its entry it answers `RAN`, or
  `CAME_TO_THE_WARDEN` for a flag or the size check. `src/sds/instance/alarm.py` maps only the alert
  kinds, so it's unaffected either way.
- Work with no `Requested`: Propose's stage raises a named error, `OtherWorkNotSettledError`
  ("what Propose takes in for other work isn't settled"). The conveyor reports it as
  `StageRaisedError`, with the named error as its cause. A `Returned` the contract refuses can't carry
  the name, because `contract_problems` gives only its own fixed words.
- Collected tests at `3e6a9b2`: 4,598.
