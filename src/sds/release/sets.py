"""Release's sets, after the merge and the head read: each setting the candidate's statement names,
set on the member's app to the approved proposal version's value (D-160).

Each set is one call to the secret store module, whose landlord caller makes it (rule 18), in the
statement's order, and each is asked until its reply is in this round. The ask names the
footprint's app, the setting, and its value, and nothing else (rule 25); the value is no secret,
and the record's secret screen refuses an ask that holds a secret's shape (rule 23). Set goes on to
the next setting. Refused gives the work out as stuck, naming the set's reply, which holds the
landlord's refusal, and asks nothing after it; the settings set before it stay set (D-143's path).

Each reply is read only when the module itself gave it (rule 16), and strictly: one about another
app or setting is couldn't check, raised by name (rule 30). Set acted on the work's member alone;
the other answers acted on nothing. The module's own couldn't check, which the call module gives
with `set_call.COULDNT_SET`, is asked again with the same ask, up to `this_round.TRIES` tries (rule
21): the same name and value answers set again. After the last try, it raises `CouldntCheckError`.
Each call's name names its setting, never its value, and takes the Warden's retries' suffix, so a
retry sets each again. Nothing given back holds a value outside the set's own ask, or the landlord's
words.
"""

from collections.abc import Sequence
from typing import Final

from sds.identity_and_secrets import set_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_set import SetVariable
from sds.members_and_directives.footprint import Deploys
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES, after_retries
from sds.propose.setting_value import SettingValue
from sds.release.asking import Ask, ReadReply, asked
from sds.release.calls import CouldntCheckError

SET_WHAT: Final = "the set"
SET_REFUSED_LINE: Final = (
    "the landlord refused a set, so the work is stuck at Release and no deploy was asked"
)
SET_TRIES_USED: Final = (
    f"the secret store module couldn't check the set in any of its {TRIES} tries"
)


def set_name(setting: str) -> str:
    """The name of the call that sets `setting`: what it asks."""
    return f"the set of {setting} on the member's app"


def the_sets(
    given: Given, part: Deploys, member: str, settings: Sequence[SettingValue]
) -> Returned | None:
    """The call or stuck outcome to give back, or None once every setting is set."""
    for setting in settings:
        done = asked(
            given,
            _set(given, part, member, setting),
            lambda reply, name=setting.name: _read_set(given, reply, part, member, name),
        )
        if isinstance(done, Returned):
            return done
        replied, answer = done
        if answer is SetVariable.REFUSED:
            return Returned(Outcome.STUCK, SET_REFUSED_LINE, stuck_on=replied.call_name)
    return None


def _set(given: Given, part: Deploys, member: str, setting: SettingValue) -> Ask:
    return Ask(
        name=after_retries(given, set_name(setting.name)),
        what=SET_WHAT,
        module=SECRET_STORE,
        ask=set_call.ask(part.app, setting.name, setting.value),
        may_act_on=(member,),
        line=f"the secret store module is asked to set {setting.name} on the member's app",
        tries_used=SET_TRIES_USED,
    )


def _read_set(
    given: Given, data: object, part: Deploys, member: str, name: str
) -> ReadReply[SetVariable]:
    answer = set_call.read_reply(data, part.app, name)
    couldnt_check = answer.answer is SetVariable.COULDNT_CHECK
    if couldnt_check and answer.reason != set_call.COULDNT_SET:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=SET_WHAT)
    is_set = answer.answer is SetVariable.SET
    return ReadReply(answer.answer, couldnt_check, (member,) if is_set else ())
