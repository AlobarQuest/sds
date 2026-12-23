"""A dump goes from its file to R2 in pieces: neither the landlord nor the outbound guard ever holds
it whole, and what R2 is sent is the dump, byte for byte."""

import hashlib
import json
import secrets
import tracemalloc
from datetime import UTC, datetime

from sds.identity_and_secrets.outbound import FileBody, Reply
from sds.landlord.r2 import R2
from tests.landlord.backups.conftest import backing_landlord, backup_body
from tests.landlord.conftest import outbound

MIB = 1024 * 1024
SIZE = 48 * MIB
# Far below the dump's size, and above a few pieces of it.
MOST_HELD = 12 * MIB


class Draining:
    """R2, reading a body as it arrives and keeping only its size and checksum."""

    def __init__(self):
        self.size = 0
        self.sha256 = hashlib.sha256()

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        if method != "PUT":
            return Reply(500, b"")
        for piece in body.pieces() if isinstance(body, FileBody) else [body]:
            self.size += len(piece)
            self.sha256.update(piece)
        return Reply(200, b"")


def test_a_dump_is_sent_whole_and_never_held_whole(tmp_path):
    sent = Draining()
    storage = R2("made-up.r2.cloudflarestorage.com", outbound(sent), now=lambda: datetime.now(UTC))
    dump = secrets.token_bytes(MIB) * (SIZE // MIB)
    with backing_landlord(tmp_path, storage, most_bytes=SIZE) as backing:
        backing.docker.programs["sh"] = lambda root, arguments: (0, dump)
        tracemalloc.start()
        try:
            status, reply = backing.ask(backup_body())
            _, most_held = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    assert status == 200
    checksum = hashlib.sha256(dump).hexdigest()
    assert (sent.size, sent.sha256.hexdigest()) == (SIZE, checksum)
    assert (json.loads(reply)["size"], json.loads(reply)["sha256"]) == (SIZE, checksum)
    assert most_held < MOST_HELD
