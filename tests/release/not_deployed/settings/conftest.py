"""Work with a statement of settings, run on the conveyor until a set or a head read, then closed
by the Warden at Release, for the tests of which settings its record says were set and not
deployed."""

from sds.orchestrator.place import where_it_stands
from sds.release.settings_not_deployed import settings_set_but_not_deployed
from tests.release.after_the_merge.sets.conftest import Setting
from tests.release.not_deployed.conftest import closed


def ran_to(name, answers=None, steps=1):
    """`Setting`, stepped until the call named `name` is placed, then `steps` steps more, with
    `answers` for the stations."""
    setting = Setting()
    setting.answers = answers or {}
    flow = setting.steps_to(name)
    for _ in range(steps):
        flow.step()
    return setting


def read_closed(setting):
    """Which settings the record says were set and not deployed, once the Warden closed it."""
    entries = closed(setting.flow.record.entries(setting.flow.work))
    place = where_it_stands(setting.flow.work, entries)
    assert place is not None
    return settings_set_but_not_deployed(place, entries)
