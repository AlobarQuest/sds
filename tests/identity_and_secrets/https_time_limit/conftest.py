"""The real HTTPS sender against a slow server on this machine, whose made-up certificate the
sender trusts for the test alone."""

import ssl

import pytest

from sds.identity_and_secrets.https_sender import https_sender
from tests.fakes.slow_server.conftest import ADDRESS, SlowServer, certificate_in


@pytest.fixture
def slow(tmp_path, monkeypatch):
    """Builds a slow HTTPS server, and gives a function that sends one GET to it."""
    certificate = certificate_in(tmp_path)
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate)

    def server(first=b"", byte=b""):
        return SlowServer(first, byte, tls)

    return server


@pytest.fixture
def get(slow):
    sender = https_sender()

    def send(server, timeout, *largest_body):
        url = f"https://{ADDRESS}:{server.port}/api/health"
        return sender("GET", url, {"User-Agent": "t"}, None, timeout, *largest_body)

    return send
