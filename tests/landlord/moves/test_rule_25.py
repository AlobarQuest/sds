"""Rule 25: the landlord moves only the containers a move's record names. A label alone never says
that one is, since an image can set any label."""

import pytest

from sds.checks.result import Answer
from sds.landlord.coolify_labels import APP_LABEL, DATABASE_LABEL, PREVIEW_LABEL
from sds.landlord.vendors import Container
from tests.landlord.moves.conftest import (
    APP,
    DATABASE,
    NEW,
    NEW_NAME,
    SHARED,
    app_container,
    move_record,
)


def labelled(name, **labels):
    return Container(name, labels, (SHARED,), True, id=NEW)


def left(world, container):
    """What the hold finds, once neither a look nor a start has touched `container`."""
    world.place(move_record("moved"))
    world.runs(container)
    world.starts.append(lambda: container.id)
    # The first look ends at what's newly wrong, and the second reads the starts.
    world.hold()
    found = world.hold()
    assert world.docker.moved == []
    assert world.on(container.id) == {SHARED}
    return found


@pytest.mark.parametrize(
    "container",
    [
        app_container(uuid="anotheruuid1"),
        app_container(uuid=f"{APP}x"),
        app_container(uuid=APP.upper()),
        labelled(DATABASE, **{DATABASE_LABEL: "anotheruuid1"}),
        labelled(NEW_NAME),
        # Each kind's label counts for that kind alone.
        labelled(DATABASE, **{APP_LABEL: DATABASE}),
    ],
)
def test_rule_25_one_without_the_exact_label_is_left(world, container):
    assert left(world, container).answer is Answer.PASSED


@pytest.mark.parametrize(
    "container",
    [
        app_container(name="someone-elses"),
        app_container(name=f"{APP}x-110000000002"),
        app_container(name=f"web-{APP}-110000000002"),
        # A Compose service named for the app, in another resource.
        app_container(name=f"{APP}-anotheruuid1-110000000002"),
        app_container(name=f"{APP}-anotheruuid1"),
        labelled("someone-elses", **{DATABASE_LABEL: DATABASE}),
        labelled(f"{DATABASE}-1", **{DATABASE_LABEL: DATABASE}),
    ],
)
def test_rule_25_one_with_the_label_alone_is_left_and_said(world, container):
    found = left(world, container)
    assert found.answer is Answer.FAILED
    assert container.name in found.reason


@pytest.mark.parametrize(
    "container",
    [app_container(name=f"{APP}-pr-7"), app_container(**{PREVIEW_LABEL: "7"})],
)
def test_rule_25_a_preview_is_left(world, container):
    assert left(world, container).answer is Answer.PASSED
