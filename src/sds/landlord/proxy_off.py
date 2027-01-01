"""Keeps the shared proxy off each client's landlord network, which is for the landlord and that
client's instance alone (rules 19 and 26).

Coolify puts it there: each time it starts the proxy, it joins it to every network that a container
it manages is on, and it manages the landlord and the instance. So `take_off`, on the landlord's
schedule, looks at every listed client's landlord network and takes the proxy off.

A network is a client's landlord network when its two labels both say so (`network_labels`), the
client is on the list in use, no other network says the same, and the list gives it for nothing
else. Any other is left alone, and a client without exactly one such network is couldn't check. So
is the proxy on the landlord network of a client that isn't listed.

`look` gives what the last pass found, for the health answer and the heartbeat alone
(`readiness.health_of`): it refuses no ask.
"""

import time
from collections.abc import Callable
from typing import Final

from sds.checks.result import Answer, Result
from sds.landlord.client_list import ClientList, Clients
from sds.landlord.logs import log
from sds.landlord.network_labels import CLIENT_LABEL, LANDLORDS, PURPOSE_LABEL
from sds.landlord.schedule import why
from sds.landlord.vendors import Container, Docker, VendorFailed

PROXY_OFF: Final = "proxy_off"
CHECK: Final = "the proxy off the landlord networks"
STALE_AFTER_S: Final = 300.0


class ProxyOff:
    def __init__(
        self,
        docker: Docker,
        proxy: str,
        clients: ClientList,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._docker = docker
        self._proxy = proxy
        self._clients = clients
        self._now = now
        self._begun = now()
        self._last: tuple[Result, float] | None = None

    def take_off(self) -> None:
        """One pass over every listed client's landlord network."""
        try:
            found = self._pass()
        except Exception as error:
            # Not swallowed: couldn't check, logged below, and the next pass tries again.
            found = _result(Answer.COULDNT_CHECK, "; ".join(why(error).values()))
        if found.answer is not Answer.PASSED:
            log(CHECK, answer=found.answer.value, reason=found.reason)
        self._last = found, self._now()

    def look(self) -> Result:
        """What the last pass found. This asks nothing."""
        since = self._begun if self._last is None else self._last[1]
        if self._now() - since > STALE_AFTER_S:
            reason = f"no pass has finished in the last {STALE_AFTER_S:.0f} seconds"
            return _result(Answer.FAILED, reason)
        if self._last is None:
            return _result(Answer.COULDNT_CHECK, "it hasn't run yet")
        return self._last[0]

    def _pass(self) -> Result:
        clients = self._clients.read()
        labelled = self._docker.networks(PURPOSE_LABEL)
        landlords = [each for each in labelled if each.labels.get(PURPOSE_LABEL) == LANDLORDS]
        ours, doubts = _by_client(clients, landlords)
        on = self._proxys_networks()
        unsure = on & {each.name for each in landlords} - set(ours)
        doubts += [f"the proxy is left on {each}, not surely a client's" for each in sorted(unsure)]
        there = [each for each in ours if each in on]
        for network in there:
            self._disconnect(network)
        # Read again: Docker's answer to a disconnect doesn't say that the proxy is off.
        now_on = self._proxys_networks() if there else on
        still = [each for each in there if each in now_on]
        reason = "; ".join([*(f"the proxy is still on {each}" for each in still), *doubts])
        if still:
            return _result(Answer.FAILED, reason)
        return _result(Answer.COULDNT_CHECK, reason) if doubts else Result(CHECK, Answer.PASSED)

    def _proxys_networks(self) -> frozenset[str]:
        found = self._docker.inspect(self._proxy)
        if found is None:
            raise VendorFailed("the proxy isn't there")
        # A reply that isn't whole would otherwise read as a proxy that's on none.
        if found.name != self._proxy or not found.networks:
            raise VendorFailed("Docker doesn't give the proxy's networks")
        return frozenset(found.networks)

    def _disconnect(self, network: str) -> None:
        try:
            self._docker.disconnect(self._proxy, network)
            log("the proxy is taken off a landlord network", name=network)
        except VendorFailed as error:
            # Not swallowed: logged by the network's name, and the read after it says whether the
            # proxy is still there.
            log("the proxy couldn't be taken off a landlord network", name=network, **why(error))


def _by_client(clients: Clients, landlords: list[Container]) -> tuple[list[str], list[str]]:
    """Each listed client's landlord network, and a reason for each client without a sure one."""
    hosting = [each.hosting for each in clients.values() if each.hosting]
    given = {network for each in hosting for network in each.networks()}
    ours, doubts = [], []
    for client in clients:
        named = [each.name for each in landlords if each.labels.get(CLIENT_LABEL) == client]
        if len(named) == 1 and named[0] not in given:
            ours += named
        else:
            doubts.append(f"{client} has no one network labelled as its landlord network alone")
    return ours, doubts


def _result(answer: Answer, reason: str) -> Result:
    return Result(CHECK, answer, f"{CHECK}: {reason}")
