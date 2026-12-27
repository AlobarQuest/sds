"""A made-up client's server with the kit's run on it, where the status command asks the real
commands of the other two parts: the instance's `sds-show-onboarding`, on a made-up member's record,
and the landlord's own, on a state folder. A client is brought to any of the eight steps, for an app
onboarding creates and for one taken over. Nothing here reaches a server, and every name and value
is made up."""

import io
import json
from contextlib import redirect_stdout
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
import structlog
from kit_record import SETTINGS_FILE
from kit_run import a_persons_step
from onboarding_status import KEPT_RESTORES, MOVE_APP, SHOW, main

from sds.identity_and_secrets.published_keys import KeysUnreadError
from sds.instance.places import WARDENS_STOP_FILE
from sds.instance.show_onboarding import main as show_onboarding
from sds.instance.wardens_stop import StopFile
from sds.landlord import kept_restores, move_app
from sds.landlord.vendors import Executed, VendorFailed
from sds.members_and_directives.readiness import ReadyFor
from sds.orchestrator.stop import WardensStop
from sds.record.member_record import MemberRecord
from sds.record.work_list import WorkList
from tests.instance.show_onboarding.conftest import DATABASE, TheMember, lacks
from tests.landlord.moves.conftest import move_record, place_move, resource
from tests.landlord.server_kit.conftest import (
    CLIENTS_FILE,
    FakeServer,
    World,
    changed_settings,
    world_for,
)
from tests.landlord.test_settings import GOOD

__all__ = ["changed_settings"]

CLIENT, MEMBER = "testclient", "testclient-member"
APP_UUID, DATABASE_UUID = "app-uuid-1", "database-uuid-1"
LOCKS = {"clients.lock", "moves.lock"}
LANDLORDS = {MOVE_APP: move_app, KEPT_RESTORES: kept_restores}


@dataclass(frozen=True)
class Parts:
    """The parts of the instance that `sds-show-onboarding` reads."""

    stop: WardensStop
    member_record: MemberRecord
    record: WorkList


class JoinedServer(FakeServer):
    """The kit's fake server, whose instance and landlord run their own real commands for the
    status. A container whose name starts with one of `unreached` can't be asked, and `spoils`
    changes what a command gave, by the command."""

    def __init__(self, folder):
        super().__init__()
        self.folder, self.state = folder, folder / "landlords-state"
        self.state.mkdir()
        self.member = TheMember(CLIENT)
        self.unreached = set()
        self.spoils = {}

    def execute(self, name, command, folder, timeout, cap):
        if any(name.startswith(each) for each in self.unreached):
            raise VendorFailed("Docker answered 500 to POST /containers/exec")
        match list(command):
            case [asked, "--settings", settings, "--member", member] if asked == SHOW:
                box = self.boxes[self._there(name)]
                return self._ran(asked, lambda: self._show(box, settings, member))
            case [_, "-m", module, *given] if module in LANDLORDS:
                box = self.boxes[self._there(name)]
                return self._ran(module, lambda: self._landlords(box, module, given))
        return super().execute(name, command, folder, timeout, cap)

    def _show(self, box, settings, member):
        assert settings == SETTINGS_FILE
        path, stop = self.folder / "instances-settings.toml", self.folder / "instances-stop"
        path.write_bytes(box.files[settings][0])
        stop.write_bytes(box.files[str(WARDENS_STOP_FILE)][0])
        parts = Parts(StopFile(stop), self.member.member_record, self.member.record)
        arguments = ["--settings", str(path), "--member", member]
        return show_onboarding(arguments, parts_of=lambda _: parts)

    def landlord_reads_its_list(self):
        """As the standing landlord does on each ask, which keeps a copy of a good list."""
        [landlord] = self.named("landlord-")
        given = ["show", "--client", CLIENT, "--app", APP_UUID]
        self._ran("", lambda: self._landlords(self.boxes[landlord], MOVE_APP, given))

    def _landlords(self, box, module, given):
        clients = self.folder / "landlords-clients.toml"
        clients.write_bytes(box.files[CLIENTS_FILE][0])
        settings = GOOD | {
            "SDS_LANDLORD_STATE": str(self.state),
            "SDS_LANDLORD_CLIENTS": str(clients),
        }
        if module == MOVE_APP:
            return move_app.main(given, settings, lambda: pytest.fail("it read an approval"))
        return kept_restores.main(given, settings)

    def _ran(self, what, run):
        said = io.StringIO()
        with redirect_stdout(said):
            code = run()
        structlog.reset_defaults()
        code, output = self.spoils.get(what, lambda *ran: ran)(code, said.getvalue())
        return Executed(code, output.encode(), False)


@dataclass
class Onboarding:
    """One client's onboarding, across the status command's runs."""

    world: World
    server: JoinedServer
    capsys: pytest.CaptureFixture
    folder: Path
    takes_over: bool = False
    lacks_a_secret: bool = True
    keys_answer: bool = True
    said: str = ""
    lines: list = field(default_factory=list)

    @property
    def member(self):
        return self.server.member

    def read_secrets(self, settings, names):
        if self.lacks_a_secret:
            raise a_persons_step("Bitwarden doesn't give the secret github_app_key", "store it")
        return self.world.bitwarden.read(settings, names)

    def fetch_the_keys(self, settings):
        if not self.keys_answer:
            raise KeysUnreadError("the keys address answered 503")

    def run(self, member=MEMBER, user=0, settings=None):
        """The command's exit code; `lines` holds what it printed."""
        self.capsys.readouterr()
        code = main(
            [str(settings or self.world.kit.settings.file), "--member", member],
            kit_for=lambda _: replace(self.world.fresh(), read_secrets=self.read_secrets),
            user=lambda: user,
            lock=self.folder / "held-by-a-run",
            wait=0,
            keys=self.fetch_the_keys,
        )
        self.said = self.capsys.readouterr().out
        self.lines = [json.loads(line) for line in self.said.splitlines()]
        return code

    @property
    def stands(self):
        """Each step's answer, in order."""
        return [line["answer"] for line in self.lines if "step" in line]

    @property
    def next(self):
        return self.lines[-1]

    def step(self, number):
        [line] = [line for line in self.lines if line.get("number") == number]
        return line

    def accounts(self):
        self.lacks_a_secret = False

    def instance(self):
        """A person clears the stop, and the put-back pass runs."""
        assert self.world.person_says("clear") == 0
        self.world.put_back()

    def report(self):
        self.member.proposes(lacks(ReadyFor.UPDATE))

    def additions(self):
        self.member.proposes()

    def approval(self):
        self.member.answers()

    def onboarded(self):
        if self.takes_over:
            self.moves("moved")
        self.member.comes_in_force()

    def backup(self):
        """A good backup, and a restore of one: for a takeover, the proof before its move."""
        self.member.is_backed_up()
        if self.takes_over:
            self.proves("passed")
        else:
            self.restores(DATABASE)

    def update(self):
        self.member.is_updated()

    def stopped_at(self, number, without=()):
        """Does each step before `number`, in order, but for those in `without`."""
        doings = (
            self.accounts,
            self.instance,
            self.report,
            self.additions,
            self.approval,
            self.onboarded,
            self.backup,
            self.update,
        )
        for each, do in enumerate(doings, start=1):
            if each < number and each not in without:
                do()
        self.server.landlord_reads_its_list()
        self.server.changes.clear()

    def moves(self, state, **changed):
        """The landlord's record of the app's move, as far as `state`."""
        record = move_record(
            state,
            client=CLIENT,
            app=APP_UUID,
            apps_network=f"sds-{CLIENT}-apps",
            proposal_fingerprint=self.member.proposed.fingerprint.sha256,
            resources=[resource("app", APP_UUID), resource("database", DATABASE_UUID)],
        )
        place_move(self.server.state, record | changed)

    def proves(self, answer):
        """The landlord's kept list of the takeover, with its database's proof."""
        proof = {"database": DATABASE_UUID, "answer": answer, "reason": ""}
        self._keeps("take-overs", f"{CLIENT}.{APP_UUID}", {"proofs": [proof]})

    def restores(self, database, client=CLIENT, **changed):
        """The landlord's note of a good restore."""
        kept = {"client": client, "database": database, "sha256": "ab" * 32}
        kept |= {"time": "2026-12-15T20:00:00+00:00"}
        self._keeps("restores", f"{client}.{database}", kept | changed)

    def _keeps(self, folder, name, content):
        (self.server.state / folder).mkdir(exist_ok=True)
        (self.server.state / folder / f"{name}.json").write_text(json.dumps(content))

    def everything(self):
        """All that a run could change: the server's files, the landlord's state, and the record;
        but not the landlord's own two locks, which hold nothing and each of its reads takes."""
        folders = (self.server.state, self.world.kit.root)
        files = {
            path: path.read_bytes()
            for folder in folders
            for path in folder.rglob("*")
            if path.is_file() and path.name not in LOCKS
        }
        return files, list(self.member.member_record.kept), list(self.member.record.kept)


@pytest.fixture
def created(tmp_path, capsys, changed_settings):
    """A client whose member's app onboarding creates, once the kit has run. A person hasn't stored
    every secret, nor cleared the Warden's stop."""
    server = JoinedServer(tmp_path)
    world = world_for(tmp_path, capsys, changed_settings(optional=True), server)
    world.coolify.person_adds_destinations()
    server.persons_files = {}
    assert world.run()[0] == 0
    return Onboarding(world, server, capsys, tmp_path)


@pytest.fixture
def taken_over(created):
    """A client whose member's app already runs, and is taken over."""
    created.takes_over = created.member.takes_over = True
    return created


@pytest.fixture(params=["created", "taken over"])
def onboarding(request, created):
    created.takes_over = created.member.takes_over = request.param == "taken over"
    return created
