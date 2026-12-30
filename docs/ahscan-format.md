# The `.ahscan` scan file (format version 1)

A scan file is the complete state of **one source** at one point in time. The scanner writes it where the data lives (e.g. in a container on a NAS); the main program imports it into its database. Any language can read and write the format.

- **Container:** gzip-compressed text, UTF-8, one JSON object per line (JSON Lines), `\n` line ends.
- **Schema:** [`src/astrohactar/schema/ahscan-1.schema.json`](../src/astrohactar/schema/ahscan-1.schema.json) (JSON Schema 2020-12).
- **File name:** `<source>_<YYYYmmddTHHMMSSZ>_<first 8 characters of scan_id>.ahscan`. While a scan runs, the file ends in `.ahscan.partial`.
- **Privacy:** the file contains paths and full FITS headers, which may hold site coordinates (`SITELAT`, `SITELONG`). Do not share it publicly.

## Records

Every record has a `type`. The order is: one `header`, then any number of `file`, `error` and `log` records, then one `footer`.

| type | Fields |
|---|---|
| `header` | `format` = `"ahscan"`, `version` = 1, `scan_id` (UUID), `scanner`, `source` {`name`, `kind`: nas \| local \| external}, `device`, `os`, `mode`: quick \| full, `started_utc`, `volume_total`, `volume_free` (bytes) |
| `file` | `path` (relative to the source, `/`, as found on disk), `size`, `mtime` (UTC), `mtime_ns`, `sha256`, `hashed_utc` (when the hash was computed), `data_hash` (FITS only: `sha256:` over the image data of all HDUs, without headers), `kind`: fits \| raw \| xisf \| image \| other, `meta`, `preview` |
| `error` | `path`, `stage`: stat \| read \| hash \| header, `message` |
| `log` | `path`, `parser`: nina_log \| phd2 \| nina_meta (`nina_af` is reserved), `records`: whitelisted records, see below |
| `footer` | `files`, `errors`, `finished_utc` |

All times are UTC: `YYYY-MM-DDTHH:MM:SSZ`.

### `meta`

- FITS: `{"format": "fits", "hdus": [[[keyword, value, comment], …], …]}` – every card of every HDU in its original order, including `HISTORY`, `COMMENT` and blank cards.
- RAW and images: `{"format": "exif", "extractor": "exiftool" | "exifread <version>", "tags": {…}}`. File system tags (file name, folder, dates) are left out.
- XISF: `{"format": "xisf", "fits_keywords": [[name, value, comment], …], "properties": {id: value}}`.

A file whose metadata could not be read still gets a `file` record (size and hash are known) plus an `error` record with `stage` = `header`.

### `log`

Written right after the `file` record of a recognised log file. `records` holds only fixed fields; paths are cut down to the file name and at most four folders below the image folder, user names, profile names and coordinates are dropped. Times are local times of the capture computer (`YYYY-MM-DDTHH:MM:SS`), only `start_utc` is UTC.

- `nina_log` (`*.log` of N.I.N.A.): `app` {version}, `sequence` {t, end}, `started` {t, type}, `image` {t (exposure start), saved, type, exp, filter, name, dir, hfr, stars}, `autofocus` {t, end_t, start, end, ok, reason, temp, points [[position, hfr, stars]]}, `event` {t, code, p}. Event codes: flip_start, flip_end, park, cool {temp}, warm, polar_alignment, center, target {name}, dither, filter {name}, error {kind}, warning {kind}.
- `phd2` (`PHD2_GuideLog_*.txt`): `app` {version}, `guide` {t, end, scale (″/px), focal_length, camera, exposure_ms, frames [[seconds after t, RA px, Dec px]]; a lost star has null distances}, `event` {t, code: calibration | dither}.
- `nina_meta` (Session Metadata plugin: `ImageMetaData`, `AcquisitionDetails`, `WeatherData` as .csv or .json): `image` {name, dir, filter, start_utc, exp, hfr, stars, rms, rms_ra, rms_dec, adu, ecc, focus, foc_temp, cam_temp, airmass}, `acq` {target, telescope, focal_length, camera, pixel_size}, `weather` {start_utc, temp, dew, hum, cloud, wind, sqm}.

`stage` of an `error` record can also be `log`: the file was hashed, but its log content could not be read.

## Rules

- **No footer = incomplete.** The importer skips incomplete files.
- **Snapshot.** Each complete file lists every file of the source that was not excluded. A file missing in a newer scan is marked as gone by the importer – never deleted.
- **Quick scan.** A file with unchanged size and `mtime_ns` keeps its `sha256`, `data_hash`, `meta` and `hashed_utc` from the previous complete scan.
- **Resume.** An interrupted scan leaves `…ahscan.partial`. The scanner reads its complete lines, keeps the `scan_id` and continues with the remaining files.
- **Version.** Readers must reject files with a higher `version` than they know.
