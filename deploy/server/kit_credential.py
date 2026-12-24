"""The instance's landlord credential (D-126), as the kit and the put-back pass both give it to a
container that lacks the one the landlord knows (HQ decision D-183).

The landlord's own command makes it and keeps only its hash, so making one ends the old one. It's
made as a first copy in the landlord's container, at a path only these two use, then placed in the
instance's, and then the first copy is removed: no other is kept. Whatever stops between two of
those is finished by the next run or pass, with the same credential, since a first copy that the
landlord knows is placed before another is made (rule 21). The value goes from file to file, and
never on a command line or in a line that's printed (rule 23)."""

import hashlib
from dataclasses import dataclass
from typing import Final

from kit_derived import HASHES_FILE
from kit_run import PYTHON, Kit, couldnt_check

from sds.checks.json_object import object_from
from sds.instance.places import LANDLORD_CREDENTIAL_FILE
from sds.landlord.vendors import VendorFailed

ISSUE: Final = (PYTHON, "-m", "sds.landlord.issue_credential")


@dataclass(frozen=True)
class InstancesCredential:
    """The client's one, between the landlord's container and the instance's, each by its name or
    its ID."""

    kit: Kit
    landlord: str
    instance: str

    def is_the_one(self) -> bool | None:
        """Whether the one the instance holds is the one the landlord knows; None with none held."""
        held = self.kit.server.read_file(self.instance, str(LANDLORD_CREDENTIAL_FILE))
        return None if held is None else self._is_known(held)

    def left(self) -> bytes | None:
        """The first copy left by a run or a pass that stopped, when the landlord knows it."""
        copy = self.kit.server.read_file(self.landlord, self.kit.names.first_copy)
        return copy if copy is not None and self._is_known(copy) else None

    def make(self) -> bytes:
        """A new one, in place of the client's old one. It takes the place of a first copy the
        landlord doesn't know, since the command never writes over a file."""
        path = self.kit.names.first_copy
        self.remove(path)
        given = ("--hashes", HASHES_FILE, "--client", self.kit.settings.name, "--to", path)
        self.kit.execute(self.landlord, (*ISSUE, *given), "making the landlord credential")
        made = self.kit.server.read_file(self.landlord, path)
        if made is None:
            raise VendorFailed("the landlord credential isn't where it was made")
        return made

    def place(self, credential: bytes) -> None:
        self.kit.server.place_file(self.instance, LANDLORD_CREDENTIAL_FILE.name, credential)

    def remove(self, path: str) -> bool:
        """Removes a copy at `path` in the landlord's container; whether one was there."""
        if self.kit.server.kind(self.landlord, path) is None:
            return False
        command = ("rm", "-f", "--", path)
        self.kit.execute(self.landlord, command, "removing a copy of the landlord credential")
        return True

    def _is_known(self, credential: bytes) -> bool:
        """Whether the landlord keeps this credential's hash for the client."""
        hashes = object_from(self.kit.server.read_file(self.landlord, HASHES_FILE) or b"{}")
        if hashes is None:
            raise couldnt_check("the landlord's hashes can't be read")
        return hashlib.sha256(credential).hexdigest() == hashes.get(self.kit.settings.name)
