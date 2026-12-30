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
        return CliRunner().invoke(build_app(), [str(a) for a in args], env={"COLUMNS": "200"})

    return run


@pytest.fixture(scope="module")
def demo_db(tmp_path_factory):
    """Demo archive with all three sources scanned and imported (not yet reindexed)."""
    from astrohactar.core.config import load_config
    from astrohactar.demo.archive import make_demo_archive
    from astrohactar.scanner.run import ScanOptions, scan_source
    from astrohactar.store.db import connect
    from astrohactar.store.importer import import_scan
    from astrohactar.store.logs import import_log_dirs

    manifest = make_demo_archive(tmp_path_factory.mktemp("demo") / "d")
    config = load_config(manifest.config_path)
    conn = connect(config.database)
    for src in config.sources:
        options = ScanOptions(exclude=config.exclude, use_exiftool=False)
        import_scan(conn, scan_source(src.name, src.kind, src.path, config.scan_dir, options).path, config)
    import_log_dirs(conn, config.log_dirs)
    yield manifest, config, conn
    conn.close()
