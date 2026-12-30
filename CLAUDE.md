# AstroHactar

AstroHactar erfasst ein über Jahre gewachsenes Astrofoto-Archiv in einer Datenbank, findet Dubletten und Widersprüche und erzeugt daraus später prüfbare Pläne zum Verschieben, Umbenennen und Korrigieren.

## Form des Programms

- Eigenständiges Python-Programm für macOS, Linux und Windows. Es soll über GitHub auch für andere nutzbar sein.
- Dasselbe Programm gibt es zusätzlich als Docker-Container, etwa für die Synology. Ein Code, zwei Verpackungen, ein NAS ist nie Voraussetzung.
- Bedienung zuerst über das Terminal. Die Kernlogik davon trennen, damit später ein Dienst oder eine Oberfläche dazukommen kann.
- Nichts fest auf ein bestimmtes Archiv zuschneiden: Pfade, Ordnerregeln, Filternamen, Kameras und Namensschema gehören in die Konfiguration.
- Betriebssysteme beachten: Pfadschreibweise, Umlaute in Dateinamen (Unicode-Normalisierung), Groß- und Kleinschreibung, lange Pfade unter Windows, wechselnde Laufwerksbuchstaben. In der Datenbank Pfade relativ zur Quelle speichern.
- Im Container die Quellen für den Scan nur lesend einbinden.
- README mit Installation für alle drei Systeme und für Docker.

### Zweisprachig: Deutsch und Englisch

- Zielgruppe ist die Astro-Community. Programmausgaben, Hilfe, Fehlermeldungen, Berichte und README gibt es von Anfang an in beiden Sprachen.
- Texte liegen in Übersetzungsdateien, nicht im Code. Weitere Sprachen sollen sich ohne Codeänderung ergänzen lassen.
- Sprache nach Systemeinstellung wählen, in der Konfiguration umstellbar, sonst Englisch.
- Code, Kommentare, Befehle, Konfigurationsschlüssel, Datenbankfelder und Plan-Format einheitlich auf Englisch. So bleiben Datenbank und Pläne unabhängig von der gewählten Sprache.
- Ordner- und Dateinamen in beiden Sprachen erkennen, zum Beispiel „Dunkelbilder“ und „Darks“. Die Begriffslisten sind erweiterbar.
- `README.md` auf Englisch, `README.de.md` auf Deutsch, gegenseitig verlinkt.
- Ein Test prüft, dass in keiner Sprache Texte fehlen.

Die folgende Ausgangslage beschreibt das erste echte Archiv, an dem AstroHactar erprobt wird.

## Ausgangslage

- Mehrere Terabyte Astrodaten, inzwischen weitgehend auf einer Synology, dazu ältere Bestände auf verschiedenen Festplatten.
- Dubletten sind überwiegend echte Kopien: gleiche Dateien in verschiedenen Ordnern.
- Dateitypen gemischt: FITS (aufgenommen mit NINA) und Canon-RAWs (600Da).
- Ordnernamen sind gewachsen, es gibt kein einheitliches Muster.
- Bei manchen FITS war in NINA der falsche Filter eingestellt. Header und Dateiname sind dann falsch, die Datei liegt aber im richtigen Ordner.
- In den Projekten liegen Kalibrierdateien. Manche sind überflüssig, andere werden noch gebraucht.
- Manche Projekte werden weitergeführt, andere nur archiviert.

## Feste Regeln

1. **Der Scan liest nur.** Er verändert, verschiebt und löscht nichts in den Quellen.
2. **Kein direkter Zugriff von Claude auf das NAS.** Der Benutzer startet die Skripte selbst. Claude arbeitet mit der Datenbank. Entwickelt und getestet wird mit künstlichen Testdaten.
3. **Der Benutzer entscheidet.** Änderungen laufen immer über einen Plan, den er vorher prüft.
4. **Bei Widerspruch zwischen Header und Ordner gilt beim Filter der Ordner als wahrscheinlich richtig.** Trotzdem nie automatisch korrigieren, sondern zur Prüfung vorlegen.
5. **Nichts raten.** Unklare Werte bleiben leer und werden markiert.
6. **Datenbank, Konfiguration, Pläne und Protokolle gehören nicht ins GitHub-Repo.** Sie enthalten private Pfade, und FITS-Header können Standortkoordinaten enthalten. Per `.gitignore` ausschließen, nur eine Beispielkonfiguration einchecken.

## Umfang und Spezifikation

Maßgeblich ist `docs/superpowers/specs/2026-12-28-astrohactar-design.md`. Sie ersetzt die frühere Einteilung in drei Stufen.

- **0.1 (jetzt):** Scanner mit `.ahscan`-Datei, Import, Ableitungen, Archiv als Wahrheitsquelle, Speicherbericht, Dubletten, Widersprüche, Kalibrierung, Projekte, Sessions mit NINA- und PHD2-Daten, Equipment, HTML-Katalog, Pläne (`dedupe`, `archive`, `fix-headers`) mit `apply`, `undo` und Quarantäne.
- **0.2:** Zielstruktur und Namensschema (`plan restructure`), auf Basis der echten Daten.
- **Später:** Dienstbetrieb im Container mit regelmäßigem Scan, ohne Ausführung ohne Freigabe.

### Zweck

- Hauptzweck ist Speicherplatz: Jede Kopie außerhalb des Archivs zählt als Verschwendung. Backup und Datenintegrität sind Sache des Nutzers.
- Zweiter Zweck ist der Überblick: was wann, wie oft und womit aufgenommen wurde.

### Archiv als Wahrheitsquelle

- In der Konfiguration ist genau ein Archiv benannt (Quelle + Ordner). Jedes Original liegt dort genau einmal.
- **Die Kopie im Archiv wird nie entfernt.** Vor jedem Entfernen einer anderen Kopie wird sie live neu gehasht.
- Außerhalb des Archivs ist eine Datei entweder „Kopie, einsparbar“ oder „noch nicht im Archiv“. Letztere werden per Plan einsortiert, nicht gelöscht.
- Benannte Arbeitsbereiche zählen nie als einsparbar.
- Jeder Scan und jeder Hash hat einen Zeitstempel. `plan dedupe` lehnt ab, wenn der Archiv-Scan älter als `max_scan_age_days` (Standard 30) ist.

### Regeln für Pläne

- `apply` ist standardmäßig ein Trockenlauf, echt nur mit `--execute`.
- Vor jeder Aktion prüfen, ob die Datei noch dem Stand in der Datenbank entspricht. Nie eine vorhandene Datei überschreiben.
- Zwischen Laufwerken: kopieren, Hash prüfen, erst dann das Original entfernen.
- Kopien zuerst in die Quarantäne auf derselben Platte.
- Jede Aktion protokollieren, `undo` macht sie rückgängig.
- Bei Headerkorrekturen den alten Wert als `HISTORY` festhalten.
- Canon-RAWs nur verschieben oder umbenennen, nie ihren Inhalt ändern.
- Vor dem ersten echten Lauf an einen Synology-Snapshot erinnern. Externe Platten sind davon nicht abgedeckt.

### Sessions

Nacht › Session › Ziel. Eine Nacht kann mehrere Sessions haben, ein NINA- oder PHD2-Log kann mehrere Sessions und Nächte enthalten. Log-Ereignisse werden über ihre Zeit zugeordnet, nicht über die Datei. Aus Logs werden nur festgelegte Felder übernommen, keine Pfade, Benutzernamen oder Koordinaten.

### Arbeitsweise

- Vor jeder sichtbaren Umsetzung zeigt Claude lokale HTML-Mockups (`mockups/`, nicht im Repo, weil sie echte Ordnernamen enthalten).
- Lizenz MIT, das Repo ist öffentlich. Nichts Privates einchecken.

## Technik

Python ≥ 3.11, `astropy`, `typer` + `rich`, SQLite (WAL), `exifread` für Canon-RAWs, `exiftool` optional (im Container enthalten), `numpy` + `Pillow` für Vorschaubilder, pytest. Verteilung über pipx, eigenständige Programmdateien und Docker (amd64 + arm64).

## Stand

Spezifikation freigegeben am 30.12.2026. Die Umsetzung folgt den Plänen unter `docs/superpowers/plans/`. Fertig: Plan 1 (Scanner, Import), Plan 2 (Ableitungen, Archivlogik, Berichte) und Plan 3 (Sessions mit NINA- und PHD2-Daten, Vollständigkeitsprüfung, Protokoll-Export). Nächster: Plan 4 (Projekte, Equipment, Katalog).

Offen: Zielstruktur und Namensschema (0.2).
