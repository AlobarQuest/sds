"""Rule 33, the npm toolchain module's part: the image Make's npm launches start from is pinned by
its digest, and its one home is this module (build quality 1)."""

import importlib.util

from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.modules.toolchain.launch_image import NPM_LAUNCH_IMAGE


def test_rule_33_the_npm_launch_image_is_pinned_by_its_digest():
    assert is_a_pinned_image(NPM_LAUNCH_IMAGE)


def test_rule_33_the_instance_keeps_no_copy_of_the_launch_image():
    assert importlib.util.find_spec("sds.instance.npm_launch_image") is None
