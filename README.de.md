# AstroHactar

[English](README.md) · **Deutsch**

> Jedes Bild einmal. Jede Nacht im Protokoll.

AstroHactar erfasst ein über Jahre gewachsenes Astrofoto-Archiv auf NAS und mehreren Platten. Es findet jede überflüssige Kopie, zeigt, wie viel Platz sich zurückgewinnen lässt, und baut einen Katalog deiner Projekte, Nächte und Geräte auf, mit Session-Protokollen aus FITS-Headern, N.I.N.A. und PHD2.

Der Scan liest nur. Jede Änderung läuft über eine Plan-Datei, die du vorher prüfst: standardmäßig als Trockenlauf, mit Quarantäne vor dem Löschen und vollständigem Rückgängigmachen.

**Stand:** in Entwicklung, Ziel ist 0.1. Siehe die [Design-Spezifikation](docs/superpowers/specs/2026-12-28-astrohactar-design.md).

Läuft unter Windows, macOS und Linux sowie im Docker-Container (z. B. Synology).

## Ausprobieren (Entwicklungsstand)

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

Das Demo-Archiv ist künstlich: ein paar kleine FITS-Dateien mit Kopien, einem falschen Filter im Header, einer defekten Datei, Canon-ähnlichen RAWs (eines in der doppelten Stunde der Zeitumstellung) und einem Arbeitsbereich. Das Format der Scan-Datei steht in [docs/ahscan-format.md](docs/ahscan-format.md) (englisch).

Lizenz: [MIT](LICENSE)
