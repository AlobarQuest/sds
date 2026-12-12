"""Rule 33, the start ask's part: a launch starts only from an image pinned by its digest.

The image is `<name>@sha256:<64 lowercase hex>`. A tag alone, a tag with no digest, a digest of
another length or case, or any other shape is the caller's mistake: it raises before the credential
is read or anything is sent.
"""

import pytest

from sds.identity_and_secrets.landlord_launch import Start, StartAsk, is_a_pinned_image
from tests.identity_and_secrets.landlord.launch.conftest import IMAGE, START

DIGEST = "ab12" * 16
NOT_PINNED = [
    "registry.example.test/sds/toolchain",
    "registry.example.test/sds/toolchain:latest",
    "registry.example.test/sds/toolchain:3.14",
    f"registry.example.test/sds/toolchain@sha256:{DIGEST.upper()}",
    f"registry.example.test/sds/toolchain@sha256:{DIGEST[:-1]}",
    f"registry.example.test/sds/toolchain@sha256:{DIGEST}0",
    f"registry.example.test/sds/toolchain@sha512:{DIGEST}{DIGEST}",
    f"registry.example.test/sds/toolchain@{DIGEST}",
    f"@sha256:{DIGEST}",
    f"sha256:{DIGEST}",
    f"Registry/Toolchain@sha256:{DIGEST}",
    f"toolchain @sha256:{DIGEST}",
    f"toolchain@sha256:{DIGEST}\n",
    f"toolchain@sha256:{DIGEST}@sha256:{DIGEST}",
    "",
    None,
    7,
    IMAGE.encode(),
]
PINNED = [
    IMAGE,
    f"toolchain@sha256:{DIGEST}",
    f"library/python@sha256:{DIGEST}",
    f"registry.example.test:5000/sds/tool-chain_2.x@sha256:{DIGEST}",
]


@pytest.mark.parametrize("image", NOT_PINNED)
def test_rule_33_a_start_whose_image_isnt_pinned_by_digest_is_refused_before_sending(
    start, landlord, placed, image
):
    with pytest.raises(ValueError):
        start(image=image)
    assert landlord.sent == []
    assert placed.reads == 0
    assert is_a_pinned_image(image) is False


@pytest.mark.parametrize("image", PINNED)
def test_rule_33_an_image_pinned_by_digest_is_sent_as_it_is(start, landlord, image):
    assert start(image=image).answer is Start.STARTED
    assert landlord.sent[0].json["image"] == image
    assert is_a_pinned_image(image) is True


@pytest.mark.parametrize("image", NOT_PINNED)
def test_rule_33_no_start_ask_holds_an_image_not_pinned_by_digest(image):
    with pytest.raises(ValueError):
        StartAsk(**(START | {"image": image}))
