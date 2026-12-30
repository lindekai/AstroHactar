# AstroHactar

**English** · [Deutsch](README.de.md)

> Every frame once. Every night on record.

AstroHactar catalogs an astrophotography archive that has grown over years, across a NAS and several drives. It finds every redundant copy, shows how much space you can reclaim, and builds a catalog of your projects, nights and gear, including session logs from FITS headers, N.I.N.A. and PHD2.

The scan only reads. Every change goes through a plan file that you review first: dry run by default, quarantine before deletion, and full undo.

**Status:** under active development towards 0.1. See the [design specification](docs/superpowers/specs/2026-12-28-astrohactar-design.md) (German).

Runs on Windows, macOS and Linux, and in Docker (e.g. Synology).

## Try it (development version)

```bash
pipx install git+https://github.com/lindekai/AstroHactar
astrohactar demo ~/astrohactar-demo
cd ~/astrohactar-demo
astrohactar --config astrohactar-demo.toml scan SYN-01
astrohactar --config astrohactar-demo.toml scan WD-ELEM-3
astrohactar --config astrohactar-demo.toml scan MBP-PixInsight
astrohactar --config astrohactar-demo.toml import scans/*.ahscan
astrohactar --config astrohactar-demo.toml sources list
astrohactar --config astrohactar-demo.toml report storage
astrohactar --config astrohactar-demo.toml report duplicates --by folder
astrohactar --config astrohactar-demo.toml report conflicts
astrohactar --config astrohactar-demo.toml report objects
astrohactar --config astrohactar-demo.toml report calibration
```

The demo archive is artificial: a few small FITS files with copies, a wrong filter in the header, a damaged file, Canon-like RAWs (one of them in the doubled hour of the clock change) and a workspace. The scan file format is documented in [docs/ahscan-format.md](docs/ahscan-format.md).

License: [MIT](LICENSE)
