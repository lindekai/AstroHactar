import hashlib

import numpy as np
import pytest
from astropy.io import fits

from astrohactar.scanner.hashing import HashingReader
from astrohactar.scanner.parsers.fits import FitsError, read_fits


def write(path, data=None, history=None, **cards):
    hdu = fits.PrimaryHDU(data)
    for key, value in cards.items():
        hdu.header[key] = value
    if history:
        hdu.header.add_history(history)
    hdu.writeto(path)
    return path


def parse(path):
    with open(path, "rb") as f:
        reader = HashingReader(f)
        meta, data_hash = read_fits(reader)
        reader.drain()
        return meta, data_hash, reader.hexdigest()


def image(seed=1):
    return np.random.default_rng(seed).integers(0, 65535, size=(8, 8), dtype=np.uint16)


def test_reads_all_cards_and_full_file_hash(tmp_path):
    path = write(tmp_path / "a.fit", image(), history="calibrated", FILTER="UV-IR", OBJECT="M 97")
    meta, data_hash, sha = parse(path)
    assert sha == hashlib.sha256(path.read_bytes()).hexdigest()
    cards = meta["hdus"][0]
    values = {k: v for k, v, _ in cards if k not in ("HISTORY", "COMMENT", "")}
    assert values["FILTER"] == "UV-IR" and values["OBJECT"] == "M 97" and values["BITPIX"] == 16
    assert ["HISTORY", "calibrated", ""] in cards
    assert data_hash.startswith("sha256:")


def test_data_hash_survives_header_change(tmp_path):
    a = write(tmp_path / "a.fit", image(), FILTER="L-eXtreme")
    b = write(tmp_path / "b.fit", image(), history="FILTER corrected", FILTER="UV-IR", NOTE="x" * 60)
    _, hash_a, sha_a = parse(a)
    _, hash_b, sha_b = parse(b)
    assert sha_a != sha_b
    assert hash_a == hash_b


def test_different_data_gives_different_hash(tmp_path):
    _, hash_a, _ = parse(write(tmp_path / "a.fit", image(1)))
    _, hash_b, _ = parse(write(tmp_path / "b.fit", image(2)))
    assert hash_a != hash_b


def test_header_only_has_no_data_hash(tmp_path):
    _, data_hash, _ = parse(write(tmp_path / "h.fit", None, OBJECT="X"))
    assert data_hash is None


def test_multiple_extensions(tmp_path):
    path = tmp_path / "m.fit"
    fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(image(), name="SCI")]).writeto(path)
    meta, data_hash, _ = parse(path)
    assert len(meta["hdus"]) == 2
    assert data_hash is not None


def test_truncated_data_raises(tmp_path):
    path = write(tmp_path / "t.fit", image())
    path.write_bytes(path.read_bytes()[: 2880 + 40])
    with open(path, "rb") as f, pytest.raises(FitsError, match="truncated"):
        read_fits(HashingReader(f))


def test_not_a_fits_file(tmp_path):
    path = tmp_path / "x.fit"
    path.write_bytes(b"hello" * 1000)
    with open(path, "rb") as f, pytest.raises(FitsError):
        read_fits(HashingReader(f))
