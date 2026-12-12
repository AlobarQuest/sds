"""Which settings a closed work's record says Release set and didn't deploy (HQ decision D-160).

A setting is set at a round when a reply to one of Release's sets of it there, by the module
itself, answers set, and Release has no done line in that round. It's read from the record each
time, never stored: the sets' calls and replies already hold it (build quality 1). Release's sets
are its calls to the secret store module whose ask is a set's (`set_call.asked`); each names its
setting, and the names given are in the order the sets were first asked, never with a value.

None is couldn't check, never "not set" (build quality 2): a set of a setting with no reply, a reply
a person gave, the module's own couldn't check, and a reply that can't be read each leave it unknown
whether that setting was set, unless another reply in the round answers set. So does a round where
`merged_but_not_deployed_at` couldn't check whether the write merged. A round with no set asks
names none.
"""

from collections.abc import Sequence

from sds.identity_and_secrets import set_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_set import SetVariable
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Entry, Replied
from sds.orchestrator.place import Place
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import by_the_module
from sds.release.not_deployed import done_in_round, merged_but_not_deployed_at


def settings_set_but_not_deployed(place: Place, entries: Sequence[Entry]) -> tuple[str, ...] | None:
    """`entries` are the record of `place`'s work, closed at Release. None: couldn't check."""
    closed = place.closed
    if closed is None or closed.stage is not Stage.RELEASE:
        return ()
    return settings_set_but_not_deployed_at(place, entries, closed.round)


def settings_set_but_not_deployed_at(
    place: Place, entries: Sequence[Entry], round: int
) -> tuple[str, ...] | None:
    """The settings a set in `round` answered set, with no done line from Release in that round.
    The Warden's close reads it as its stage's account before the close is in the record
    (`sds.orchestrator.stage_account`). None: couldn't check."""
    here = [entry for entry in entries if (entry.stage, entry.round) == (Stage.RELEASE, round)]
    sets = {
        entry.call.name: asked
        for entry in here
        if isinstance(entry, Called) and (asked := _a_set(entry)) is not None
    }
    if not sets or done_in_round(entries, round):
        return ()
    if merged_but_not_deployed_at(place, entries, round) is None:
        return None
    replies = {entry.call_name: entry for entry in here if isinstance(entry, Replied)}
    found: dict[str, bool] = {}
    for call_name, (resource, name) in sets.items():
        answer = _answer(replies.get(call_name), resource, name)
        if answer is not SetVariable.REFUSED:
            found[name] = found.get(name, False) or answer is SetVariable.SET
    if not all(found.values()):
        return None
    return tuple(found)


def _a_set(called: Called) -> tuple[str, str] | None:
    """The app and setting a set's ask names, or None for a call that isn't a set."""
    call = called.call
    if not isinstance(call, ModuleCall) or call.module != SECRET_STORE:
        return None
    try:
        resource, name, _ = set_call.asked(call.ask)
    except ValueError:
        # Not swallowed: an ask that isn't a set's shape is another call to the module, a deploy.
        return None
    return resource, name


def _answer(replied: Replied | None, resource: str, name: str) -> SetVariable | None:
    """The set's answer, or None when there's no reply by the module itself."""
    if replied is None or not by_the_module(replied):
        return None
    return set_call.read_reply(replied.reply.data, resource, name).answer
