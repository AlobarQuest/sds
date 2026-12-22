"""The proxy labels a created Change Manager is given in place of Coolify's own: each domain is
served over HTTPS with its certificate, plain HTTP is redirected there, and each address's requests
are limited. No other application is given labels. They're read here as Traefik reads them; nothing
reaches a Coolify or a proxy."""

import base64
import json

import pytest

from sds.landlord.coolify import REQUESTS_A_MINUTE, REQUESTS_AT_ONCE
from tests.landlord.conftest import FakeSender, json_reply
from tests.landlord.creates.conftest import CHANGE_MANAGER_IMAGE
from tests.landlord.creates.test_coolify_creates import DOMAINS, HOSTS, NEW
from tests.landlord.test_coolify import coolify

PORT = 8000


def created(domains=DOMAINS):
    """The body a Change Manager at `domains` is created with."""
    sender = FakeSender(json_reply(201, {"uuid": "madecm1"}))
    coolify(sender).create_image_app(NEW, CHANGE_MANAGER_IMAGE, PORT, domains, HOSTS)
    [sent] = sender.sent
    return json.loads(sent.body)


def labels_of(body):
    """The body's labels by name, in lowercase as Traefik reads names, each given once."""
    lines = base64.b64decode(body["custom_labels"], validate=True).decode().split("\n")
    pairs = [line.split("=", 1) for line in lines]
    labels = {name.lower(): value for name, value in pairs}
    assert len(labels) == len(pairs)
    return labels


def router(labels, domain, entry):
    """The one router for `domain` at the entry point `entry`: its options by name."""
    routers = {}
    for name, value in labels.items():
        if name.startswith("traefik.http.routers."):
            router_name, option = name.removeprefix("traefik.http.routers.").split(".", 1)
            routers.setdefault(router_name, {})[option] = value
    [found] = [
        options
        for options in routers.values()
        if (options["rule"], options["entrypoints"]) == (f"Host(`{domain}`)", entry)
    ]
    return found


def middleware(labels, name):
    start = f"traefik.http.middlewares.{name}.".lower()
    return {
        key.removeprefix(start): given for key, given in labels.items() if key.startswith(start)
    }


def port_of(labels, options):
    return labels[f"traefik.http.services.{options['service']}.loadbalancer.server.port".lower()]


@pytest.mark.parametrize("domain", DOMAINS)
def test_each_domain_is_served_over_https_with_its_certificate_and_a_limit_for_each_address(domain):
    labels = labels_of(created())
    served = router(labels, domain, "https")
    assert (served["tls"], served["tls.certresolver"]) == ("true", "letsencrypt")
    assert port_of(labels, served) == str(PORT)
    # With no source criterion of its own, Traefik counts by the address a request comes from.
    assert middleware(labels, served["middlewares"]) == {
        "ratelimit.average": str(REQUESTS_A_MINUTE),
        "ratelimit.period": "1m",
        "ratelimit.burst": str(REQUESTS_AT_ONCE),
    }


@pytest.mark.parametrize("domain", DOMAINS)
def test_each_domains_plain_http_is_only_redirected_to_https(domain):
    labels = labels_of(created())
    plain = router(labels, domain, "http")
    assert "tls" not in plain
    assert middleware(labels, plain["middlewares"]) == {"redirectscheme.scheme": "https"}


def test_the_proxy_serves_no_other_domain():
    labels = labels_of(created())
    assert labels["traefik.enable"] == "true"
    rules = {value for name, value in labels.items() if name.endswith(".rule")}
    assert rules == {f"Host(`{domain}`)" for domain in DOMAINS}


def test_domains_that_differ_only_by_a_dot_or_a_hyphen_share_no_name():
    first = labels_of(created(("a-b.example.test",)))
    second = labels_of(created(("a.b.example.test",)))
    assert first.keys() & second.keys() == {"traefik.enable"}


def test_coolify_is_told_to_keep_the_labels():
    assert created()["is_container_label_readonly_enabled"] is False


def test_an_app_built_from_a_repository_is_given_no_labels():
    sender = FakeSender(json_reply(201, {"uuid": "madeapp1"}))
    coolify(sender).create_app(NEW, "githubappone", "owner/a-web", "main", 3000, DOMAINS, HOSTS)
    [sent] = sender.sent
    labels = {"custom_labels", "is_container_label_readonly_enabled"}
    assert not labels & json.loads(sent.body).keys()
