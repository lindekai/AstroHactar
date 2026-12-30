from astrohactar import __version__


def test_version_option(cli):
    result = cli("--version")
    assert result.exit_code == 0
    assert f"AstroHactar {__version__}" in result.output


def test_version_command(cli):
    result = cli("version")
    assert result.exit_code == 0
    assert __version__ in result.output
