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
astrohactar --config astrohactar-demo.toml logs import
astrohactar --config astrohactar-demo.toml session list
astrohactar --config astrohactar-demo.toml session show 2026-01-21
astrohactar --config astrohactar-demo.toml session export 2026-01-21
```

The demo archive is artificial: a few small FITS files with copies, a wrong filter in the header, a damaged file, Canon-like RAWs (one of them in the doubled hour of the clock change), a workspace, and the N.I.N.A. and PHD2 logs of one night in which two lights were deleted later. The scan file format is documented in [docs/ahscan-format.md](docs/ahscan-format.md).

## Sessions and logs

AstroHactar groups your images into nights, sessions and targets. If the N.I.N.A. log, the PHD2 guide log or the CSV files of the *Session Metadata* plugin are available, each light also gets HFR, stars and guiding RMS, and the protocol shows autofocus runs, meridian flips, dithers and errors. Only fixed fields are taken from the logs; user names, other paths and coordinates are dropped.

The N.I.N.A. log lists every saved light, so AstroHactar checks whether all of them are in the archive. Lights that the log shows as weak count as probably rejected; others are reported as missing. If you deleted them on purpose, record that with `session accept-missing NIGHT [--frame N]`. Images in folders such as `rejected` or `aussortiert` count as rejected.

How to collect the logs from the capture computer automatically: [docs/collect-logs.md](docs/collect-logs.md).

License: [MIT](LICENSE)
