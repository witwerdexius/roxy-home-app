# Roxy Home App

## Erster Start

1. Schließe die Roxy-App auf allen Geräten. Die Maschine lässt nur **eine** Bluetooth-Verbindung zu.
   Auch eine andere Roxy-Integration in Home Assistant würde die Verbindung belegen.
2. Schalte die Maschine ein und öffne „Roxy“ in der Seitenleiste. Oben rechts steht „Verbunden“.
3. Starte einen Bezug wie gewohnt an der Maschine. Er öffnet sich von selbst, wenn du gerade auf der
   Liste „Bezüge“ bist. Auf anderen Seiten tippe oben rechts auf „Bezug läuft“.

Brauchst du die Roxy-App, schalte unter Einstellungen „Für die Roxy-App
freigeben“ ein. Bis du wieder verbindest, zeichnet
diese App nichts auf.

## Was die Werte bedeuten

- **Große Zahl:** Messwert. **Kleine Zahl:** Ziel. Ein Finger auf der Kurve zeigt die Werte dort.
- **Solldruck und Sollflow** sind je nach Profilstufe Ziel oder Obergrenze.
- **Bezugszeit** endet mit dem Pumpenstopp. Nachlaufende Tropfen bis 5 g zählen zum Gewicht.
- **Spülen und Heißwasser** (unter 1 bar oder unter 5 g) sind in der Liste so gekennzeichnet und
  lassen sich ausblenden. Liegt die App falsch, ändere das beim Bezug.

## Rezepte

Ein Rezept ist ein Notizbuch-Eintrag, an die Maschine wird nichts übertragen. Neue Bezüge bekommen
das Rezept, das du auf der Seite „Rezepte“ ausgewählt hast. Jeder Bezug behält eine Kopie: Änderst du
das Rezept, bleiben alte Bezüge, wie sie waren.

## Einstellungen

- **Direkter Zugriff im Heimnetz:** öffnet die App auch unter `http://<Adresse des Pi>:8099`. Dort
  gibt es keine Anmeldung, jedes Gerät im Heimnetz kann Bezüge und Rezepte ändern und löschen.
- **Demo:** spielt einen aufgezeichneten Bezug ab. Demo-Daten liegen getrennt von deinen.
- **Bluetooth-Adresse:** nur bei mehreren Roxys in Reichweite nötig.

Für ein eigenes Symbol öffne diese Adresse in Safari und wähle Teilen → „Zum Home-Bildschirm“.

Alte Geräte ab iOS 9 bekommen dort von selbst eine passende Fassung. Falls die Adresse mit
`homeassistant.local` nicht lädt, nimm die IP-Adresse des Pi.

Alle Daten bleiben auf dem Raspberry Pi und sind in den Backups von Home Assistant enthalten.

## Wenn etwas nicht klappt

- **„Sucht Roxy“:** Maschine aus, zu weit weg oder mit einem anderen Gerät verbunden.
- **„Bluetooth ist nicht erreichbar“:** Prüfe, ob die Bluetooth-Integration in Home Assistant läuft.
- **Die Verbindung bricht ab:** Unter Einstellungen → Diagnose zeigt das Protokoll, wann und warum.
- **Werte stimmen nicht:** Unter Einstellungen → Diagnose stehen die Nachrichten der Maschine im
  Original.
