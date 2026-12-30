# AstroHactar 0.1 – Design-Spezifikation

Stand: 28.12.2026 · Grundlage: Gespräch vom 28.12.2026 und die Mockups unter `mockups/`.
Lizenz: MIT. Das Repo ist von Anfang an öffentlich.
Diese Spezifikation ersetzt die Stufen-Einteilung in `CLAUDE.md`. Nach Freigabe wird `CLAUDE.md` angepasst.

## 1. Zweck

1. **Speicherplatz gut nutzen.** AstroHactar findet jede überflüssige Kopie von Astrodaten auf allen Platten und hilft, sie sicher zu entfernen. Jede Kopie außerhalb des Archivs zählt als Verschwendung. Backup und Datenintegrität sind Sache des Nutzers.
2. **Überblick.** Was wurde wann, wie oft und womit aufgenommen: Katalog der Projekte, Session-Protokolle, Equipment-Datenbank.

Zielgruppe ist die Astro-Community. Nichts ist auf ein bestimmtes Archiv zugeschnitten: Pfade, Ordnerregeln, Filternamen, Kameras und Standorte stehen in der Konfiguration.

## 2. Umfang von 0.1

In 0.1 enthalten:

- Scanner, Scan-Datei `.ahscan`, Import in SQLite
- Ableitungen (Objekt, Filter, Bildtyp, Nacht) aus Header und Pfad, getrennt gespeichert
- Archiv als Wahrheitsquelle, Arbeitsbereiche, Frische-Prüfung
- Berichte: Speicher, Dubletten, Widersprüche, Objekte, Kalibrierung
- Projekte (Vorschlag und Bestätigung), Sessions mit NINA- und PHD2-Daten, Equipment-Datenbank
- HTML-Katalog mit vier Reitern: Projekte, Speicherplatz, Sessions, Equipment
- Pläne: `dedupe` (Quarantäne), `archive` (einsortieren), `fix-headers` (Filter aus Ordner), dazu `apply`, `undo` und `quarantine purge`
- Zweisprachig DE/EN, Windows/macOS/Linux, Docker amd64/arm64

Für später vorgesehen:

- **0.2:** Umbau in eine Zielstruktur und ein Namensschema (`plan restructure`). Das braucht erst die echten Daten.
- **Später:** Dienstbetrieb im Container mit regelmäßigem Scan (ohne automatische Ausführung), eine grafische Oberfläche, weitere Sprachen.

## 3. Feste Regeln

Sie gelten unverändert aus `CLAUDE.md` und sind technisch abgesichert:

1. **Der Scan liest nur.** Dateien werden nur zum Lesen geöffnet. Im Container ist die Quelle `:ro` eingebunden. Ein Test vergleicht den Verzeichnisbaum vor und nach dem Scan (Inhalt, Größe, mtime).
2. **Claude greift nie aufs NAS zu.** Entwickelt und getestet wird mit künstlichen Testdaten aus `tools/make_demo_archive.py`.
3. **Der Nutzer entscheidet.** Jede Änderung läuft über eine Plan-Datei. `apply` ist ohne `--execute` immer ein Trockenlauf.
4. **Bei Widerspruch zwischen Header und Ordner gilt beim Filter der Ordner als wahrscheinlich richtig.** Er wird nur als Vorschlag im Plan genutzt, nie automatisch.
5. **Nichts raten.** Unklare Werte bleiben `NULL` und bekommen einen Eintrag in `issues`.
6. **Private Daten gehören nicht ins Repo.** Datenbank, Konfiguration, Scan-Dateien, Pläne, Protokolle und Kataloge sind per `.gitignore` ausgeschlossen. Eingecheckt wird nur `config.example.toml`.

Hinzu kommen zwei neue Regeln:

7. **Die Kopie im Archiv wird nie entfernt.** Vor jedem Entfernen einer anderen Kopie wird die Archivkopie live neu gehasht.
8. **Kein Entfernen mit veraltetem Wissen.** `plan dedupe` lehnt ab, wenn der letzte vollständige Archiv-Scan älter als `max_scan_age_days` ist. Der Standard ist 30 Tage.

## 4. Architektur

```
Quelle ──scan──▶ .ahscan ──import──▶ SQLite ──reindex──▶ Ableitungen
                                       │
                                       ├──report / catalog──▶ Terminal · HTML
                                       └──plan──▶ .plan.toml ──apply──▶ Quelle (nur mit --execute)
                                                                └─undo
```

- **Scanner** (`scanner/`): kennt weder Datenbank noch Begriffslisten. Er liest Dateien, berechnet Hashes, Metadaten und Vorschaubilder und schreibt eine `.ahscan`-Datei. Er läuft dort, wo die Daten liegen: im Synology-Container oder am Rechner für externe Platten.
- **Import** (`store/`): liest `.ahscan` in SQLite ein. Die Datenbank liegt immer lokal, nie auf einer Netzwerkfreigabe. Der Import ist idempotent über `scan_id`.
- **Ableitungen** (`derive/`): reine Funktionen von Pfad und Header zu Werten und Issues. `reindex` berechnet alle Ableitungen neu, ohne neuen Scan. Nutzerentscheidungen (Projekte, Regeln, Equipment, Notizen) fasst er nie an.
- **CLI** (`cli/`): dünne Schicht. Ein späterer Dienst oder eine Oberfläche nutzt dieselben Funktionen.

### Projektstruktur

```
src/astrohactar/
  cli/  core/  scanner/parsers/  store/  derive/  reports/
  equipment/  sessions/  planner/  catalog/
  i18n/locales/{en,de}.toml  i18n/terms/{image_types,filters,objects}.toml
  data/objects.csv            # Messier, NGC/IC, Sharpless, LDN, Barnard, Abell, Arp, PK: Name, Alias, RA, Dec
  schema/ahscan-1.schema.json
tests/  tools/  docker/  docs/  .github/workflows/
config.example.toml  README.md  README.de.md  CHANGELOG.md  CONTRIBUTING.md  SECURITY.md  LICENSE
```

### Technik

- **Sprache:** Python ≥ 3.11
- **Terminal:** `typer` und `rich`
- **FITS:** `astropy`. Der Bilddaten-Hash ist SHA-256 über die rohen Datenbytes aller HDUs, ohne Header.
- **Canon-RAW:** `exifread` reicht für die Grundwerte (Model, DateTimeOriginal, ISO, ExposureTime). `exiftool` wird genutzt, wenn es vorhanden ist; im Container ist es enthalten und liefert zusätzlich Werte aus den Canon-MakerNotes, etwa die Sensortemperatur. Ob `exifread` bei 600Da-CR2 genügt, wird zu Beginn der Umsetzung mit Testdateien geprüft.
- **XISF:** eigener Parser für den XML-Kopf, ohne Abhängigkeit.
- **Vorschaubilder:** `numpy` und `Pillow` (Debayer, Auto-Stretch, JPEG ≤ 256 px).
- **Datenbank:** SQLite aus der Standardbibliothek, im WAL-Modus, mit Migrationen über `schema_meta`.
- **Verteilung:**
  - `pipx install astrohactar`
  - eigenständige Programmdateien je System (PyInstaller) in GitHub Releases
  - Docker-Image multi-arch auf GHCR

## 5. Konfiguration

TOML, Ort nach Plattform (`platformdirs`), mit `--config` überschreibbar.

```toml
[general]
language = "auto"                 # auto | en | de
database = "~/AstroHactar/archive.sqlite"
timezone = "auto"                 # Zeitzone des Standorts, z. B. "Europe/Berlin"; auto = Systemeinstellung
night_starts_at = "12:00"         # vor 12 Uhr Ortszeit = vorherige Nacht
session_gap_minutes = 90          # ohne NINA-Log: größere Lücke = neue Session

[[sources]]
name = "SYN-01"                   # steht auch auf dem Etikett
kind = "nas"                      # nas | local | external
path = "/data/src"

[archive]                         # Wahrheitsquelle
source = "SYN-01"
roots = ["N.I.N.A", "CanonAstroFotos_vor_2025"]
inbox = "N.I.N.A/_Eingang"
max_scan_age_days = 30

[[workspaces]]
name = "MBP-PixInsight"
path = "~/Astro/PixInsight"
stale_after_days = 90

[scan]
exclude = ["@eaDir", "#recycle", "#snapshot", ".DS_Store", "._*", ".astrohactar-quarantine"]

[[cameras]]
match = "Canon EOS 600D"
timezone = "Europe/Berlin"        # Kamerauhr = Ortszeit mit Sommerzeit

[image_types]                     # ergänzt die Bildtyp-Wörter (DE/EN)
dark = ["Dunkel"]

[filters]                         # ergänzt die Standardliste
"UV-IR" = ["UVIR", "UV/IR", "L"]

[objects.aliases]
"B33" = ["Horsehead Nebula", "Pferdekopfnebel"]

[path_rules]
patterns = ["{root}/{object}/{date}/{image_type}/{filter}/*", "{root}/{object}/{date}/{image_type}/*", "{root}/{date}/{image_type}/*"]

[keep]                            # nur bei Dubletten innerhalb des Archivs
prefer_not = ["*TMP*", "*Backup*", "*Kopie*", "*copy*"]

[sessions]
log_dirs = []                     # zusätzliche Log-Ordner für `logs import` (nur lesend)
rejected_dirs = ["rejected", "aussortiert", "bad", "schlecht", "verworfen", "discarded", "trash"]

[weak_frames]                     # jeweils im Vergleich zum Mittel der Nacht
hfr_factor = 1.3                  # HFR > 1,3 × Nachtmittel
stars_factor = 0.7                # weniger als 0,7 × Sterne im Mittel
min_stars = 0                     # feste Untergrenze, 0 = aus
max_rms_arcsec = 1.5

[previews]
dss_fallback = true               # sendet nur Objektkoordinaten an CDS hips2fits
```

Ein Arbeitsbereich ist zugleich eine Quelle mit der Rolle `workspace`. Quellen ohne Archiv- oder Arbeitsbereich-Rolle haben die Rolle `other`.

## 6. Scanner und Scan-Datei

### Ablauf

1. Verzeichnisse rekursiv durchlaufen. Ausschlüsse anwenden. Symlinks werden nicht verfolgt.
2. Für jede Datei Größe und mtime lesen. Ist eine Datei gegenüber dem letzten Scan derselben Quelle unverändert (gleicher relativer Pfad, gleiche Größe und mtime), werden Hash und Metadaten übernommen; `hashed_utc` behält dann das alte Datum. Den letzten Stand liest der Scanner aus der jüngsten vollständigen `.ahscan` im Ausgabeordner.
3. Sonst wird die Datei vollständig gelesen: SHA-256, bei FITS zusätzlich der Bilddaten-Hash, Metadaten bekannter Typen und bei Lights das Vorschaubild.
4. Erkannte Log-Dateien werden geparst und als eigene Zeilen geschrieben (siehe 10.2).

### Modi und Verhalten

- `scan SRC` ist der Schnell-Scan. `scan SRC --rehash` hasht alles neu. `--rehash-older 12m` hasht nur Dateien, deren Hash älter als 12 Monate ist.
- **Abbrechbar und fortsetzbar.** Die `.ahscan` wird laufend geschrieben, ein Zustand liegt daneben. Ein neuer Aufruf setzt fort; mit `--restart` beginnt er neu.
- **Fehler** (nicht lesbar, abgeschnittenes FITS) werden als `error`-Zeile protokolliert, dann geht der Scan weiter.
- **Fortschritt** mit Dateien, MB/s und Restzeit.
- **Plattengröße und freier Platz** werden mit erfasst.
- **Pfade:**
  - gespeichert relativ zur Quelle, mit `/`, so wie sie gefunden wurden;
  - zusätzlich ein Vergleichsschlüssel (NFC + casefold);
  - unter Windows mit langen Pfaden (`\\?\`).

### Format `.ahscan`

gzip-komprimierte JSON Lines, beschrieben in `docs/ahscan-format.md` und `schema/ahscan-1.schema.json`.

| Zeile | Inhalt |
|---|---|
| `header` | format, version, scan_id (UUID), scanner-Version, Quelle (name, kind), Gerät, OS, Modus, started_utc, volume_total, volume_free |
| `file` | path, size, mtime, sha256, hashed_utc, data_hash, kind, meta (FITS: alle HDUs mit Karten in Originalreihenfolge inkl. HISTORY/COMMENT; EXIF: alle Tags), preview (Base64-JPEG, optional) |
| `log` | path, parser (`nina_meta`, `nina_log`, `nina_af`, `phd2`), extrahierte Datensätze (nur Felder der Whitelist) |
| `error` | path, stage (stat · read · hash · header), message |
| `footer` | files, errors, finished_utc |

Ohne Footer gilt der Scan als unvollständig. Der Import überspringt ihn und zählt ihn nicht als frisch.

Jede Scan-Datei ist ein vollständiger Stand der Quelle. Fehlt eine Datei im neuen Scan, wird sie als `present = 0` geführt und nicht gelöscht. Weil Scan-Dateien private Pfade und eventuell Koordinaten enthalten, warnt der Scanner davor, sie öffentlich zu teilen.

## 7. Datenbank

Tabellen wie im Mockup `01-architektur.html`. Rohdaten:

- `sources` (name, kind, role, archive_roots, label)
- `scans` (UUID, Quelle, Version, Gerät, started/finished_utc, mode, complete, Zähler, Volume)
- `files` (Quelle, rel_path, rel_path_key, name, ext, size, mtime_utc, sha256, hashed_utc, data_hash, kind, in_archive, first/last_seen_scan, present)
- `raw_metadata` (vollständige Header und EXIF als JSON, mit Extraktor-Version)
- `scan_errors`

Abgeleitet, von `reindex` neu berechnet:

- `frames`: Spalten `h_*` aus dem Header, Aufnahmezeit UTC und lokal mit `obs_time_source`, dazu `night`
- `path_info`: Spalten `p_*` aus dem Pfad plus `p_stage` (raw | master | intermediate | processed)
- `issues`: source_id, file_id (leer bei nicht lesbaren Dateien und Arbeitsbereichen), rel_path, code, field, header_value, path_value
- `nights`, `sessions` (night, site_id, setup_id, start/end_utc, origin nina_log | gap), `session_targets`, `log_files` (sha256, parser, Zeitraum)
- `frame_metrics`, `session_events`, `autofocus_runs`
- `previews`
- `file_class`: storage_group (archive | reclaimable | not_archived | workspace), category, ref_file_id (die behaltene Archivdatei)

Nutzerentscheidungen, von `reindex` nie verändert:

- `projects`: key, display_name, status NULL | active | archived, confirmed, notes
- `project_rules`: object | setup | path_glob | date_range | exclude
- `equipment`, `equipment_match`, `setups`, `setup_parts`
- `sites`: Koordinaten nur lokal, timezone
- `session_notes`
- `plans`, `plan_actions`, `action_log`

`schema_meta` führt die Schemaversion.

Issue-Codes: `filter_mismatch`, `object_mismatch`, `image_type_mismatch`, `missing_object`, `ambiguous_time`, `unreadable`, `truncated_fits`, `header_changed_copy`, `unmatched_equipment`, `unknown_site`, `missing_flats`, `stale_workspace`.

## 8. Ableitungen

- **Header-Werte und Pfadwerte** stehen in getrennten Spalten. Der „wirksame“ Wert entsteht nur in Berichten: übereinstimmend oder als Issue.
- **Normalisierung:**
  - Objekt: „M 42“, „M42“ und „M42 Snapshot“ → `M42`, plus Zusatz „Snapshot“;
  - Aliasse aus `data/objects.csv` und der Konfiguration;
  - Bildtyp aus den Begriffslisten DE/EN („Dunkelbilder“ = dark, „FLATS“ = flat);
  - Filter über die Synonyme.
- **Zeit:**
  - FITS `DATE-OBS` gilt als UTC, `DATE-LOC` als lokal.
  - Bei Canon gilt die Kamerauhr in der Zeitzone aus `[[cameras]]`.
  - Die doppelte Stunde der Herbst-Zeitumstellung ergibt `ambiguous_time` und bleibt ohne UTC-Wert.
- **Nacht:** das Datum des Abends. Lokalzeit vor `night_starts_at` zählt zum Vortag.
- **Stufe** über Pfad und Name: `Master-*` = master; `calibrated/`, `registered/`, `debayered/`, `_WBPP/` = intermediate; Endbilder (TIFF, JPG, XISF im Projektordner, nicht unter LIGHT) = processed.

## 9. Archiv, Kopien und Speicherbericht

Jede Datei gehört zu genau einer Gruppe:

| Gruppe | Bedingung |
|---|---|
| **Im Archiv** | liegt unter `archive.roots` der Archivquelle; bei Dubletten innerhalb des Archivs ist es die behaltene Kopie |
| **Kopie · einsparbar** | gleicher SHA-256 wie eine Datei *im Archiv*, liegt aber außerhalb oder doppelt im Archiv |
| **Noch nicht im Archiv** | kein Gegenstück im Archiv, liegt nicht in einem Arbeitsbereich |
| **Arbeitsbereich** | liegt in einem `[[workspaces]]`-Pfad; nie einsparbar |

**Kategorien des Einsparpotenzials:**

| Kategorie | Bedeutung | Einstufung |
|---|---|---|
| `dup_same` | exakte Kopie auf derselben Platte | sicher |
| `dup_cross` | exakte Kopie auf einer anderen Platte | sicher |
| `dup_header` | gleiche Bilddaten, anderer Header | prüfen |
| `intermediate` | Zwischenstand, neu erzeugbar | prüfen |
| `superseded` | Einzel-Darks/Bias, zu denen ein passendes Master existiert | prüfen |

**Welche Kopie bleibt:** immer die im Archiv. Liegt eine Datei mehrfach im Archiv, entscheidet `keep.prefer_not`, danach der kürzere Pfad, danach der ältere `first_seen`. Das Ergebnis ist ein Vorschlag im Plan.

**Weitere Regeln:**

- **Mehrere Kopien außerhalb des Archivs ohne Archivkopie** gelten zusammen als „noch nicht im Archiv“. Sie werden erst einsparbar, wenn `plan archive` eine davon einsortiert hat und ein neuer Scan das bestätigt.
- **Schwache Frames** werden nur angezeigt und nicht ins Einsparpotenzial gezählt.
- **Die Gruppe „einsparbar“** enthält alle Kategorien, auch Zwischenstände und Einzel-Darks/Bias im Archiv.
- **Objektbericht:** Gezählt werden Lights der Stufe raw, jede Aufnahme einmal (gleicher Bilddaten-Hash). Canon-RAWs ohne Bildtyp zählen nicht als Lights.
- **Frische:** Jede Quelle zeigt das Datum ihres letzten vollständigen Scans. Einsparbar heißt „sicher“ nur, wenn der Archiv-Scan frisch ist; sonst „Archiv-Scan veraltet“.
- **Arbeitsbereiche** ohne Änderung seit `stale_after_days` ergeben `stale_workspace`, als Hinweis, nicht als Plan.

Pro Platte zeigt der Bericht:

- Volume, Astrodaten, frei, einsparbar, „noch nicht im Archiv“ und frei nach Bereinigung;
- für das Archiv zusätzlich, ob der Bestand außerhalb in den freien Platz passt.

## 10. Sessions

### 10.1 Bildung

Drei Ebenen, damit eine Nacht mehrere Sessions und ein Log mehrere Sessions enthalten kann:

| Ebene | Bedeutung | Gebildet aus |
|---|---|---|
| **Nacht** | Datum des Abends (`night_starts_at`) | Aufnahmezeit |
| **Session** | ein zusammenhängender Aufnahmeblock an einem Standort mit einem Setup | Sequenzstart/-ende im NINA-Log; ohne Log: Lücke von mehr als `session_gap_minutes` (Standard 90) zwischen Lights, Wechsel von Setup oder Standort |
| **Ziel** | ein angefahrenes Objekt innerhalb einer Session | Objekt der Lights, Slew/Plate-Solve-Ereignisse |

- Eine Nacht kann mehrere Sessions haben, etwa Abendblock und Morgenblock oder zwei Setups parallel.
- Eine Session kann über Mitternacht gehen und hat mehrere Ziele.
- **Logs werden nach Zeit verteilt, nicht nach Datei.** Ein NINA- oder PHD2-Log kann mehrere Sessions und sogar mehrere Nächte enthalten, wenn NINA durchlief. Jedes Ereignis wird über seinen Zeitstempel der passenden Session zugeordnet.
- Liegt dasselbe Log in mehreren Nachtordnern oder als Kopie, wird es über den Hash nur einmal ausgewertet.
- Ereignisse außerhalb jeder Session (etwa Kalibrierung vor dem ersten Light) gehören zur nächstfolgenden Session derselben Nacht.
- Das Protokoll gibt es je Nacht mit allen Sessions und je einzelner Session.
- **Späte Flats:** Flats nach `night_starts_at` (12 Uhr) mit gleichem Filter und gleicher Kamera wie die Lights der Vornacht gehören zur Vornacht. Sie werden als `late_flats` zur Prüfung vorgelegt.
- **Versuchsnächte:** Nächte, in denen nur Plate-Solve, Zentrieren oder Einnorden lief, aber kein Light gespeichert wurde, erscheinen als Versuch.
- **Standort:** Er kommt aus SITELAT/SITELONG, abgeglichen mit `sites` innerhalb von `radius_km`. Ohne Treffer bleibt er leer (`unknown_site`).
- **Kalibrierabgleich:** passende Flats und Darks zu den Lights der Nacht (Setup, Filter, Gain/ISO, Belichtung, Temperatur ±2 °C, Binning).
- **Berechnete Werte** (mit `astropy`, falls ein Standort bekannt ist): astronomische Dämmerung, Mondbeleuchtung und Objekthöhe über die Nacht.

### 10.2 NINA- und PHD2-Daten

Logs werden überall in den gescannten Quellen erkannt, dazu in den Ordnern aus `[sessions] log_dirs` (`logs import`). Ausgewertet wird nach Zeit, nicht nach Ablageort. Dasselbe Log wird über den Hash nur einmal gespeichert; von mehreren Ständen eines wachsenden Logs gilt der längste.

| Parser | Datei | Übernommen |
|---|---|---|
| `nina_meta` | `ImageMetaData.{csv,json}`, `AcquisitionDetails.{csv,json}` (Session-Metadata-Plugin) | je Frame: Dateiname, HFR, Sterne, ADU-Median, Guiding-RMS; je Session: Teleskop, Kamera, Filterliste |
| `nina_log` | `*.log` aus dem NINA-Log-Ordner | jedes gespeicherte Bild (Zeit, Typ, Filter, Belichtung, Dateiname, HFR, Sterne), Sequenzstart und -ende, Autofokus mit Kurvenpunkten, Meridian-Flip, Plate-Solve, Filterwechsel, Warnungen und Fehler |
| `nina_af` | AutoFocus-`*.json` | reserviert, in 0.1 nicht umgesetzt: Autofokus kommt aus dem NINA-Log |
| `phd2` | `PHD2_GuideLog_*.txt` | Kalibrierung, RMS RA/Dec je Frame-Zeitfenster, Dithers, „Star lost“, Guide-Kamera und Belichtung |

- **Whitelist:** Aus Logs werden nur festgelegte Felder übernommen. Pfade, Benutzernamen, Rechnernamen und Koordinaten werden verworfen. Einzige Ausnahme: Dateiname eines gespeicherten Bildes und höchstens vier Ordner unterhalb des Bildordners, ohne Laufwerk und ohne Benutzerordner. Sie werden für die Vollständigkeitsprüfung gebraucht.
- **Übersetzbar:** Ereignisse werden als `code` + `params` gespeichert und sind damit übersetzbar; der Originaltext wird nicht gespeichert.
- **Zeitzone:** NINA- und PHD2-Logs stehen in Ortszeit des Aufnahmerechners. Umgerechnet wird über die Zeitzone des Standorts. Fehlt sie, bleibt die Zeit lokal und wird markiert.
- **Zuordnung:** Frames erhalten Metriken über den Dateinamen. PHD2-Werte werden über das Zeitfenster des Frames zugeordnet.
- **Schwache Frames** nach `[weak_frames]`.
- Einen „vom Log bestätigten“ Filter gibt es nicht: Das NINA-Log nennt denselben Filter, den NINA in den Header geschrieben hat, und kann den Ordner daher nicht bestätigen.

### 10.4 Vollständigkeit

Das NINA-Log ist die Soll-Liste: Jedes dort gespeicherte Light und Flat wird mit den Dateien in der Datenbank verglichen, zuerst über Zeit und Belichtung (±5 s), dann über den Dateinamen.

| Status | Bedeutung | Anzeige |
|---|---|---|
| `ok` | liegt im Archiv | grün |
| `renamed` | im Archiv, aber unter anderem Namen | grün |
| `outside` | nur außerhalb des Archivs, wird per `plan archive` einsortiert | gelb |
| `rejected` | liegt in einem Ordner aus `rejected_dirs` | grau |
| `accepted` | per `session accept-missing` als bewusst gelöscht bestätigt | grau |
| `probably_rejected` | fehlt, laut Log aber schwach (`[weak_frames]`) | grau, keine Warnung |
| `missing` | fehlt, laut Log gute Qualität | rot, zur Prüfung |

`session accept-missing NIGHT` bestätigt alle fehlenden Lights einer Nacht, `--frame N` ein einzelnes, `--undo` nimmt es zurück. Die Entscheidung bleibt bei jedem Reindex erhalten.

### 10.3 Protokoll

Ausgabe als HTML, Markdown oder PDF über den Druckdialog des Browsers; ein PDF-Modul ist dafür nicht nötig. Inhalt wie im Mockup `06-sessions.html`:

- gefundene Quellen und Kennzahlen;
- Grafik mit Höhe, Aufnahmen, HFR und Sternen, Guiding, Temperatur und Fokus;
- Ziele, Punkte zur Prüfung, Ablauf und Autofokus-Läufe;
- Guiding, Equipment und Notiz.

Nächte ohne Logs zeigen nur, was in Header und EXIF steht.

## 11. Projekte und Katalog

### Projekte

- Ein Projekt ist ein eigenes Vorhaben. Es kann mehrere Objekte umfassen (Mosaik) oder nur einen Teil der Daten eines Objekts.
- **Vorschlag:** je normalisiertem Objekt und Setup ein Projekt, mit `confirmed = 0`.
- **Bestätigen und anpassen:**
  - `project confirm`, `project merge`, `project split` und `project rule add`;
  - Regeltypen `object | setup | path_glob | date_range | exclude`.
- **Status:** `active` (weiterführen), `archived` oder leer.
- Die **Objektansicht** fasst alle Projekte eines Objekts zusammen.

### Katalog

`astrohactar catalog --out catalog.html` erzeugt eine einzelne HTML-Datei mit eingebettetem CSS, JS, Daten und Vorschaubildern. Sie funktioniert offline, ist DE/EN umschaltbar und hat vier Reiter wie in den Mockups. Die Datei ist privat (Pfade).

### Vorschaubilder

Rangfolge der Quellen:

1. eigenes Endbild im Projektordner (JPG, PNG, TIFF, XISF);
2. sonst ein Light, debayert und automatisch gestreckt;
3. sonst DSS2 über CDS hips2fits beim Katalogbau, wenn `dss_fallback` an ist.

DSS2-Bilder werden in `previews` zwischengespeichert. An CDS gehen nur RA, Dec und Bildfeld des Objekts, nie Standort oder Pfade. Die Objektkoordinaten kommen aus `OBJCTRA`/`OBJCTDEC` oder `RA`/`DEC` des Headers, sonst aus `data/objects.csv`. Ohne Koordinaten gibt es kein DSS-Bild.

## 12. Equipment

- Geräte der Arten camera, optics, corrector, filter, mount und site, mit Specs als JSON.
- **Zuordnung** über `equipment_match` (INSTRUME, TELESCOP, FOCALLEN, FILTER, EXIF Model oder Pfad, mit Mustern). Ohne Treffer bleibt der Wert leer und erscheint unter „Nicht zugeordnet“ (`equipment unmatched`, `equipment add`).
- **Setups** aus mehreren Geräten. Bildmaßstab und Bildfeld werden berechnet.
- Nutzungsstatistik je Gerät und Setup.
- `equipment export` / `import` als `equipment.toml` zum Teilen. Standorte werden nur mit Namen exportiert.

## 13. Pläne und Ausführung

### Planarten

| Plan | Aktionen |
|---|---|
| `plan dedupe [--only certain] [--source X]` | `quarantine` für einsparbare Kopien |
| `plan archive [--source X]` | `copy_verify_remove` von „noch nicht im Archiv“ in den Eingangsordner des Archivs, Ordnerstruktur ab der Quelle bleibt erhalten |
| `plan fix-headers` | `fix_header` bei `filter_mismatch`: FILTER = Ordnerwert, alter Wert als `HISTORY`; nur FITS, nie Canon-RAW |

### Plan-Datei

`.plan.toml`, lesbar und bearbeitbar. Eine gelöschte Zeile bedeutet, dass die Datei bleibt, wo sie ist.

```toml
[plan]
id = "dedupe-2026-12-29-1"
created_utc = "2026-12-29T21:40:00Z"
archive_scan = "7f3c…e21a"

[[action]]
op = "quarantine"
source = "SYN-01"
path = "N.I.N.A/NewSetUp-TMP/M 97/2026-01-21/LIGHT/UV-IR/M97_0042.fit"
sha256 = "9b1e…"
keep = { source = "SYN-01", path = "N.I.N.A/M 97/2026-01-21/LIGHT/UV-IR/M97_0042.fit" }
```

### Ausführung (`apply PLAN [--execute]`)

**Vor jeder Aktion** wird geprüft:

- Die Datei ist vorhanden, und ihr Hash entspricht dem Plan.
- Das Ziel existiert noch nicht; es wird nie überschrieben.
- Bei `quarantine`: Die Archivkopie ist vorhanden und wird jetzt neu gehasht, und der Hash passt.

Schlägt eine Prüfung fehl, wird die Aktion übersprungen und mit Grund protokolliert.

**Aktionen:**

- **Quarantäne:** Verschieben nach `<Quelle>/.astrohactar-quarantine/<plan-id>/<rel_path>` auf derselben Platte.
- **Zwischen Platten:** kopieren, Hash prüfen, dann das Original entfernen.
- **Headerkorrektur:** Der Header wird in eine neue Datei geschrieben; Bilddaten-Hash und neuer Header werden geprüft, dann wird die alte Datei atomar ersetzt. Das Original wandert vorher in die Quarantäne, damit `undo` es wiederherstellen kann.

**Protokoll und Rücknahme:**

- Jede Aktion landet in `action_log` und zusätzlich als JSON-Lines-Datei neben dem Plan.
- `undo PLAN` macht ausgeführte Aktionen in umgekehrter Reihenfolge rückgängig.
- `quarantine purge PLAN` löscht die Quarantäne erst nach ausdrücklicher Bestätigung.

**Sicherheitsnetze:**

- Vor dem ersten echten Lauf auf einer NAS-Quelle erscheint ein Hinweis auf den Synology-Snapshot, der bestätigt werden muss. Externe Platten deckt er nicht ab.
- Der Scanner-Container ist `:ro` eingebunden. Für `apply` wird die Quelle bewusst getrennt mit Schreibrecht eingebunden (`compose.synology.yml` enthält beide Varianten).

## 14. Befehle

```
scan SRC [--rehash | --rehash-older 12m] [--restart] [--out DIR]
import FILE…              reindex
report storage | duplicates [--by folder] | conflicts [--code X] | objects | calibration
project list | show | confirm | merge | split | rule add | status
logs import [DIR…]
session list | show NIGHT | note NIGHT "…" | accept-missing NIGHT [--frame N] [--undo]
session export NIGHT [--format html|md] [--out FILE] [--force]
equipment list | unmatched | add | match | export | import
catalog --out FILE
plan dedupe | archive | fix-headers     apply PLAN [--execute]     undo PLAN     quarantine purge PLAN
config init | check       sources list
```

Alle Befehle haben `--lang` und `--json` für Maschinenausgabe.

## 15. Zweisprachigkeit

- Alle Texte stehen in `i18n/locales/*.toml`, Schlüssel auf Englisch. Die Sprache folgt der Systemeinstellung, sonst gilt `general.language`, sonst Englisch.
- Ein Test prüft, dass alle Schlüssel in allen Sprachen vorhanden sind und die Platzhalter übereinstimmen.
- Begriffslisten (Bildtypen, Filter, Objektnamen) sind erweiterbar, auch über die Konfiguration.
- `README.md` (EN) und `README.de.md` (DE) verlinken sich gegenseitig. Der Katalog ist im Browser umschaltbar.

## 16. Plattformen und Verteilung

- **CI:** GitHub Actions mit Tests auf ubuntu, macos und windows unter Python 3.11 und 3.13; dazu ein Docker-Build und ein Startcheck (`docker run astrohactar --version`).
- **Releases:** Programmdateien je System, pipx-Paket auf PyPI und ein Image auf GHCR für amd64 und arm64.
- **Plattformbesonderheiten:**
  - Unicode NFC/NFD;
  - Groß- und Kleinschreibung;
  - lange Pfade und reservierte Namen unter Windows;
  - wechselnde Laufwerksbuchstaben, weil Pfade relativ zur Quelle gespeichert werden;
  - macOS-Metadaten (`._*`).

## 17. Tests und Testdaten

- `tools/make_demo_archive.py` erzeugt künstliche Daten:
  - FITS (Lights, Darks, Flats, Bias, Master), CR2-ähnliche Dateien mit EXIF und XISF;
  - Dubletten auf derselben und auf anderen Platten, Kopien mit geändertem Header;
  - falsche Filter, fehlende Objekte und die doppelte Stunde der Zeitumstellung;
  - defekte und abgeschnittene Dateien, Umlaute;
  - NINA- und PHD2-Logs.
- Dasselbe Demo-Archiv liefert die Screenshots fürs README.
- **Kerntests:**
  - Der Scan verändert nichts (Baumvergleich);
  - Fortsetzen nach Abbruch funktioniert;
  - der Import ist idempotent;
  - `reindex` lässt Nutzerentscheidungen unverändert;
  - Kopiegruppen und Behalte-Regel stimmen;
  - die Frische-Sperre greift;
  - `apply` überschreibt nie und überspringt geänderte Dateien;
  - `undo` stellt den Ausgangszustand her;
  - eine Headerkorrektur schreibt `HISTORY` und erhält den Bilddaten-Hash;
  - Canon-RAWs bleiben byte-gleich;
  - die Übersetzungen sind vollständig;
  - die Log-Whitelist lässt keine Pfade oder Koordinaten durch.

## 18. Fertig, wenn

- Der Testlauf mit dem Demo-Archiv deckt alle Fälle aus 17 korrekt ab.
- Die Tests laufen grün auf macOS, Linux und Windows, und der Container startet.
- Ein echter kleiner Ordner wurde vom Nutzer erfolgreich gescannt, importiert und als Katalog angesehen.
- Ein `plan dedupe` lief am echten kleinen Ordner im Trockenlauf und danach mit `--execute` und `undo` fehlerfrei.
- README in beiden Sprachen enthält Screenshots und Installation für Windows, macOS, Linux und Docker/Synology.

## 19. Offen

- Zielstruktur und Namensschema (0.2)
- Welche Projekte weitergeführt werden: Das legt der Nutzer im Katalog fest, es ist keine Entwicklungsfrage.
- Ob die Standardwerte für schwache Frames passen: Das wird an echten Nächten geprüft.
