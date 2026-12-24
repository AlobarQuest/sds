"""The secret store module's station: what a module call to the secret store module reaches (D-126,
D-130, D-163, D-164, D-165; rules 11, 18, 21, 23, 25, 30).

The wiring builds it as `SecretStoreStation(actor, landlord, *, clock, rotation, restarts,
backups, migrations)`: the module's actor; the landlord caller, which reads the landlord credential
at each ask and holds the outbound guard and its own timeout; the clock a launch's start is checked
against; and the rotation, restart caller, backup caller, and migrate caller below. It keys it by
`MODULE`.

Release, Make, and Watch and report ask it six things, each the landlord's: a deploy, a set, and a
launch's start, run, network close, and removal. Which one a call is, its ask's keys say, and the
call's own reader then reads it strictly (rule 30). A close and a remove both name only a launch,
so the call tells them apart: a remove names that launch as what it acts on and deletes (rule 25),
and a close names it as neither. A call to another module, an ask of no call's shape, one its
reader refuses, a launch's call that's neither, and any other call that names something to delete
are refused with `ValueError` before
anything is sent, in words that don't repeat the ask; the station gives no reply, so the conveyor
raises it, and it's never read as passed.

Each ask acts, so each needs its call to name what it may act on, and a remove also needs its
launch named as what it may act on; otherwise it's refused before anything is sent (rule 25). A
reply names what its call may act on only when the landlord acted: started, set, finished, closed,
or removed, which also names the launch deleted. Asking again is safe (rule 21): the landlord's
contract answers the same deploy, set, and start again without a second act, answers one run of a
launch's step for each ask, keeps a closed network closed, and answers already gone for a launch
removed. A reply never holds a set's value, a couldn't check's reason, or the credential (rule 23).

The station also asks the landlord five things for another part, each with no module call: a
GitHub token for the GitHub and toolchain modules' `RepositoryToken`, a launch's files read out for
the GitHub module's round write, a model's edits written into a launch and an allowed command run
in it for Make's model loop (D-169), and a secret value placed in one of the client's containers. So
it's the only station handed the landlord caller (rule 26; D-130): another module's station is
handed this station, asks it for what it needs, and gets back only that answer. A place has no
module call, since a call's ask goes into the record and a secret never does (rule 23).

Release also asks it to restart one of the member's apps (`restart_call`, house rule 4), when the
wiring joins the landlord's restart caller (`landlord_restart.RestartCaller`). The call names the
work's member as what it may act on, as a deploy does, and its reply names it only when the restart
started. Asking again with the same ask id restarts nothing more (rule 21). With no restart caller
joined, a restart's ask is refused with `ValueError`, as any ask it takes no shape of.

Release also asks it to back up one of the member's databases (`backup_call`, house rule 5), when
the wiring joins the landlord's backup caller (`landlord_backup.BackupCaller`). The call names the
work's member as what it may act on, and its reply names it only when the database was backed up,
holding the backup's time, size, checksum, and key. Asking again with the same ask id dumps nothing
more (rule 21). With no backup caller joined, a backup's ask is refused with `ValueError`.

Release also asks it to run the member app's migrations on one of its databases (`migrate_call`,
D-172), when the wiring joins the landlord's migrate caller (`landlord_migrate.MigrateCaller`). The
call names the work's member as what it may act on, and its reply names it only when the run is
done, whatever its exit code, since a run that failed may still have changed the database. Asking
again with the same ask id runs nothing more (rule 21). With no migrate caller joined, a run's ask
is refused with `ValueError`.

Make, Verify, Release, and Watch and report also ask it a rotation's steps (`rotation_call`), when
the wiring joins the rotations of the secrets SDS makes for itself (`rotations.Rotations`), which
hold the client's store at Bitwarden and the landlord's asks. A step that acts names the secret it
rotates as what it may act on; the delete names the temporary secret as what it may act on and
delete (rule 25); the confirm names neither. A reply names them only when the step was done. With
no rotation joined, a rotation's ask is refused with `ValueError`, as any ask it takes no shape of.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from datetime import datetime
from typing import Final, Protocol, runtime_checkable

from sds.checks.json_object import object_from
from sds.identity_and_secrets import (
    backup_call,
    deploy_call,
    launch_call,
    launch_run_call,
    migrate_call,
    restart_call,
    set_call,
)
from sds.identity_and_secrets.landlord import GitHubTokenAnswer
from sds.identity_and_secrets.landlord_backup import Backup, BackupAnswer
from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_launch import (
    LAUNCH_KEY,
    START_KEYS,
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
)
from sds.identity_and_secrets.landlord_launch_read import ReadAnswer
from sds.identity_and_secrets.landlord_launch_run import (
    RUN_KEYS,
    Close,
    CloseAnswer,
    Run,
    RunAnswer,
)
from sds.identity_and_secrets.landlord_launch_write import WriteAnswer
from sds.identity_and_secrets.landlord_migrate import Migrate, MigrateAnswer, MigrationRun
from sds.identity_and_secrets.landlord_place import PlaceAnswer
from sds.identity_and_secrets.landlord_replies import MODULE
from sds.identity_and_secrets.landlord_restart import Restart, RestartAnswer
from sds.identity_and_secrets.landlord_set import SetAnswer, SetVariable
from sds.identity_and_secrets.rotation_call import ASK_KEYS, Outcome, Step, kept_asked, new_asked
from sds.identity_and_secrets.rotation_call import asked as rotation_asked
from sds.identity_and_secrets.rotation_call import reply as rotation_reply
from sds.identity_and_secrets.rotations import Rotations
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_writer import Change
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply

NOT_ITS_ASK: Final = "the secret store station takes no ask of this shape"
NAMES_NOTHING: Final = "a call to the landlord names nothing it may act on"
NOT_ITS_LAUNCH: Final = (
    "a remove names its launch to act on and delete; a close names it for neither"
)
DELETES_NOTHING: Final = "only a launch's remove names something to delete"
NO_ROTATION: Final = "the secret store station has no rotation joined"
NO_RESTARTS: Final = "the secret store station has no restart caller joined"
NO_BACKUPS: Final = "the secret store station has no backup caller joined"
NO_MIGRATIONS: Final = "the secret store station has no migrate caller joined"
NOT_THE_ROTATIONS: Final = (
    "a rotation's step names its secret to act on, the delete its temporary secret to act on and"
    " delete, and the confirm nothing"
)


@runtime_checkable
class LandlordAsks(Protocol):
    """What the station needs of the landlord caller."""

    def deploy(self, resource: str, commit: str) -> DeployAnswer: ...

    def set_variable(self, resource: str, name: str, value: str) -> SetAnswer: ...

    def start_launch(
        self,
        *,
        work: str,
        round: int,
        number: int,
        image: str,
        repository: str,
        commit: str,
        cpu_millicores: int,
        memory_mib: int,
        time_limit_s: int,
        now: datetime,
    ) -> StartAnswer: ...

    def run_in_launch(
        self, *, launch: str, step: int, command: tuple[str, ...], time_limit_s: int
    ) -> RunAnswer: ...

    def close_network(self, launch: str) -> CloseAnswer: ...

    def remove_launch(self, launch: str) -> RemoveAnswer: ...

    def github_token(self, resource: str, expected: str, now: datetime) -> GitHubTokenAnswer: ...

    def read_out(self, launch: str) -> ReadAnswer: ...

    def write_files(self, *, launch: str, step: int, files: Sequence[Change]) -> WriteAnswer: ...

    def place_secret(self, container: str, name: str, value: SecretValue) -> PlaceAnswer: ...


class RestartsApps(Protocol):
    """What the station needs of the landlord's restart caller."""

    def restart(self, resource: str, ask_id: str) -> RestartAnswer: ...


class BacksUpDatabases(Protocol):
    """What the station needs of the landlord's backup caller."""

    def back_up(self, resource: str, ask_id: str) -> BackupAnswer: ...


class RunsMigrations(Protocol):
    """What the station needs of the landlord's migrate caller."""

    def migrate(self, run: MigrationRun) -> MigrateAnswer: ...


class SecretStoreStation:
    def __init__(
        self,
        actor: Actor,
        landlord: LandlordAsks,
        *,
        clock: Callable[[], datetime],
        rotation: Rotations | None = None,
        restarts: RestartsApps | None = None,
        backups: BacksUpDatabases | None = None,
        migrations: RunsMigrations | None = None,
    ) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODULE:
            raise ValueError("the secret store station replies as a module")
        if not isinstance(landlord, LandlordAsks):
            raise ValueError("the secret store station asks through the landlord caller")
        if not callable(clock):
            raise ValueError("the secret store station checks a start against a clock")
        self._actor = actor
        self._landlord = landlord
        self._clock = clock
        self._rotation = rotation
        self._restarts = restarts
        self._backups = backups
        self._migrations = migrations
        self._asks: Mapping[frozenset[str], Callable[[ModuleCall], Reply]] = {
            deploy_call.ASK_KEYS: self._deploy,
            set_call.ASK_KEYS: self._set,
            restart_call.ASK_KEYS: self._restart,
            backup_call.ASK_KEYS: self._backup,
            migrate_call.ASK_KEYS: self._migrate,
            START_KEYS: self._start,
            RUN_KEYS: self._run,
            frozenset({LAUNCH_KEY}): self._close_or_remove,
        }

    def call(self, asking: Asked, /) -> Reply:
        """Make the one landlord ask the call names, and reply with its answer."""
        call = asking.call
        if not isinstance(call, ModuleCall) or call.module != MODULE:
            raise ValueError("the secret store station takes only a call to its module")
        body = object_from(call.ask) if type(call.ask) is str else None
        if body is not None and frozenset(body) in ASK_KEYS:
            return self._rotate(asking.work, call)
        answer = None if body is None else self._asks.get(frozenset(body))
        if answer is None:
            raise ValueError(NOT_ITS_ASK)
        if call.may_delete and answer != self._close_or_remove:
            raise ValueError(DELETES_NOTHING)
        return answer(call)

    def github_token(self, resource: str, expected: str, now: datetime) -> GitHubTokenAnswer:
        """A short-lived GitHub token for the repository the landlord names `resource`."""
        return self._landlord.github_token(resource, expected, now)

    def read_out(self, launch: str) -> ReadAnswer:
        """The changed files of the launch the landlord names `launch`."""
        return self._landlord.read_out(launch)

    def write_files(self, *, launch: str, step: int, files: tuple[Change, ...]) -> WriteAnswer:
        """Write a model's checked edits into the launch the landlord names `launch`, as its step
        `step` (D-169)."""
        return self._landlord.write_files(launch=launch, step=step, files=files)

    def run_in_launch(
        self, *, launch: str, step: int, command: tuple[str, ...], time_limit_s: int
    ) -> RunAnswer:
        """Run a command the model station allowed in the launch the landlord names `launch`, as
        its step `step` (D-163)."""
        return self._landlord.run_in_launch(
            launch=launch, step=step, command=command, time_limit_s=time_limit_s
        )

    def place_secret(self, container: str, name: str, value: SecretValue) -> PlaceAnswer:
        """Place `value` as the secret `name` in the client's container the landlord names
        `container`. The answer never holds the value."""
        return self._landlord.place_secret(container, name, value)

    def _deploy(self, call: ModuleCall) -> Reply:
        resource, commit = deploy_call.asked(call.ask)
        _check_names_what_it_acts_on(call)
        answer = self._landlord.deploy(resource, commit)
        data = deploy_call.reply(resource, commit, answer)
        return self._reply(data, call, answer.answer is Deploy.STARTED)

    def _set(self, call: ModuleCall) -> Reply:
        resource, name, value = set_call.asked(call.ask)
        _check_names_what_it_acts_on(call)
        answer = self._landlord.set_variable(resource, name, value)
        return self._reply(
            set_call.reply(resource, name, answer), call, answer.answer is SetVariable.SET
        )

    def _restart(self, call: ModuleCall) -> Reply:
        resource, ask_id = restart_call.asked(call.ask)
        _check_names_what_it_acts_on(call)
        if self._restarts is None:
            raise ValueError(NO_RESTARTS)
        answer = self._restarts.restart(resource, ask_id)
        data = restart_call.reply(resource, ask_id, answer)
        return self._reply(data, call, answer.answer is Restart.STARTED)

    def _backup(self, call: ModuleCall) -> Reply:
        database, ask_id = backup_call.asked(call.ask)
        _check_names_what_it_acts_on(call)
        if self._backups is None:
            raise ValueError(NO_BACKUPS)
        answer = self._backups.back_up(database, ask_id)
        data = backup_call.reply(database, ask_id, answer)
        return self._reply(data, call, answer.answer is Backup.BACKED_UP)

    def _migrate(self, call: ModuleCall) -> Reply:
        run = migrate_call.asked(call.ask)
        _check_names_what_it_acts_on(call)
        if self._migrations is None:
            raise ValueError(NO_MIGRATIONS)
        answer = self._migrations.migrate(run)
        return self._reply(migrate_call.reply(run, answer), call, answer.answer is Migrate.DONE)

    def _start(self, call: ModuleCall) -> Reply:
        asked = launch_call.start_asked(call.ask)
        _check_names_what_it_acts_on(call)
        answer = self._landlord.start_launch(**asdict(asked), now=self._clock())
        data = launch_call.start_reply(asked, answer)
        return self._reply(data, call, answer.answer is Start.STARTED)

    def _run(self, call: ModuleCall) -> Reply:
        asked = launch_run_call.run_asked(call.ask)
        _check_names_what_it_acts_on(call)
        answer = self._landlord.run_in_launch(
            launch=asked.launch,
            step=asked.step,
            command=asked.command,
            time_limit_s=asked.time_limit_s,
        )
        data = launch_run_call.run_reply(asked, answer)
        return self._reply(data, call, answer.answer is Run.FINISHED)

    def _close_or_remove(self, call: ModuleCall) -> Reply:
        """A remove when the call names the launch to act on and delete, and a close when it names
        the launch for neither; anything between is refused."""
        _check_names_what_it_acts_on(call)
        # A close's ask and a remove's are the same shape: the launch's name alone.
        launch = launch_run_call.close_asked(call.ask)
        named = launch in call.may_act_on
        if call.may_delete == (launch,) and named:
            return self._remove(call, launch)
        if call.may_delete or named:
            raise ValueError(NOT_ITS_LAUNCH)
        answer = self._landlord.close_network(launch)
        data = launch_run_call.close_reply(launch, answer)
        return self._reply(data, call, answer.answer is Close.CLOSED)

    def _remove(self, call: ModuleCall, launch: str) -> Reply:
        answer = self._landlord.remove_launch(launch)
        gone = answer.answer is Remove.REMOVED
        return Reply(
            by=self._actor,
            data=launch_call.remove_reply(launch, answer),
            acted_on=call.may_act_on if gone else (),
            deleted=(launch,) if gone else (),
        )

    def _rotate(self, work: str, call: ModuleCall) -> Reply:
        """The rotation's step the call asks, for `work`, once the call names what it acts on."""
        if self._rotation is None:
            raise ValueError(NO_ROTATION)
        step, secret, temporary = rotation_asked(call.ask)
        acts_on = {
            Step.CONFIRM: ((), ()),
            Step.DELETE: ((temporary,), (temporary,)),
            Step.DELETE_KEPT: ((temporary,), (temporary,)),
        }.get(step, ((secret,), ()))
        if (call.may_act_on, call.may_delete) != acts_on:
            raise ValueError(NOT_THE_ROTATIONS)
        rotation = self._rotation.of(secret)
        if step is Step.MAKE:
            answer = rotation.make(work, secret)
        elif step is Step.CONFIRM:
            answer = rotation.confirm(secret)
        elif step is Step.KEEP:
            assert temporary is not None
            answer = rotation.keep(work, secret, temporary, new_asked(call.ask))
        elif step is Step.SWITCH:
            assert temporary is not None
            kept, old = kept_asked(call.ask)
            answer = rotation.switch(work, secret, temporary, new_asked(call.ask), kept, old)
        elif step is Step.DELETE_KEPT:
            assert temporary is not None
            answer = rotation.delete_kept(work, secret, temporary)
        else:
            assert temporary is not None
            act = rotation.check if step is Step.CHECK else rotation.delete
            answer = act(work, secret, temporary)
        acted = answer.outcome is Outcome.DONE
        return Reply(
            by=self._actor,
            data=rotation_reply(step, secret, temporary, answer),
            acted_on=call.may_act_on if acted else (),
            deleted=call.may_delete if acted else (),
        )

    def _reply(self, data: str, call: ModuleCall, acted: bool) -> Reply:
        return Reply(by=self._actor, data=data, acted_on=call.may_act_on if acted else ())


def _check_names_what_it_acts_on(call: ModuleCall) -> None:
    if not call.may_act_on:
        raise ValueError(NAMES_NOTHING)
