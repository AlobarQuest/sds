"""Make for a change on the conveyor, with a fake landlord, a fake GitHub module, and a scripted
model behind the real model loop. Nothing here reaches a network, Docker, or a model.

`Landlord` meets the secret store station's `LandlordAsks`: it starts launches named by their
number, closes and removes them, and keeps each write and run it's asked. `GitHub` answers the head
read with `HEAD`, and the round's write with `COMMIT` when the launch was written to, or nothing to
write. `Model` replies with its scripted texts in turn, each costing `cost`, and keeps every
conversation it's sent. `ChangeFlow` is the shared flow at Make with an approved change and
Propose's tasks for it, those stations joined, and the member's footprint picking npm's `test`
command.
"""

from dataclasses import replace
from datetime import timedelta
from typing import cast

from sds.identity_and_secrets.landlord_launch import Remove, RemoveAnswer, Start, StartAnswer
from sds.identity_and_secrets.landlord_launch_run import (
    Close,
    CloseAnswer,
    Network,
    Run,
    RunAnswer,
)
from sds.identity_and_secrets.landlord_launch_write import Write, WriteAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.attempt import MODULE as MODEL_LOOP
from sds.make.attempt_read import AttemptReadStation
from sds.make.model_loop import ModelLoop
from sds.make.stage import MakeStage
from sds.members_and_directives.footprint import MakePart
from sds.modules.github import head_call, round_write_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.round_write import RoundWrite, RoundWriteAnswer, WrittenBlob
from sds.modules.model_station.contract import ModelAnswer, Said
from sds.modules.secret_store.station import SecretStoreStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import BrokenDown, Proposed
from sds.orchestrator.stage_contract import StageContract
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from tests.orchestrator.make_part.conftest import (
    MARKED,
    THE_CLIENT,
    THE_MEMBER,
    MakingFlow,
    Reader,
    gives,
)

HEAD = "a" * 40
COMMIT = "e" * 40
PATH = "app/menu.py"
IMAGE = "registry.example/sds/launch@sha256:" + "0" * 64
LIMIT = 600
PART = MakePart(THE_MEMBER, MARKED, commands=("test",))
STAGE = MakeStage(
    image=IMAGE,
    cpu_millicores=1_000,
    memory_mib=2_048,
    launch_time_limit_s=1_800,
    install_time_limit_s=LIMIT,
    budget=Budget(attempts=3, cost=100),
)
A_CHANGE = ProposalVersion(
    restatement="Show prices on the menu.",
    what_would_change="The menu page.",
    may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, PATH),)),
    client=THE_CLIENT.name,
    member=THE_MEMBER.name,
    what_the_client_sees="Prices on the menu.",
)
WRITE = (
    f'{{"action": "write", "files": [{{"path": "{PATH}", "content": "prices", "mode": "100644"}}]}}'
)
TEST = '{"action": "run", "command": ["npm", "test"]}'
TASKS = ("Add a price column to the menu.", "Show it on the menu page.")
DONE = '{"action": "done"}'


def launch_of(number):
    return f"launch-{number}"


class Landlord:
    def __init__(self):
        self.started = []
        self.removed = []
        self.writes = []
        self.runs = []
        self.output = "1 test passed"

    def start_launch(self, *, number, time_limit_s, now, **named):
        self.started.append(number)
        launch = launch_of(number)
        return StartAnswer(
            Start.STARTED, launch=launch, expires_at=now + timedelta(seconds=time_limit_s)
        )

    def close_network(self, launch):
        return CloseAnswer(Close.CLOSED)

    def remove_launch(self, launch):
        self.removed.append(launch)
        return RemoveAnswer(Remove.REMOVED, launch=launch)

    def write_files(self, *, launch, step, files):
        self.writes.append((launch, step, tuple(change.path for change in files)))
        return WriteAnswer(Write.WRITTEN)

    def run_in_launch(self, *, launch, step, command, time_limit_s):
        self.runs.append((launch, step, command))
        return RunAnswer(
            Run.FINISHED,
            exit_code=0,
            timed_out=False,
            output=self.output,
            output_cut=False,
            network=Network.CLOSED,
        )

    def _not_at_make(self, *given, **named):
        raise AssertionError("Make for a change never asks this")

    deploy = set_variable = github_token = read_out = place_secret = _not_at_make


class GitHub:
    """The GitHub module's head read and round write, over the landlord's writes."""

    actor = Actor(ActorKind.MODULE, GITHUB)

    def __init__(self, landlord):
        self.landlord = landlord
        self.writes = []

    def call(self, asking):
        ask = asking.call.ask
        if ask == head_call.ask_no_commit():
            read = GitHubAnswer(head_call.ASKED, Read.THE_ANSWER, HEAD)
            return Reply(self.actor, head_call.reply_no_commit(read))
        asked = round_write_call.asked(ask)
        self.writes.append(asked)
        if not any(launch == asked.launch for launch, _, _ in self.landlord.writes):
            answer = RoundWriteAnswer(RoundWrite.NOTHING_TO_WRITE)
            return Reply(self.actor, round_write_call.reply(asked, answer))
        files = (WrittenBlob(PATH, "100644", "f" * 40),)
        branch = round_branch(asked.work, asked.round)
        answer = RoundWriteAnswer(RoundWrite.WRITTEN, commit=COMMIT, branch=branch, files=files)
        return Reply(
            self.actor, round_write_call.reply(asked, answer), acted_on=asking.call.may_act_on
        )


class Model:
    def __init__(self, *texts, cost=1):
        self.texts = list(texts)
        self.cost = cost
        self.sent = []
        self.most_costs = []

    def send(self, conversation, *, most_cost=None):
        self.sent.append(conversation)
        self.most_costs.append(most_cost)
        text = self.texts.pop(0) if self.texts else "no more replies"
        return ModelAnswer(Said.REPLIED, self.cost, text=text)


class ChangeFlow(MakingFlow):
    def __init__(self, model=None, part=PART):
        super().__init__(Reader(gives(THE_MEMBER, part)))
        self.landlord = Landlord()
        self.secret_store = SecretStoreStation(
            Actor(ActorKind.MODULE, SECRET_STORE), self.landlord, clock=lambda: self.now
        )
        self.github = GitHub(self.landlord)
        self.modules = {
            SECRET_STORE: self.secret_store,
            GITHUB: self.github,
            MODEL_LOOP: AttemptReadStation(Actor(ActorKind.MODULE, MODEL_LOOP)),
        }
        if model is not None:
            self.model = ModelLoop(
                self.model_actor,
                model,
                self.secret_store,
                self.record,
                stop=self.stop,
                clock=lambda: self.now,
                sleep=lambda s: None,
            )

    @property
    def orchestrator(self):
        # Make's stage holds the conveyor's budget. Pyright doesn't take a stage's class variable
        # `stage` as meeting the contract's, as in `sds.instance.wiring.stages`.
        self.joined[Stage.MAKE] = cast(StageContract, replace(STAGE, budget=self.budget))
        return super().orchestrator

    def run_at_make(self, steps=60, tasks=TASKS):
        """Step until the work leaves Make, or for `steps` steps, with Propose's tasks for the
        approved version, or none when `tasks` is empty. Gives back the flow."""
        self.run_to(Stage.MAKE)
        if tasks:
            self.record.add(
                BrokenDown(
                    work=self.work,
                    stage=Stage.PROPOSE,
                    round=1,
                    by=self.model_actor,
                    at=self.now,
                    number=1,
                    tasks=tasks,
                )
            )
        self.record.add(
            Proposed(
                work=self.work,
                stage=Stage.PROPOSE,
                round=1,
                by=self.model_actor,
                at=self.now,
                number=1,
                version=A_CHANGE,
            )
        )
        for _ in range(steps):
            self.step()
            if self.visits()[-1][0] is not Stage.MAKE:
                break
        return self
