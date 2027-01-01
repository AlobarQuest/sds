"""The steps that a takeover's move (`move_app`) and its put-back (`put_back_app`) share, some of
which a move to the landlord's build takes too (`move_build`). Each one can be done again (rule 21):
it looks at what's there first, and does only what isn't done.

The Warden's stop is read before each deployment here, and by the move before it starts and before
it says the app has moved (rule 35). A run that meets it ends where it is (`HeldUp`). Each such
place is safe to rest at: the app keeps running, beside its databases.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from sds.identity_and_secrets.outbound import Outbound
from sds.landlord.app_standing import runs_another_commit, why_not_standing
from sds.landlord.asks import Landlord
from sds.landlord.created import DATABASE
from sds.landlord.docker_moving import MovingDocker
from sds.landlord.hold_moves import is_held_as
from sds.landlord.instances_stop import why_stopped
from sds.landlord.logs import log
from sds.landlord.move_checks import address_of
from sds.landlord.move_records import MoveRecords
from sds.landlord.moves import Move, Resource
from sds.landlord.pace import Pace
from sds.landlord.vendors import Container, VendorFailed

# A build, and the health check's own time.
DEPLOY_SECONDS: Final = 1800
# The landlord looks at every container the records name each 30 seconds.
SETTLE_SECONDS: Final = 300


class HeldUp(Exception):
    """The run ends here, for the reason it gives, with the app running where it is."""


@dataclass(frozen=True)
class MoveSteps:
    landlord: Landlord
    docker: MovingDocker
    outbound: Outbound
    state: Path
    pace: Pace = field(default_factory=Pace)

    @property
    def records(self) -> MoveRecords:
        launches = self.landlord.launches
        return MoveRecords(self.state, self.landlord.clients, launches.journal, launches.now)

    def check_the_stop(self, client: str) -> None:
        if (why := why_stopped(self.landlord.launches.docker, client)) is not None:
            raise HeldUp(why)

    def is_deploying(self, move: Move) -> bool:
        return self.landlord.hosting.deployments(move.app).under_way

    def deploy(self, move: Move) -> None:
        """Starts a deployment of the app at the move's one commit, whatever it's pinned to now."""
        self.check_the_stop(move.client)
        commit = move.record["commit"]
        log("the move's app is deployed at the commit it ran", app=move.app, commit=commit)
        self.landlord.hosting.deploy(move.app, commit)

    def wait_for_the_deployment(self, move: Move) -> None:
        self.wait_for_deployments_of(move.app)

    def wait_for_deployments_of(self, app: str) -> None:
        """Until no deployment of the application `app` is waiting or running."""

        def look() -> str | None:
            under_way = self.landlord.hosting.deployments(app).under_way
            return "a deployment of the app is under way" if under_way else None

        self.pace.until(look, DEPLOY_SECONDS)

    def wait_until_it_stands(self, move: Move, network: str) -> None:
        """Until the app stands on `network` alone, and answers at its own address."""
        self.pace.until(lambda: why_not_standing(self.docker, move, network), SETTLE_SECONDS)
        if network == move.apps_network and runs_another_commit(self.docker, move):
            raise HeldUp("the app runs another commit than the move's: someone else deployed it")
        address = address_of(self.landlord.hosting, move.app)
        self.pace.until(lambda: address.ask(self.outbound), SETTLE_SECONDS)

    def wait_for_the_databases(self, move: Move, *networks: str) -> None:
        """Until each of the move's databases is on `networks` and no other."""

        def look() -> str | None:
            for each in databases_of(move):
                if set(self.database(each).networks) != set(networks):
                    return f"the database {each.uuid} isn't on just {' and '.join(networks)}"
            return None

        self.pace.until(look, SETTLE_SECONDS)

    def database(self, resource: Resource) -> Container:
        found = self.docker.inspect(resource.uuid)
        if found is None or not found.running or not is_held_as(found, resource):
            raise VendorFailed(f"the database {resource.uuid} isn't running under its own name")
        return found


def databases_of(move: Move) -> list[Resource]:
    return [each for each in move.resources if each.kind == DATABASE]


def shared_network_of(move: Move) -> str:
    """The network the move takes the app and its databases off, which its checks held to one."""
    return move.resources[0].leaves
