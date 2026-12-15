"""Rule 26, the placed file's part: the source holds only what its job needs, which is the path.

It offers one ask, `read`, and keeps no value between asks, so nothing that holds a `PlacedFile`
can take the credential from it except by asking, and a rotated value is read without a restart.
"""

from sds.identity_and_secrets.landlord_replies import PlacedCredential
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.placed_file.conftest import VALUE, Place


def test_rule_26_the_placed_file_offers_only_the_read(place: Place):
    placed = PlacedFile(place())
    assert [name for name in dir(placed) if not name.startswith("_")] == ["read"]


def test_rule_26_the_placed_file_holds_only_its_path(place: Place):
    path = place()
    placed = PlacedFile(path)
    assert placed.read().answer is Read.THE_VALUE
    assert not hasattr(placed, "__dict__")
    assert [getattr(placed, name) for name in PlacedFile.__slots__] == [path]
    assert all(VALUE not in repr(getattr(placed, name)) for name in PlacedFile.__slots__)


def test_rule_26_the_placed_file_is_the_placed_credentials_source(place: Place):
    source: PlacedCredential = PlacedFile(place())
    assert source.read().answer is Read.THE_VALUE
