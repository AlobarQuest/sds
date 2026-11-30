import pytest

from sds.instance.declarations import Declarations
from sds.instance.settings import SettingsRefusedError, read_settings


@pytest.fixture
def configuration_file(tmp_path):
    return tmp_path / "configuration.toml"


@pytest.fixture
def read(configuration_file):
    """Read this text as the configuration file, for these declarations."""

    def read_text(text, *declared):
        configuration_file.write_bytes(text if isinstance(text, bytes) else text.encode())
        return read_settings(configuration_file, Declarations(declared))

    return read_text


@pytest.fixture
def refused(read):
    """The problems that this text is refused for."""

    def problems(text, *declared):
        with pytest.raises(SettingsRefusedError) as refusal:
            read(text, *declared)
        return refusal.value.problems

    return problems
