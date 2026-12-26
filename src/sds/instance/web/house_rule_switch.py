"""The Warden's switch of house rule 4 or 5 for one member, off or on again, with a reason (rules 7,
8, 11, 21, 28, and 30). It arrives on `POST /switches` (`sds.instance.web.wardens_paths`), and this
is the one path that adds a `HouseRuleSwitched`, and the one thing it adds: no approval, no answer,
and no directive.

A switch arrives with the member's name, the house rule's number, whether it's on, the reason, how
many switches of that rule the page showed for the member, the Warden's signed login token, and when
it arrived. The token is checked first, then the switch's fields: only a house rule that can be
turned off is taken (`CAN_BE_TURNED_OFF`), and the reason is held to `MOST_REASON_BYTES` and to the
record's screen for secrets. Then `sds.instance.web.numbered_change` numbers and adds it. A switch
to the state the record already has the rule in is refused, so each one held is a real change; a
rule never switched is on.

A setting of the instance can keep the rule off too. This changes no setting, and doesn't read it
(rule 32). No answer repeats the token, the reason, or what arrived (rule 23).
"""

from dataclasses import dataclass, field
from datetime import datetime

from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.numbered_change import add_a_change, is_a_count
from sds.instance.web.wire import MOST_REASON_BYTES
from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    ChecksALogin,
    a_character_it_cant_keep,
    has_a_zone,
    holds_the_token,
    is_text,
    over_a_cap,
    who_asked,
    wrong_or_blank,
)
from sds.members_and_directives.house_rules import CAN_BE_TURNED_OFF
from sds.orchestrator.actors import ActorKind
from sds.record.changes_in_force import Standing, house_rule_standings
from sds.record.member_entries import MemberName
from sds.record.member_parts import HouseRuleSwitched
from sds.record.onboardings import Onboardings


@dataclass(frozen=True, kw_only=True)
class SwitchArrival:
    """A switch as it arrives. Nothing here is checked until the path checks it."""

    member: str
    house_rule: int
    on: bool
    reason: str = field(repr=False)
    changes: int
    token: SecretValue = field(repr=False)
    at: datetime


def switch_a_house_rule(
    onboardings: Onboardings, checker: ChecksALogin, arrived: SwitchArrival
) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored adds
    an entry."""
    who = who_asked(checker, arrived.token, expects=ActorKind.WARDEN)
    if isinstance(who, IntakeAnswer):
        return who
    refusal = _refusal_of_its_fields(arrived)
    if refusal is not None:
        return refusal
    switch = HouseRuleSwitched(
        member=MemberName(client=onboardings.client, name=arrived.member),
        by=who,
        at=arrived.at,
        number=arrived.changes + 1,
        rule=arrived.house_rule,
        on=arrived.on,
        reason=arrived.reason,
    )

    def refusal_where(standing: Standing[HouseRuleSwitched] | None) -> Refusal | None:
        is_on = standing is None or standing.in_force
        return Refusal.ALREADY_SWITCHED if is_on is switch.on else None

    return add_a_change(
        onboardings,
        switch,
        lambda entries: house_rule_standings(entries).get(switch.rule),
        refusal_where,
    )


def _refusal_of_its_fields(arrived: SwitchArrival) -> IntakeAnswer | None:
    """The first field that's wrong, by its name and never its value; None when none is."""
    over = over_a_cap(
        ("member", arrived.member, KEY_TEXT_BYTES),
        ("reason", arrived.reason, MOST_REASON_BYTES),
    )
    if over is not None:
        return over
    rule = arrived.house_rule
    wrong = wrong_or_blank(
        ("its member", is_text(arrived.member)),
        ("its house rule", type(rule) is int and rule in CAN_BE_TURNED_OFF),
        ("whether it's on", type(arrived.on) is bool),
        ("its reason", is_text(arrived.reason)),
        ("its count", is_a_count(arrived.changes)),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )
    if wrong:
        return refused(Refusal.NOT_AN_ANSWER, wrong)
    kept = a_character_it_cant_keep(("member", arrived.member), ("reason", arrived.reason))
    if kept is not None:
        return kept
    if holds_the_token(arrived.token, arrived.member, arrived.reason):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    return None
