"""A client's share counts only containers the landlord made, by the reaper's own check of the label
and the name both, so what one client's image says of itself never uses up another's share."""

from dataclasses import replace

import pytest

from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.landlord.launches import (
    CLIENT_LABEL,
    CPU_LABEL,
    KIND_LAUNCH,
    KIND_MIGRATION,
    LABEL,
    MEMORY_LABEL,
)
from tests.landlord.conftest import log_lines, start_body, started
from tests.landlord.isolation.conftest import labelled_as_the_landlords, start_for_b


@pytest.mark.parametrize("kind", [KIND_LAUNCH, KIND_MIGRATION])
@pytest.mark.parametrize("cpu", ["64000", "not-a-number"])
def test_an_images_own_labels_never_count_against_another_clients_share(
    landlord, docker, kind, cpu
):
    labels = {LABEL: kind, CLIENT_LABEL: "client-b", CPU_LABEL: cpu, MEMORY_LABEL: "1"}
    labelled_as_the_landlords(docker, "made-up-app-of-client-a", labels)
    assert start_for_b(landlord) == 200


@pytest.mark.parametrize("label", [CPU_LABEL, MEMORY_LABEL])
@pytest.mark.parametrize("given", ["many", "-1", "1_000", "", "9" * 5000, None])
def test_a_limit_that_isnt_a_number_is_couldnt_check_for_that_client_alone(
    landlord, docker, capfd, label, given
):
    launch = started(landlord)
    container = docker.containers_[launch]
    labels = {key: value for key, value in container.new.labels.items() if key != label}
    if given is not None:
        labels[label] = given
    container.new = replace(container.new, labels=labels)
    capfd.readouterr()
    assert landlord.ask(START_PATH, start_body(number=2)) == (503, b"")
    [line] = log_lines(capfd.readouterr())
    assert line["reason"] == "a container's label gives its limit as no whole number"
    assert start_for_b(landlord) == 200
