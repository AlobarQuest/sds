"""One put-back pass: what a container lacks once Coolify has replaced it, put back with no person
there (HQ decision D-182). It uses the kit's own placing functions, for the client and the landlord
the settings file names, and does far less than a run of the kit:

- It never creates, deploys, resizes, or issues anything, and it asks Coolify nothing.
- A container that's missing, stopped, not exactly one, of another image, or another client's is
  left alone, with everything meant for it, and reported.
- What's checked is what's given: each container is used by Docker's ID for it, so one that takes
  its name during a pass gets nothing until the next pass has checked it.
- A file that's there is never replaced, whatever it holds. The Warden's stop is the one exception:
  the stricter of the server's and the container's holds in both (`kit_stop`).
- A secret is read from Bitwarden only when its file is missing, and no other is. While it can't be
  read, that file waits for the next pass, and nothing else does.
- A container is restarted only for a file that it reads at its start.

What needs no secret goes back first, everywhere. Each piece that fails is reported by name, and the
others go on. Every step looks first, so a second pass finds nothing to do (rule 21)."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from typing import Final

from kit_derived import (
    CLIENTS_FILE,
    change_managers_settings,
    instances_settings,
)
from kit_instance import landlord_knows, place_settings, restart_mark, stop_switch
from kit_landlord import check_nobody_elses, check_the_landlord, place
from kit_networks import check_not_anothers, join, standing_landlord, write_if_other
from kit_record import SETTINGS_FILE
from kit_run import Kit, StopRun, check_runs_as_given, couldnt_check, failed
from kit_secrets import (
    INSTANCES_CREDENTIAL,
    INSTANCES_HEARTBEAT,
    INSTANCES_TOKEN,
    PlacedSecret,
    is_given,
    landlords,
)
from kit_server import Details
from kit_settings import CHANGE_MANAGER, INSTANCE, LANDLORD

from sds.checks.result import Answer, Result, combine
from sds.instance.places import LANDLORD_CREDENTIAL_FILE, PLACED
from sds.landlord.clients import ListError, clients_from
from sds.landlord.vendors import VendorFailed

# The seconds a pass goes on asking Bitwarden, well inside its own limit: one that doesn't answer
# takes up to half a minute for each ask.
SECRETS_LIMIT: Final = 45.0
PUT_BACK: Final = "put back"
NOTHING_NEEDED: Final = "nothing needed"
SPOKEN: Final = {INSTANCE: "the instance's", CHANGE_MANAGER: "Change Manager's"}


@dataclass
class Pass:
    """What one pass put back and restarted, by name, and what it couldn't, with why. It asks
    Bitwarden for nothing more past `ask_until`."""

    ask_until: float
    put_back: list[str] = field(default_factory=list)
    restarted: list[str] = field(default_factory=list)
    problems: list[Result] = field(default_factory=list)

    def attempt[T](self, name: str, step: Callable[[], T]) -> T | None:
        """What `step` gives, or None when it couldn't, with the reason kept under `name`."""
        try:
            return step()
        except StopRun as stop:
            # Not swallowed: kept as this piece's answer, which the pass's line gives. So is each
            # below. None of these reasons holds a secret.
            self.problems.append(Result(name, stop.answer, stop.reason))
        except VendorFailed as error:
            self.problems.append(Result(name, Answer.COULDNT_CHECK, str(error)))
        except OSError as error:
            self.problems.append(Result(name, Answer.COULDNT_CHECK, type(error).__name__))
        return None

    def put(self, name: str, step: Callable[[], bool]) -> bool:
        """Runs a step that puts `name` back if it's missing; whether it did."""
        done = self.attempt(name, step) is True
        if done:
            self.put_back.append(name)
        return done

    @property
    def said(self) -> str:
        if self.problems:
            return Answer.COULDNT_CHECK.value
        return PUT_BACK if self.put_back or self.restarted else NOTHING_NEEDED

    @property
    def answer(self) -> Answer:
        return combine("pass", self.problems).answer if self.problems else Answer.PASSED

    @property
    def reason(self) -> str:
        return "; ".join(f"{each.check}: {each.reason}" for each in self.problems)


def put_back(kit: Kit) -> Pass:
    done = Pass(ask_until=kit.now() + SECRETS_LIMIT)
    landlord = done.attempt("the landlord", lambda: _landlord(kit))
    instance = done.attempt("the instance", lambda: _checked(kit, kit.names.instance, INSTANCE))
    manager = done.attempt("Change Manager", lambda: _change_manager(kit))
    # An instance whose stop couldn't be settled is given nothing to start on (rule 35).
    if instance is not None and not _settled(kit, done, instance):
        instance = None
    if landlord is not None:
        kit.landlord = landlord.name
        _join(kit, done, landlord, "the landlord's network join")
    if instance is not None:
        _put_settings(kit, done, INSTANCE, instance, lambda: _instances_text(kit))
        _join(kit, done, instance, "the instance's network join")
    if manager is not None:
        text = change_managers_settings(kit.settings)
        _put_settings(kit, done, CHANGE_MANAGER, manager, lambda: text)
    if landlord is not None:
        for each in landlords(kit.settings):
            _put_secret(kit, done, landlord.id, f"the landlord's {each.file}", each)
    if instance is not None:
        _put_instances_secrets(kit, done, instance.id)
    # The landlord reads nothing the pass places at its start, so it's never due a restart.
    for part, found in ((INSTANCE, instance), (CHANGE_MANAGER, manager), (LANDLORD, landlord)):
        if found is not None:
            _restart_or_say(kit, done, part, found)
    return done


def _checked(kit: Kit, container: str, part: str) -> Details:
    """The container as it stands, when the pass may touch it, or `StopRun`."""
    found = kit.server.details(container)
    if found is None:
        raise couldnt_check(f"{container} isn't there")
    if found.stopped:
        raise couldnt_check(f"{container} is stopped; it's left as it is")
    if kit.names.instance_network not in found.networks and part != LANDLORD:
        raise failed(f"{container} isn't on the client's network; it's left as it is")
    check_not_anothers(kit, found.networks, container)
    check = check_the_landlord if part == LANDLORD else check_runs_as_given
    check(found, kit.settings.images[part], kit.settings.limits[part])
    return found


def _landlord(kit: Kit) -> Details:
    """The landlord, once its list says it's this client's: with no list, it may be anybody's, or
    wait for a restore."""
    found = _checked(kit, standing_landlord(kit.server, kit.settings), LANDLORD)
    check_nobody_elses(kit, found.id)
    listed = kit.server.read_file(found.id, CLIENTS_FILE)
    if listed is None:
        raise couldnt_check("the landlord has no list; it's left as it is")
    try:
        client = clients_from(listed).get(kit.settings.name)
    except ListError as error:
        raise failed(str(error)) from None
    if client is None:
        raise couldnt_check("the landlord's list doesn't hold the client; it's left as it is")
    # The list names the record by its database's uuid, which its container is named by.
    kit.record = "" if client.record is None else client.record.uuid
    return found


def _change_manager(kit: Kit) -> Details:
    """The one container of Change Manager's image on the client's network. Coolify names it, and
    asking Coolify would take its token."""
    image = kit.settings.images[CHANGE_MANAGER]
    every = [kit.server.details(name) for name in kit.server.attached(kit.names.instance_network)]
    found = [each.name for each in every if each is not None and each.image == image]
    if len(found) != 1:
        raise couldnt_check(f"{len(found)} containers run its pinned image, not one")
    return _checked(kit, found[0], CHANGE_MANAGER)


def _join(kit: Kit, done: Pass, found: Details, name: str) -> None:
    done.put(name, lambda: join(kit.server, found.id, kit.names.landlord_network))


def _settled(kit: Kit, done: Pass, found: Details) -> bool:
    wrote = done.attempt("the Warden's stop", lambda: stop_switch(kit, found.id).settle())
    if wrote:
        done.put_back.append("the Warden's stop")
    return wrote is not None


def _instances_text(kit: Kit) -> str:
    if not kit.landlord or not kit.record:
        raise couldnt_check("the landlord, or the record on its list, isn't known")
    return instances_settings(kit.settings, kit.landlord, kit.record)


def _put_settings(kit: Kit, done: Pass, part: str, found: Details, text: Callable[[], str]) -> None:
    def step() -> bool:
        if kit.server.kind(found.id, SETTINGS_FILE) is not None:
            return False
        given = text()
        with _restart_due(kit, part):
            return place_settings(kit, found.id, given)

    done.put(f"{SPOKEN[part]} settings", step)


@contextmanager
def _restart_due(kit: Kit, part: str) -> Iterator[None]:
    """Marks the part as due a restart before a file it reads at its start is placed, so that a pass
    that ends right after it leaves the restart to the next. A place that fails is due none."""
    made = write_if_other(restart_mark(kit, part), "")
    try:
        yield
    except (StopRun, VendorFailed):
        if made:
            restart_mark(kit, part).unlink()
        raise


def _put_secret(
    kit: Kit,
    done: Pass,
    container: str,
    name: str,
    secret: PlacedSecret,
    check: Callable[[str], None] = lambda text: None,
) -> None:
    """Puts one secret's file back if it's missing, unless `check` refuses its text."""

    def step() -> bool:
        if kit.server.kind(container, f"{PLACED}/{secret.file}") is not None:
            return False
        if kit.now() >= done.ask_until:
            raise couldnt_check("Bitwarden took too long; the next pass tries again")
        text = secret.text(kit.read_secrets(kit.settings, secret.names))
        check(text)
        due = _restart_due(kit, INSTANCE) if secret is INSTANCES_TOKEN else nullcontext()
        with due:
            return place(kit, container, secret.file, text)

    done.put(name, step)


def _put_instances_secrets(kit: Kit, done: Pass, container: str) -> None:
    whose = SPOKEN[INSTANCE]
    _put_secret(kit, done, container, f"{whose} {INSTANCES_TOKEN.file}", INSTANCES_TOKEN)
    if is_given(kit.settings, INSTANCES_HEARTBEAT):
        name = f"{whose} {INSTANCES_HEARTBEAT.file}"
        _put_secret(kit, done, container, name, INSTANCES_HEARTBEAT)
    name = f"{whose} {INSTANCES_CREDENTIAL.file}"
    held = done.attempt(name, lambda: _credential_there(kit, container))
    if held is False:
        _put_secret(
            kit, done, container, name, INSTANCES_CREDENTIAL, lambda text: _check_known(kit, text)
        )


def _credential_there(kit: Kit, container: str) -> bool:
    """Whether the instance holds a landlord credential, which has to be the one the landlord knows.
    With none, the settings have to say where Bitwarden holds it: a pass never makes one."""
    if not kit.landlord:
        raise couldnt_check("the landlord, which knows whether it's the one, isn't known")
    held = kit.server.read_file(container, str(LANDLORD_CREDENTIAL_FILE))
    if held is not None and not landlord_knows(kit, held):
        raise failed("it isn't the one the landlord knows; it's left as it is: run the kit")
    if held is None and not is_given(kit.settings, INSTANCES_CREDENTIAL):
        raise couldnt_check("the settings give no Bitwarden ID for it: run the kit")
    return held is not None


def _check_known(kit: Kit, credential: str) -> None:
    if not landlord_knows(kit, credential.encode()):
        raise failed(
            "Bitwarden's isn't the one the landlord knows, so it isn't placed: run the kit"
        )


def _restart_or_say(kit: Kit, done: Pass, part: str, found: Details) -> None:
    """Restarts the container when a file it reads at its start was placed, by this pass or by one
    that ended before its restart. One that has its files and still isn't running is reported."""

    def step() -> None:
        mark = restart_mark(kit, part)
        if mark.exists():
            kit.server.restart(found.id)
            mark.unlink()
            done.restarted.append(found.name)
        elif not found.running:
            raise couldnt_check(f"it keeps failing at its start: `docker logs {found.name}`")

    done.attempt(found.name, step)
