"""The npm registry reader: one GET for a package's latest version, on the registry's host alone."""

import pytest

from sds.identity_and_secrets.outbound import NoAnswer
from sds.modules.npm_registry.reader import HOST, Latest, LatestAnswer
from tests.modules.npm_registry.conftest import latest


def test_a_good_reply_gives_the_version(reader, registry):
    assert reader.latest("left-pad") == LatestAnswer(Latest.THE_VERSION, "1.3.0")
    [sent] = registry.sent
    assert (sent.method, sent.url, sent.body) == ("GET", f"https://{HOST}/left-pad/latest", None)
    assert "Authorization" not in sent.headers


def test_a_scoped_package_is_read_by_its_whole_name(reader, registry):
    registry.answer(latest("@types/node", "22.1.0"))
    assert reader.latest("@types/node").version == "22.1.0"
    assert registry.sent[0].url == f"https://{HOST}/@types/node/latest"


def test_a_name_that_isnt_npms_is_refused_before_anything_is_sent(reader, registry):
    with pytest.raises(ValueError):
        reader.latest("../secrets")
    assert registry.sent == []


def test_no_answer_is_couldnt_check_naming_the_error_type(reader, registry):
    registry.raises = TimeoutError("zz-the-network-said")
    answer = reader.latest("left-pad")
    assert answer.answer is Latest.COULDNT_CHECK
    assert "TimeoutError" in answer.reason
    assert "zz-the-network-said" not in answer.reason


def test_an_answer_has_three_values_and_isnt_read_as_true_or_false(reader):
    with pytest.raises(TypeError):
        bool(reader.latest("left-pad").answer)


def test_no_answer_is_never_raised(reader, registry):
    registry.raises = NoAnswer("zz")
    assert reader.latest("left-pad").answer is Latest.COULDNT_CHECK
