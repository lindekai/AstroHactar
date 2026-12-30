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
| `log` | `path`, `parser`: nina_meta \| nina_log \| nina_af \| phd2, `records` (reserved for format version 1, written from AstroHactar 0.1 on) |
| `footer` | `files`, `errors`, `finished_utc` |

All times are UTC: `YYYY-MM-DDTHH:MM:SSZ`.

### `meta`

- FITS: `{"format": "fits", "hdus": [[[keyword, value, comment], …], …]}` – every card of every HDU in its original order, including `HISTORY`, `COMMENT` and blank cards.
- RAW and images: `{"format": "exif", "extractor": "exiftool" | "exifread <version>", "tags": {…}}`. File system tags (file name, folder, dates) are left out.
- XISF: `{"format": "xisf", "fits_keywords": [[name, value, comment], …], "properties": {id: value}}`.

A file whose metadata could not be read still gets a `file` record (size and hash are known) plus an `error` record with `stage` = `header`.

## Rules

- **No footer = incomplete.** The importer skips incomplete files.
- **Snapshot.** Each complete file lists every file of the source that was not excluded. A file missing in a newer scan is marked as gone by the importer – never deleted.
- **Quick scan.** A file with unchanged size and `mtime_ns` keeps its `sha256`, `data_hash`, `meta` and `hashed_utc` from the previous complete scan.
- **Resume.** An interrupted scan leaves `…ahscan.partial`. The scanner reads its complete lines, keeps the `scan_id` and continues with the remaining files.
- **Version.** Readers must reject files with a higher `version` than they know.
