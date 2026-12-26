"""What the move refuses before it changes anything, each with its reason."""

import json
from dataclasses import replace
from ipaddress import IPv4Address

import pytest

from sds.checks.result import Answer
from sds.landlord.coolify_labels import APP_LABEL, DATABASE_LABEL, PREVIEW_LABEL
from sds.landlord.created import created_record
from sds.landlord.setups import Limits
from tests.landlord.conftest import OTHER_COMMIT
from tests.landlord.move_app.conftest import (
    APPS_NAME,
    DATABASES_NAME,
    OLD,
    OURS,
    SHARED,
    STORE,
    app_container,
)
from tests.landlord.moves.conftest import move_record, resource
from tests.landlord.take_over.conftest import APP, APPS, DATABASE, DATABASES, SECRET

ENVS = f"{APPS}/envs"


def coolify(path, **changed):
    """Changes what Coolify says there, in its settings too."""

    def change(moving):
        reply = moving.coolify.replies[path]
        settings = reply.get("settings", {})
        for key, value in changed.items():
            (settings if key in settings else reply)[key] = value

    return change


def setting(name, value, **more):
    """One more setting of the app's, on the list approved too."""

    def change(moving):
        moving.coolify.replies[ENVS].append({"key": name, "value": value, **more})
        moving.keep_the_list()

    return change


def stands(container, **changed):
    return lambda moving: moving.docker.standing.update({container: changed})


def runs(container, **changed):
    return lambda moving: moving.runs_as(container, **changed)


def beside(**given):
    return lambda moving: moving.runs_beside(**given)


def a_list(old, new):
    """Changes the landlord's list."""

    def change(moving):
        path = moving.running.paths["clients"]
        assert old in path.read_text()
        path.write_text(path.read_text().replace(old, new))

    return change


def then_listed(change):
    """Has the approved list say what `change` makes so."""

    def changed(moving):
        change(moving)
        moving.keep_the_list()

    return changed


def a_move(**changed):
    def change(moving):
        moving.world.place(move_record(**changed))

    return change


def served_at(address):
    """Has the landlord's settings give the server `address`."""

    def change(moving):
        launches = moving.landlord.launches
        launches.settings = replace(launches.settings, server=IPv4Address(address))

    return change


def both(*changes):
    def change(moving):
        for each in changes:
            each(moving)

    return change


SERVED = {"traefik.enable": "true"}
ELSEWHERE = {"app": "otherappuuid", "resources": [resource("app", "otherappuuid")]}
SHARES_IT = {
    "app": "otherappuuid",
    "resources": [resource("app", "otherappuuid"), resource("database", DATABASE)],
}
SHARE = "[clients.client-a.share]\ncpu_millicores = 4000"
REFUSED = {
    "a list part that couldn't be read": (
        lambda moving: moving.coolify.replies.pop(f"{APPS}/storages"),
        "a part of the list couldn't be read",
    ),
    "a failed backup proof": (
        lambda moving: moving.keep_the_list(proofs=[{"database": DATABASE, "answer": "failed"}]),
        f"no backup of the database {DATABASES_NAME} is proven good",
    ),
    "no backup proof": (
        lambda moving: moving.keep_the_list(proofs=[]),
        f"no backup of the database {DATABASES_NAME} is proven good",
    ),
    "a kept list that didn't pass": (
        lambda moving: moving.keep_the_list(answer="couldn't check"),
        "the list kept didn't pass whole",
    ),
    "a kept list changed since": (
        lambda moving: moving.keep_the_list(list={"made": "up"}),
        "the list kept isn't the one approved",
    ),
    "no kept list": (
        lambda moving: (moving.state / "take-overs" / f"client-a.{APP}.json").unlink(),
        "no list is kept",
    ),
    "what runs changed since": (
        coolify(APPS, name="Another name"),
        "what runs now isn't what the approved list says",
    ),
    "an app with no CPU limit": (coolify(APPS, limits_cpus="0"), "the app has no CPU limit"),
    "an app with no memory limit": (coolify(APPS, limits_memory="0"), "the app has no CPU limit"),
    "a database with no limit": (
        coolify(DATABASES, limits_memory="0"),
        f"the database {DATABASES_NAME} has no CPU limit or no memory limit",
    ),
    "a limit that doesn't hold yet": (
        stands(STORE, limits=Limits(0, 0)),
        "runs with other limits than the hosting gives it",
    ),
    "a sum over the share": (
        a_list(SHARE, SHARE.replace("4000", "999")),
        "more than the client's share has left",
    ),
    "a health check that's off": (
        coolify(APPS, health_check_enabled=False),
        "the app's health check is off",
    ),
    "an app that isn't healthy": (stands(OLD, health="unhealthy"), "the app isn't healthy now"),
    "previews": (coolify(APPS, is_preview_deployments_enabled=True), "previews on"),
    "a consistent container name": (
        coolify(APPS, is_consistent_container_name_enabled=True),
        "a fixed name",
    ),
    "a container name of its own": (
        coolify(APPS, custom_container_name_prefix="shop"),
        "a fixed name",
    ),
    "a fixed address": (
        coolify(APPS, custom_docker_run_options="--ip 10.0.1.9"),
        "a fixed address",
    ),
    "a host entry": (
        coolify(APPS, custom_docker_run_options="--add-host=cache:10.0.1.9"),
        "host entries of its own",
    ),
    "a published port": (coolify(APPS, ports_mappings="8080:80"), "publishes a port"),
    "a port that Docker publishes": (stands(OLD, publishes_a_port=True), "publishes a port"),
    "a database's published port": (
        coolify(DATABASES, ports_mappings="5432:5432"),
        f"the database {DATABASES_NAME} publishes a port",
    ),
    "extra aliases": (coolify(APPS, custom_network_aliases="shop"), "the app has other names"),
    "extra aliases in Docker": (
        stands(OLD, aliases=frozenset({"shop"})),
        "the app has other names on its network",
    ),
    "a database's extra aliases": (
        stands(STORE, aliases=frozenset({"store"})),
        f"the database {DATABASES_NAME} has other names",
    ),
    "a public database": (coolify(DATABASES, is_public=True), "is public"),
    "deploy on push": (coolify(APPS, is_auto_deploy_enabled=True), "a push deploys the app"),
    "a deployment under way": (
        lambda moving: moving.coolify.statuses.append("in_progress"),
        "a deployment of the app is under way",
    ),
    "more than one network": (
        then_listed(runs(OLD, networks=(SHARED, "by-hand"))),
        "the app isn't on one shared network alone",
    ),
    "a database on another network": (
        then_listed(runs(STORE, networks=(SHARED, "by-hand"))),
        "isn't on the app's shared network alone",
    ),
    "a client's network": (
        then_listed(
            both(
                runs(OLD, networks=(OURS,)),
                runs(STORE, networks=(OURS,)),
                lambda moving: moving.coolify.replies[f"{APPS}/destinations"][0].update(
                    network=OURS
                ),
            )
        ),
        "the app isn't on a network the hosting shares",
    ),
    "a private service beside it": (
        both(beside(name="cache-one"), setting("CACHE", f"http://u:{SECRET}@cache-one:6379")),
        "settings that name a private service it couldn't reach: CACHE",
    ),
    "a private address": (
        setting("SEARCH", "http://10.0.1.7:9200"),
        "settings that name a private service it couldn't reach: SEARCH",
    ),
    "a private IPv6 address": (
        setting("SEARCH", f"http://u:{SECRET}@[fd00::7]:9200"),
        "settings that name a private service it couldn't reach: SEARCH",
    ),
    "a link-local IPv6 address": (
        setting("SEARCH", "http://[fe80::7]:9200"),
        "settings that name a private service it couldn't reach: SEARCH",
    ),
    "the server's own address": (
        both(served_at("9.9.9.9"), setting("CALLS", f"http://u:{SECRET}@9.9.9.9:7700/x")),
        "settings that name this server's own address: CALLS",
    ),
    "a database at the server's own address": (
        both(served_at("9.9.9.9"), setting("OTHER", f"postgres://u:{SECRET}@9.9.9.9:5432/x")),
        "settings that name this server's own address: OTHER",
    ),
    "another database beside it": (
        setting("OTHER_URL", f"postgres://u:{SECRET}@goneuuid1:5432/x"),
        "settings that name a database the approval doesn't: OTHER_URL",
    ),
    "a client's public name": (
        setting("CALLS", "https://web-b.example.test/x"),
        "settings that name this server's own public names: CALLS",
    ),
    "a public name SDS serves": (
        setting("LOGIN", "https://id.example.test"),
        "settings that name this server's own public names: LOGIN",
    ),
    "a public name of a container beside it": (
        both(
            beside(labels={"traefik.http.routers.x.rule": "Host(`x.example.test`)", **SERVED}),
            setting("CALLS", "https://x.example.test"),
        ),
        "settings that name this server's own public names: CALLS",
    ),
    "a setting the hosting hides": (
        lambda moving: moving.coolify.replies[ENVS].append({"key": "LOCKED"}),
        "LOCKED",
    ),
    "a domain that isn't the client's": (
        a_list('"shop.example.test", ', ""),
        "one of the app's domains isn't among the client's public names",
    ),
    "a repository that isn't the client's": (
        a_list('"made-up-owner/shop"', '"made-up-owner/another"'),
        "the app's repository isn't on the client's list",
    ),
    "a container's name that isn't held": (
        runs(OLD, name=f"{APP}-by-hand"),
        f"{APPS_NAME} has to be deployed again",
    ),
    "an old label": (
        runs(OLD, labels={"coolify.applicationId": "7"}),
        f"{APPS_NAME} has to be deployed again",
    ),
    "two containers of the app": (
        lambda moving: moving.docker.hosted.update(
            {"0f" * 32: app_container("0f" * 32, f"{APP}-20261215T200001")}
        ),
        "the app has 2 running containers",
    ),
    "a move already under way": (a_move(state="moving", **ELSEWHERE), "another move is under way"),
    "a move that names the database": (
        a_move(state="moved", **SHARES_IT),
        "another move names the app or a database",
    ),
    "a damaged move": (
        lambda moving: moving.world.place("not JSON", "client-b.otherappuuid"),
        "a move's record is damaged",
    ),
    "another user of the database": (
        both(beside(), lambda moving: moving.connected.append("10.0.1.4")),
        f"the database {DATABASES_NAME} has another user connected: other-app",
    ),
    "a user that's no container": (
        lambda moving: moving.connected.append("192.0.2.9"),
        "another user connected: an address that no container beside it has",
    ),
    "a container that's told of the database": (
        beside(told=(f"DATABASE_URL=postgres://u:{SECRET}@{DATABASE}:5432/shop",)),
        f"the database {DATABASES_NAME} is in the settings of other-app",
    ),
    "an image that doesn't say its commit": (
        runs(OLD, image=f"{APP}:0123456"),
        "doesn't say the one full commit",
    ),
    "a commit that isn't on its branch": (
        both(
            runs(OLD, image=f"{APP}:{OTHER_COMMIT}"),
            lambda moving: moving.running.launches.code.off_branch.add(OTHER_COMMIT),
        ),
        "the commit the app runs isn't on its branch",
    ),
    "a name that's taken": (
        lambda moving: moving.landlord.clients.write_created(
            APPS_NAME, created_record("client-b", "app", "anotheruuid1", 1, 1)
        ),
        f"the name {APPS_NAME} is taken",
    ),
    "an app that's another client's": (
        lambda moving: moving.landlord.clients.write_created(
            "their-shop", created_record("client-b", "app", APP, 1, 1)
        ),
        f"{APPS_NAME} is another client's",
    ),
    "a database that's on the client's list": (
        lambda moving: moving.landlord.clients.write_created(
            "our-data", created_record("client-a", "database", DATABASE, 1, 1)
        ),
        f"{DATABASES_NAME} is on this client's list already",
    ),
    "an address that doesn't answer": (
        lambda moving: setattr(moving.site, "status", 502),
        "its own address couldn't be checked: shop.example.test answered 502",
    ),
    "a client's network that isn't there": (
        lambda moving: moving.docker.networks_.pop(OURS),
        "its networks couldn't be checked",
    ),
}


@pytest.mark.parametrize("case", REFUSED)
def test_each_refusal_has_its_reason_and_changes_nothing(moving, case):
    change, reason = REFUSED[case]
    change(moving)
    moving.hand.did.clear()
    said = moving.refused()
    assert reason in said
    for value in (SECRET, "9.9.9.9", "fd00::7", "fe80::7"):
        assert value not in said


@pytest.mark.parametrize("what", ["stood", "members"])
def test_what_docker_doesnt_say_refuses(moving, what):
    moving.docker.failing.add(what)
    assert "couldn't be checked" in moving.refused()


def test_a_database_that_doesnt_say_who_is_connected_refuses(moving):
    moving.connected.append("made up")
    assert "a client's address that can't be read" in moving.refused()


@pytest.mark.parametrize(
    ("path", "key"),
    [(APPS, "limits_cpus"), (APPS, "health_check_enabled"), (DATABASES, "is_public")],
)
def test_what_the_hosting_doesnt_say_refuses(moving, path, key):
    del moving.coolify.replies[path][key]
    assert "couldn't be checked" in moving.refused()


def test_every_reason_there_is_is_given_at_once(moving):
    coolify(APPS, ports_mappings="8080:80", is_auto_deploy_enabled=True, limits_cpus="0")(moving)
    coolify(DATABASES, is_public=True)(moving)
    reason = moving.refused()
    for each in ("publishes a port", "a push deploys", "no CPU limit", "is public"):
        assert each in reason


def test_another_approval_than_the_list_kept_is_refused(moving):
    assert "the list kept isn't the one approved" in moving.refused(list_fingerprint="9a" * 32)


def test_an_unknown_client_is_refused(moving):
    assert "no list is kept" in moving.refused(client="client-z")


def test_another_app_beside_it_that_uses_nothing_of_it_is_no_reason(moving):
    labels = {APP_LABEL: "anotheruuid1", PREVIEW_LABEL: "3", DATABASE_LABEL: "anotheruuid2"}
    moving.runs_beside(labels=labels, told=("PORT=1",))
    result = moving.move()
    assert result.answer is Answer.PASSED, result.reason


def test_an_untested_hosting_is_couldnt_check(moving):
    moving.running.served.coolifys_version._read = lambda: "9.9.9"
    result = moving.move()
    assert result.answer is not Answer.PASSED
    assert moving.hand.did == []


def test_no_reason_repeats_a_value(moving, capsys):
    setting("CALLS", f"https://{SECRET}@web-b.example.test/x")(moving)
    reason = moving.refused()
    assert "CALLS" in reason
    assert SECRET not in reason + json.dumps(capsys.readouterr().out)


@pytest.mark.parametrize(
    "value",
    [
        "https://9.9.9.10:7700/x",
        "https://[2620:fe::fe]/x",
        "http://127.0.0.1:80",
        "http://[::1]:80",
    ],
)
def test_an_app_that_names_another_public_address_or_itself_is_moved(moving, value):
    both(served_at("9.9.9.9"), setting("CALLS", value))(moving)
    result = moving.move()
    assert result.answer is Answer.PASSED, result.reason
