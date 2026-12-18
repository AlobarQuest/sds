"""Work at Release whose candidate's statement names settings, for a member's app that deploys: the
approved proposal version, the head read, each set, the head read again, and the deploy, each
replied to by hand on `Approved`, or by a station of its own on the conveyor (`Setting`).

The approved version holds a value for each of three settings, in another order than the statement
names two of them, so a test can show Release sets the statement's settings, in its order, with the
version's values, and nothing else. Each value holds `VALUE_MARK`, so a test can show a value never
reaches a line, an error, an account, or the wire. Each name is written out here, so a test doesn't
read a set's name, or the second head read's, from the code it checks.
"""

from dataclasses import dataclass

from sds.identity_and_secrets import set_call
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.landlord_set import SetAnswer, SetVariable
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Proposed
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import ProposalVersion
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.release.deploy import DEPLOY, HEAD
from tests.orchestrator.conftest import START
from tests.release.after_the_merge.deploys.conftest import (
    APP,
    Deploying,
    deploy_reply,
    head_reply,
)
from tests.release.conftest import (
    ANSWERS,
    MEMBER,
    MODULE_ACTOR,
    WORK,
    AtRelease,
    candidate,
    put_reply,
)

# Distinctive, so a test can show a value never reaches a line, an error, an account, or the wire.
VALUE_MARK = "zz-value-k3"
FIRST, SECOND, UNNAMED = "PAGE_SIZE", "THEME", "FONT"
VALUES = {
    FIRST: f"50-{VALUE_MARK}",
    SECOND: f"dark-{VALUE_MARK}",
    UNNAMED: f"serif-{VALUE_MARK}",
}
STATEMENT = ((ItemKind.SETTING, FIRST), (ItemKind.SETTING, SECOND))

MODEL = Actor(ActorKind.MODEL, "model-1")


def set_name(setting):
    return f"the set of {setting} on the member's app"


HEAD_AGAIN = f"{HEAD}, read again before the deploy"
SET_FIRST, SET_SECOND = set_name(FIRST), set_name(SECOND)


def approved_version(values=None):
    """The approved version: each of `values`' settings, or the three, on what it may touch, with
    its value, in the reverse of the statement's order."""
    values = VALUES if values is None else values
    names = list(reversed(values))
    return ProposalVersion(
        restatement="Show fifty prices a page, in the dark theme.",
        what_would_change="The menu page, and two settings.",
        may_touch=WhatItMayTouch(
            ((ItemKind.FILE_PATH, "app/menu.py"), *((ItemKind.SETTING, name) for name in names))
        ),
        client="client-1",
        member=MEMBER,
        what_the_client_sees="Fifty prices a page, dark.",
        settings=tuple(SettingValue(name=name, value=values[name]) for name in names),
    )


def proposed(version, work=WORK, at=START):
    return Proposed(
        work=work, stage=Stage.PROPOSE, round=1, by=MODEL, at=at, number=1, version=version
    )


@dataclass
class Approved(AtRelease):
    """`AtRelease`, with the approved version at Propose in round 1, or none for None."""

    version: ProposalVersion | None = None

    def entries(self):
        kept = list(super().entries())
        if self.version is not None:
            kept.insert(1, proposed(self.version))
        return tuple(kept)


def stating(statement=STATEMENT, version=None, **changed):
    """Work at Release whose candidate's statement is `statement`, with the approved version."""
    version = approved_version() if version is None else version
    return Approved(made=candidate(statement=statement), version=version, **changed)


def is_set(app=APP, setting=FIRST):
    return SetAnswer(SetVariable.SET, resource=app, name=setting)


REFUSED_SET = SetAnswer(SetVariable.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
COULDNT_SET = SetAnswer(SetVariable.COULDNT_CHECK, reason="made-up")


def set_reply(setting=FIRST, answer=None, app=APP, acted_on=None, by=MODULE_ACTOR):
    """The set's reply about `app` and `setting`, set unless `answer` says otherwise, which acted
    on the member for set unless `acted_on` says otherwise."""
    if answer is None:
        answer = is_set(app, setting)
    if acted_on is None:
        acted_on = (MEMBER,) if answer.answer is SetVariable.SET else ()
    return Reply(by=by, data=set_call.reply(app, setting, answer), acted_on=acted_on)


def merged(**changed):
    """Work at Release with settings, whose write's one try replied done."""
    return stating(**changed).reply(put_reply(ANSWERS["done"]))


def headed(**changed):
    """`merged`, with the head read replying the candidate's commit."""
    return merged(**changed).reply(head_reply(), name=HEAD)


def first_set(**changed):
    """`headed`, with the first setting set."""
    return headed(**changed).reply(set_reply(FIRST), name=SET_FIRST)


def both_set(**changed):
    """`first_set`, with the second setting set."""
    return first_set(**changed).reply(set_reply(SECOND), name=SET_SECOND)


def headed_again(**changed):
    """`both_set`, with the second head read replying the candidate's commit."""
    return both_set(**changed).reply(head_reply(), name=HEAD_AGAIN)


def deployed(**changed):
    """`headed_again`, with the deploy replying started."""
    return headed_again(**changed).reply(deploy_reply(), name=DEPLOY)


class Setting(Deploying):
    """`Deploying`, with the approved version at Propose and a candidate whose statement names
    settings. The secret store module's station answers each set set, unless `answers` holds
    another answer, or None, for its name, and each deploy as `Deploying` does."""

    def __init__(self, version=None):
        super().__init__()
        self.version = approved_version() if version is None else version
        self.landlord.answer = self.secret_store

    def secret_store(self, placed):
        name = placed.call.name
        if not name.startswith("the set of "):
            return self.deploy(placed)
        app, setting, _ = set_call.asked(placed.call.ask)
        answer = self.answers.get(name, is_set(app, setting))
        return None if answer is None else set_reply(setting, answer, app)

    def to_release(self, made=None):
        flow = self.flow
        flow.run_to(Stage.PROPOSE)
        flow.record.add(proposed(self.version, flow.work, flow.now))
        return super().to_release(made or candidate(statement=STATEMENT))

    def sets_placed(self):
        """Each set the secret store module was asked, as its app, setting, and value."""
        return [
            set_call.asked(placed.call.ask)
            for placed in self.landlord.placed
            if placed.call.name.startswith("the set of ")
        ]
