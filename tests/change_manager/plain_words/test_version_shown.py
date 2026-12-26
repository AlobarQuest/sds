"""What a proposal version's page says beside its content: who asked, what has no new value, and
whose work it is; and what's behind the closed control."""

import json

from sds.change_manager.entry_text import TO_THE_CLIENT, TO_THE_WARDEN
from sds.change_manager.page_text import PART_LABELS, WHAT_ITS_FOR
from sds.change_manager.version_shown import NO_NEW_VALUE, version_shown
from sds.propose.what_it_may_touch import ItemKind
from sds.record.samples import VERSION_WITH_A_DEPENDENCY
from tests.change_manager.made_up_pages.test_every_page import PlainView
from tests.change_manager.test_rule_31 import plain, version

SETTING = ItemKind.SETTING.value


def test_a_setting_with_no_new_value_says_so_and_one_with_a_value_doesnt():
    named = [[SETTING, "A"]]
    assert NO_NEW_VALUE in plain(may_touch=named, settings=[])
    valued = plain(may_touch=named, settings=[{"name": "A", "value": "1"}])
    assert NO_NEW_VALUE not in valued


def test_the_fingerprint_and_the_stored_content_are_behind_the_control():
    given = version()
    shown = version_shown(given, TO_THE_CLIENT)
    assert given.fingerprint.sha256 in shown
    assert given.fingerprint.sha256 not in PlainView(shown).text


def test_only_work_someone_asked_for_says_that_they_asked():
    assert PART_LABELS["restatement"] in plain()
    facts = json.loads(VERSION_WITH_A_DEPENDENCY.encoding())
    text = plain(**facts)
    assert WHAT_ITS_FOR in text
    assert PART_LABELS["restatement"] not in text


def test_the_instances_own_work_names_the_instance_as_the_reader_knows_it():
    assert "your instance of SDS" in plain(member=None)
    assert "the client's instance of SDS" in plain(TO_THE_WARDEN, member=None)
