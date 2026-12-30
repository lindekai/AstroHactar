# Collecting N.I.N.A. and PHD2 logs

**English** · [Deutsch](collect-logs.de.md)

AstroHactar builds the session protocol from the FITS headers and, if available, from the logs of the capture computer: the N.I.N.A. log (every saved image with HFR and stars, autofocus, meridian flip, errors), the PHD2 guide log (guiding RMS, dithers, lost stars) and the CSV files of the *Session Metadata* plugin. With the N.I.N.A. log it can also check whether every light of a night is in the archive.

N.I.N.A. and PHD2 keep their logs on the capture computer. The script [`contrib/windows/collect-logs.cmd`](../contrib/windows/collect-logs.cmd) copies them to a folder that AstroHactar reads.

## Where the logs are

| Program | Default folder | Files |
|---|---|---|
| N.I.N.A. | `%LOCALAPPDATA%\NINA\Logs` | `*.log` |
| PHD2 | `%USERPROFILE%\Documents\PHD2` | `PHD2_GuideLog_*.txt` |
| Session Metadata plugin | next to the lights | `ImageMetaData.csv`, `AcquisitionDetails.csv`, `WeatherData.csv` |

PHD2 lets you change its log folder. Check the folder in the PHD2 log settings and adjust `PHD2_LOGS` in the script if needed. Debug logs are not copied: they are large and not needed.

## Set up the script

1. Copy `collect-logs.cmd` to the capture computer, e.g. to `Documents\AstroHactar`.
2. Open it in an editor and set `TARGET`, e.g. a folder on your NAS inside a source that you scan.
3. Run it once by double-click and check that the files arrive.

The script only copies. Logs are never changed or deleted, and unchanged files are skipped, so it can run as often as you like.

## Option A: at the end of every sequence

In the N.I.N.A. Advanced Sequencer, add the instruction **External Script** (category *Utility*) to the end area of your sequence and select `collect-logs.cmd`. The logs are then copied right after the night.

N.I.N.A. is still writing its log at this moment. It is copied in the state of the sequence end, and the rest follows on the next run. AstroHactar keeps the longest copy of each log.

## Option B: once a day

Windows **Task Scheduler** → *Create Basic Task* → *Daily*, e.g. at 12:00 → *Start a program* → `collect-logs.cmd`. This also covers nights in which the sequence was aborted before its end. Options A and B work well together.

## Reading the logs into AstroHactar

- If `TARGET` lies inside a scanned source, the next `astrohactar scan` finds the logs by itself; then run `astrohactar import` and `astrohactar reindex`.
- Otherwise, list the folders in the configuration and run `astrohactar logs import` on a computer that can read them:

```toml
[sessions]
log_dirs = ["//NAS-01/Astro/N.I.N.A/_Logs"]
```

## Privacy

Logs contain your user name, folder names and sometimes the site coordinates. AstroHactar takes over only fixed fields: times, image file names with at most four folders below the image folder, filter, exposure, HFR, stars, guiding values and event codes. User names, profile names, other paths and coordinates are dropped. Do not share the copied logs or an exported session protocol publicly without checking them.
