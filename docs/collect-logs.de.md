# N.I.N.A.- und PHD2-Logs einsammeln

[English](collect-logs.md) · **Deutsch**

AstroHactar baut das Session-Protokoll aus den FITS-Headern und, falls vorhanden, aus den Logs des Aufnahmerechners: dem N.I.N.A.-Log (jedes gespeicherte Bild mit HFR und Sternen, Autofokus, Meridian-Flip, Fehler), dem PHD2-GuideLog (Guiding-RMS, Dithers, verlorene Sterne) und den CSV-Dateien des Plugins *Session Metadata*. Mit dem N.I.N.A.-Log prüft es außerdem, ob alle Lights einer Nacht im Archiv liegen.

N.I.N.A. und PHD2 legen ihre Logs auf dem Aufnahmerechner ab. Das Skript [`contrib/windows/collect-logs.cmd`](../contrib/windows/collect-logs.cmd) kopiert sie in einen Ordner, den AstroHactar liest.

## Wo die Logs liegen

| Programm | Standardordner | Dateien |
|---|---|---|
| N.I.N.A. | `%LOCALAPPDATA%\NINA\Logs` | `*.log` |
| PHD2 | `%USERPROFILE%\Documents\PHD2` (Dokumente) | `PHD2_GuideLog_*.txt` |
| Plugin Session Metadata | neben den Lights | `ImageMetaData.csv`, `AcquisitionDetails.csv`, `WeatherData.csv` |

Den Log-Ordner von PHD2 kann man ändern. Bitte in den Log-Einstellungen von PHD2 nachsehen und `PHD2_LOGS` im Skript bei Bedarf anpassen. Debug-Logs werden nicht kopiert: Sie sind groß und werden nicht gebraucht.

## Skript einrichten

1. `collect-logs.cmd` auf den Aufnahmerechner kopieren, etwa nach `Dokumente\AstroHactar`.
2. In einem Editor öffnen und `TARGET` setzen, zum Beispiel einen Ordner auf dem NAS innerhalb einer Quelle, die gescannt wird.
3. Einmal per Doppelklick starten und prüfen, ob die Dateien ankommen.

Das Skript kopiert nur. Logs werden nie verändert oder gelöscht, unveränderte Dateien werden übersprungen. Es darf also beliebig oft laufen.

## Variante A: am Ende jeder Sequenz

Im Advanced Sequencer von N.I.N.A. im Endbereich der Sequenz die Anweisung **External Script** (Kategorie *Utility*) hinzufügen und `collect-logs.cmd` auswählen. Die Logs werden dann direkt nach der Nacht kopiert.

N.I.N.A. schreibt in diesem Moment noch in sein Log. Es wird im Stand des Sequenzendes kopiert, der Rest folgt beim nächsten Lauf. AstroHactar verwendet jeweils die längste Kopie eines Logs.

## Variante B: einmal am Tag

Windows-**Aufgabenplanung** → *Einfache Aufgabe erstellen* → *Täglich*, zum Beispiel um 12:00 → *Programm starten* → `collect-logs.cmd`. Das deckt auch Nächte ab, in denen die Sequenz vor ihrem Ende abgebrochen wurde. A und B ergänzen sich gut.

## Logs in AstroHactar einlesen

- Liegt `TARGET` in einer gescannten Quelle, findet der nächste `astrohactar scan` die Logs von selbst; danach `astrohactar import` und `astrohactar reindex`.
- Sonst die Ordner in der Konfiguration eintragen und `astrohactar logs import` auf einem Rechner ausführen, der sie lesen kann:

```toml
[sessions]
log_dirs = ["//NAS-01/Astro/N.I.N.A/_Logs"]
```

## Datenschutz

Logs enthalten den Benutzernamen, Ordnernamen und teils die Standortkoordinaten. AstroHactar übernimmt nur festgelegte Felder: Zeiten, Dateinamen der Bilder mit höchstens vier Ordnern unterhalb des Bildordners, Filter, Belichtung, HFR, Sterne, Guiding-Werte und Ereigniscodes. Benutzernamen, Profilnamen, andere Pfade und Koordinaten werden verworfen. Die kopierten Logs und ein exportiertes Session-Protokoll nicht ungeprüft öffentlich teilen.
