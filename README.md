# Vogelhaus 🐦

Eine Kamera am Futterhaus, ein Raspberry Pi und diese Software: Sie erkennt automatisch, wenn ein Vogel im Bild ist, **bestimmt die Art**, speichert Foto und kurzen Videoclip und zeigt alles auf einer eigenen Webseite – mit Galerie, Artenliste, Tageszeit-Statistik und einer Liste einzelner Stammgäste, denen du Namen geben kannst.

Alles läuft **lokal auf dem Pi**, ohne Cloud-Konto und ohne Abo.

* **Beliebige IP-Kamera** per RTSP (Reolink, Tapo, Hikvision, Dahua, Foscam, selbstgebaute Pi-Kamera …) – siehe [docs/KAMERAS.md](docs/KAMERAS.md)
* **Zwei Modelle auf dem Pi:** YOLOX-nano findet den Vogel im Bild, BirdTrace FastViT-MA36 bestimmt die Art (eingeschränkt auf 94 mitteleuropäische Arten, deutsche Namen)
* **Webseite:** Übersicht, Galerie mit Filtern, Arten, Einzeltiere (Besuche, Hauptzeit), Live-Bild mit Rahmen um erkannte Vögel, Art von Hand korrigieren
* **Nachtpause** nach Sonnenstand (optional), Clips mit Vorlauf, automatisches Aufräumen alter Clips
* **Absicherung für den Betrieb am Internet:** Anmeldeseite, Kennwort-Hash, Sperre bei Fehlversuchen, Nur-Lesen-Zugang, Caddy-Vorlage – siehe [docs/INTERNET.md](docs/INTERNET.md)

## Schnellstart

```bash
git clone https://github.com/moestaverne77/vogelhaus.git
cd vogelhaus
./install.sh                              # Pakete, Python-Umgebung, Modelle, Dienste
nano config.json                          # Kamera eintragen
venv/bin/python -m vogelhaus.checkcam     # Kamera testen
sudo systemctl start vogelhaus-web vogelhaus-watcher
```

Dann im Browser `http://<adresse-des-pi>:8120` – standardmäßig ist die Seite nur auf dem Pi selbst erreichbar (`web.host`), die Schritte dazu stehen in [docs/INSTALL.md](docs/INSTALL.md).

## Was du brauchst

| | |
|---|---|
| Rechner | Raspberry Pi 5 (getestet) oder Pi 4 (sollte laufen, ist langsamer), 4 GB RAM reichen, 64-bit-Betriebssystem, besser SSD/USB-Stick statt SD-Karte für die Datenbank und Clips |
| Kamera | IP-Kamera mit RTSP-Stream (H.264), idealerweise 1280×720 bis 1920×1080. Je näher am Futterplatz, desto besser – Fixfokus-Kameras brauchen oft 30 cm und mehr, Kameras mit Autofokus (z. B. Pi Camera Module 3) geht's auch auf 10 cm |
| Netzwerk | Pi und Kamera im selben Netz |

**Leistung** (Pi 5, Kamera 1280×720): etwa 1–2 ausgewertete Bilder pro Sekunde, die Artbestimmung braucht ca. 1 s pro Ausschnitt. Das reicht für Vögel, die am Futterplatz sitzen; sehr schnelle Überflüge oder winzige, weit entfernte Vögel werden nicht sicher erkannt.

## Grenzen – bitte vorher lesen

* Die Artbestimmung ist ein Modell, kein Experte: bei Gegenlicht, Unschärfe oder schlechter Haltung des Vogels kommen Fehlbestimmungen vor. Jede Sichtung zeigt die Top-5 mit Prozentwerten, und du kannst die Art korrigieren.
* Die Artenliste (`models/species_de.json`) umfasst mitteleuropäische Garten-/Waldvögel. Für andere Regionen lässt sie sich mit `models/make_species_list.py` anpassen.
* Die Oberfläche ist **deutsch**. Getestet wurde mit einem Raspberry Pi 5 und einer Foscam C2; die Vorlagen für andere Kameramarken beruhen auf den üblichen Herstelleradressen und sind teilweise nicht von mir getestet.
* Es werden **keine Gesichter oder Personen** erkannt oder gespeichert, aber das Livebild und die Clips zeigen alles, was die Kamera sieht. Richte sie so aus, dass keine fremden Grundstücke oder Personen im Bild sind, und sichere die Seite ab, bevor du sie ins Internet stellst.

## Lizenzen

* **Dieser Programmcode:** MIT-Lizenz (siehe [LICENSE](LICENSE)).
* **YOLOX-nano** (Megvii): Apache-2.0 – wird beim Installieren von GitHub geladen.
* **BirdTrace FastViT-MA36-10K** (Artbestimmung): **CC BY-NC 4.0 – nur nicht-kommerzielle Nutzung.** Die Gewichte liegen nicht in diesem Repository, `scripts/get_models.py` lädt sie vom Autor ([Hugging Face](https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K)) und prüft die Prüfsummen. Mit dem Herunterladen akzeptierst du dessen Lizenz. Für gewerbliche Nutzung (z. B. ein Produkt oder eine Dienstleistung) ist dieses Modell nicht freigegeben.

## Dokumentation

* [docs/INSTALL.md](docs/INSTALL.md) – Schritt für Schritt vom leeren Pi bis zur laufenden Seite
* [docs/KAMERAS.md](docs/KAMERAS.md) – Kamera einbinden (Vorlagen, eigene Adresse, Pi-Kamera, Fehlersuche)
* [docs/KONFIGURATION.md](docs/KONFIGURATION.md) – alle Einstellungen in `config.json`
* [docs/INTERNET.md](docs/INTERNET.md) – sicher von außen erreichbar machen (VPN oder Caddy mit HTTPS)
