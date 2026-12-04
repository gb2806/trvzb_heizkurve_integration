# TRVZB Heizkurve – eigene Integration (Home Assistant + Zigbee2MQTT)

**Ungetestet in einer echten HA-Installation.** Die Rechenlogik ist getestet (`python3 tests/test_logic.py`),
die HA-Teile sind nur auf Syntax geprüft. Bitte zuerst mit einem Raum ausprobieren und Fehler aus dem Log (Einstellungen → System → Protokolle) melden.

## Installation über HACS (empfohlen, per GitHub)
1. Auf github.com ein neues Repository `trvzb_heizkurve` anlegen (Public) und den **Inhalt dieses Ordners** hochladen (»Add file → Upload files«, den Ordner `.github` nicht vergessen, er ist optional).
2. Die Links in `manifest.json` zeigen bereits auf `github.com/gb2806/trvzb_heizkurve`; das Repository sollte also genauso heißen.
3. In Home Assistant: HACS → Menü (drei Punkte) → **Benutzerdefinierte Repositories** → URL des Repos eintragen → Kategorie **Integration** → Hinzufügen.
4. In HACS »TRVZB Heizkurve« öffnen → Herunterladen → Home Assistant neu starten.
5. Weiter bei »Einrichtung«. Updates: neue Dateien ins Repo hochladen, optional als »Release« veröffentlichen; HACS meldet dann ein Update.

**Fehlersuche:** Fehler stehen in Einstellungen → System → Protokolle (Suche: `trvzb_heizkurve`). Für mehr Details `custom_components.trvzb_heizkurve: debug` unter `logger:` eintragen.

Voraussetzung: HACS ist in deinem Home Assistant installiert. Ein privates Repo geht mit HACS nicht ohne Zugangsdaten, nimm ein öffentliches.

## Installation von Hand (ohne GitHub)
1. Ordner `custom_components/trvzb_heizkurve` nach `/config/custom_components/` kopieren.
2. Home Assistant neu starten.
3. (Einrichtung) Einstellungen → Geräte & Dienste → Integration hinzufügen → **TRVZB Heizkurve**.
4. Zuerst **🏠 Heizkurve anlegen**: Name, Außensensor und 4 Werte. Es entstehen der Sensor `Heizkurve Offset` und vier Regler. Du kannst **mehrere Heizkurven** mit eigenen Namen anlegen (z. B. »Heizkörper« und »Fußbodenheizung«) und jedem Raum eine zuordnen.
5. Dann pro Raum **🛋️ Raum hinzufügen**: Thermostate, Raumsensor, Heizkurve, optional Fenster. Es entsteht ein Thermostat `climate.<raumname>`.
6. **Umbenennen:** Heizkurve oder Raum → »Konfigurieren« → Name ändern. Feineinstellungen ebenfalls dort über »Konfigurieren« am Raum (Abschnitt ⚪ optional).

## Schnellauswahl, Sensoren, Feuchte (ab 0.2.0)
- **Voreinstellungen** am Thermostat: Komfort, Eco, Schlafen, Abwesend (= Urlaub). Temperaturen unter »Konfigurieren« → Schnellauswahl. Eine manuelle Temperaturänderung beendet die Voreinstellung.
- **Mehrere Raumsensoren:** Durchschnitt (oder Median, Minimum, Maximum). Fällt einer aus oder ist veraltet, zählen die übrigen weiter, mit Warnung. Fallen alle aus: interner Sensor der Thermostate.
- **Luftfeuchtigkeit:** optional, wird am Thermostat angezeigt (bei mehreren der Durchschnitt).
- **Mindeständerung (Standard 0,2 K):** Ein neuer Wert geht erst an den Thermostat, wenn er sich um mindestens so viel geändert hat. Der Keep-alive sendet immer. Das spart Funk und Batterie.
- **Erhaltungs-Offset (Standard 0 = aus):** Hält das Ventil bei Wunschtemperatur leicht offen, um die Temperatur zu halten. Der Raum kann um bis zu diesen Kelvin über den Wunsch steigen. Empfehlung 0 bis 0,3, schrittweise ausprobieren.

## Heizkurve ansehen und modellieren
- Die vier Regler (Basis, Steigung, Referenz, Maximum) sind Entitäten und live änderbar (Gerät »Heizkurve Haus«).
- Der Sensor `Heizkurve Offset` hat das Attribut `kurve` (Außentemperatur → Offset) für Diagramme, z. B. ApexCharts.
- Der Raum-Thermostat zeigt als Attribute: Offset, gemeldete TRV-Temperatur, TRV-Soll, Fenster offen, Fallback aktiv, Probleme.
- `heizkurve_simulator.html` im Browser öffnen: Regler bewegen, Kurve und Abblenden sehen, Werte dann übernehmen.

## Überheizen verhindern (Abblenden)
Der Abzug wird kleiner, je näher der Raum an die Wunschtemperatur kommt (Abblendbereich, Standard 1,0 K).
Beispiel Wunsch 22 °C, voller Abzug 2,0 K: Raum 21,0 → Thermostat sieht 19,0 · 21,5 → 20,5 · 21,9 → 21,7 · 22,0 → 22,0 (Ventil schließt).

## Ausfälle (Warnung in der HA-Glocke + Ereignis `trvzb_heizkurve_problem`)
- Raumsensor weg/leer/veraltet → alle TRVs auf internen Sensor, Soll bleibt.
- Ein TRV weg → übersprungen, die anderen laufen.
- Fenstersensor weg → gilt als geschlossen; dauerhaft »offen« → wird ignoriert.
- Heizkurve/Außensensor weg → Ersatz-Offset.
- Warnung erscheint nach 5 Minuten Dauer. Für Push: Automation mit Auslöser »Ereignis `trvzb_heizkurve_problem`«.

## Z2M-Checkliste
TRV-Entitäten `number.*_external_temperature_input`, `select.*_temperature_sensor_select`, `number.*_local_temperature_calibration` müssen existieren (Z2M ≥ 2.1.2, TRVZB-Firmware ≥ 1.2.1).
TRV-eigene Fenstererkennung ausschalten. TRV nicht zusätzlich in anderen Automationen steuern.
