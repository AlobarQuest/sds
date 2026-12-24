"""A client's containers can still ask their DNS servers once the firewall's rules are in: a private
or link-local server that Docker asks from the container's network stops the run before them, with a
person's step."""

import json

import pytest

STEP = "clients' DNS"
DAEMONS, RESOLVERS = "etc/docker/daemon.json", "etc/resolv.conf"


def given(world, path, text):
    file = world.kit.root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def step(lines):
    [found] = [each for each in lines if each.get("step") == STEP]
    return found


@pytest.mark.parametrize("server", ["169.254.169.254", "10.0.0.2", "100.100.100.100"])
def test_a_server_the_rules_refuse_is_a_persons_step_before_anything_is_made(world, server):
    given(world, DAEMONS, json.dumps({"dns": ["1.1.1.1", server]}))
    code, lines, changes = world.run()
    assert (code, changes) == (4, [])
    assert server in step(lines)["reason"] and "1.1.1.1" not in step(lines)["reason"]
    assert "public DNS servers" in step(lines)["person"]


@pytest.mark.parametrize(
    ("version", "resolver", "code"),
    [
        ("27.5.1", "10.0.0.2", 4),
        ("27.5.1", "127.0.0.53", 0),
        ("27.5.1", "1.1.1.1", 0),
        ("27.5.1", "fe80::1%eth0", 0),
        # From here on Docker asks the server's own resolvers from the server, not the container.
        ("28.0.0", "10.0.0.2", 0),
    ],
)
def test_the_servers_own_resolver_counts_only_when_docker_asks_it_from_the_container(
    world, version, resolver, code
):
    world.server.dockers_version = f"{version}\n"
    given(world, RESOLVERS, f"# made up\nsearch example.test\nnameserver {resolver}\n")
    assert world.run()[0] == code


def test_dockers_own_setting_stands_before_the_servers_resolver(world):
    world.server.dockers_version = "27.5.1\n"
    given(world, RESOLVERS, "nameserver 10.0.0.2\n")
    given(world, DAEMONS, '{"dns": ["1.1.1.1"]}')
    assert world.run()[0] == 0


@pytest.mark.parametrize("text", ["not json", "[]", '{"dns": "1.1.1.1"}', '{"dns": ["a name"]}'])
def test_settings_of_dockers_that_cant_be_read_are_couldnt_check(world, text):
    given(world, DAEMONS, text)
    code, lines, changes = world.run()
    assert (code, step(lines)["answer"], changes) == (3, "couldn't check", [])


@pytest.mark.parametrize("version", ["", "a word"])
def test_a_version_of_dockers_that_cant_be_read_is_couldnt_check(world, version):
    world.server.dockers_version = version
    assert world.run()[0] == 3


def test_a_docker_that_gives_no_version_is_couldnt_check(world):
    world.server.failing.add("version")
    code, lines, _ = world.run()
    assert (code, step(lines)["reason"].endswith("Docker gave no version")) == (3, True)
