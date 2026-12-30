import pytest
from typer.testing import CliRunner

from astrohactar.cli.main import build_app
from astrohactar.core import i18n


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


@pytest.fixture
def cli():
    def run(*args):
        return CliRunner().invoke(build_app(), [str(a) for a in args])

    return run
