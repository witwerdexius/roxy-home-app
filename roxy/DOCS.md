# Roxy Home App

## Erster Start

1. Schließe die Roxy-App auf allen Geräten. Die Maschine lässt nur **eine** Bluetooth-Verbindung zu.
   Auch eine andere Roxy-Integration in Home Assistant würde die Verbindung belegen.
2. Schalte die Maschine ein und öffne „Roxy“ in der Seitenleiste. Oben rechts steht „Verbunden“.
3. Starte einen Bezug wie gewohnt an der Maschine. Er öffnet sich von selbst, wenn du gerade auf der
   Liste „Bezüge“ oder einem alten Bezug bist. Sonst tippe oben rechts auf „Bezug läuft“.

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

## KI-Tipps

1. Lege auf [openrouter.ai/keys](https://openrouter.ai/keys) einen API-Schlüssel an. Guthaben brauchst
   du nicht.
2. Trage ihn in der Konfiguration des Add-ons ein, speichere und starte das Add-on neu.
3. Öffne einen Bezug, tippe auf „Tipp & Details“, gib den Geschmack an und wähle „Tipp holen“.

**Profil verbessern:** Trage beim Rezept die Profil-Stufen aus der Roxy-App ein. Ab zwei Bezügen mit
Kaffee und diesem Rezept schlägt die KI geänderte Stufen vor. Die App schreibt nichts an die Maschine:
Stell die Werte in der Roxy-App ein und tippe danach auf „Ins Rezept übernehmen“. Spätere Vorschläge
können dann altes und neues Profil vergleichen.

Die App schickt Messwerte, Rezept, Bewertung, Geschmack und Notizen dieses Bezugs sowie Eckdaten der
letzten fünf Bezüge mit demselben Rezept, auch Mahlgrad und Dosis. Anbieter kostenloser Modelle können Eingaben speichern oder
zum Training nutzen. Die KI kann an der Maschine nichts auslösen.

Zur Wahl stehen nur kostenlose Modelle, ein Tipp kostet also kein Guthaben. Mit eingeschaltetem
direktem Zugriff kann jedes Gerät im Heimnetz Tipps holen und so das Tageskontingent verbrauchen. Der
Schlüssel selbst ist in der App nicht zu sehen.

## Mühle

Mit einer Mahlkönig E64 WS im selben Heimnetz trägt die App Mahlgrad und Dosis selbst ein.

1. Öffne im Browser `https://<Adresse der Mühle>`. Die Adresse zeigt dein Router. Vor dem Zertifikat
   warnt der Browser, weil die Mühle es selbst ausstellt. Prüfe dort, ob du dich mit dem
   Besitzer-Passwort anmelden kannst.
2. Trage Adresse und Passwort in der Konfiguration des Add-ons ein, speichere und starte es neu.
3. Tippe in der App unter Einstellungen → Mühle auf „Mühle jetzt lesen“.

Zu einem Bezug gehört die letzte Mahlung ab 5 g in der halben Stunde davor. Von Hand Eingetragenes
bleibt stehen. War die Mühle nicht erreichbar, hole die Werte beim Bezug mit „Aus der Mühle holen“.

Auf diesem Weg liest die App nur. Das Passwort erlaubt in der Weboberfläche der Mühle aber auch Änderungen und steht
wie der API-Schlüssel in den Backups von Home Assistant. Ohne Besitzer-Passwort kann jedes Gerät im
Heimnetz die Daten der Mühle laden, darunter dein WLAN-Passwort. Setze deshalb eines.

Die Anbindung ist inoffiziell, ein Update der Mühle kann sie unterbrechen.

### An Mühle senden (Versuch)

Einen Mahlgrad nimmt die Mühle von außen nicht an. Mit Grind-by-Sync rechnet sie ihn aber selbst aus der
Zeit des letzten Bezugs aus. Die App gibt sich deshalb als Xenia-Maschine aus und meldet die Zeit, die
zum gewünschten Mahlgrad führen soll. Das ist eine Näherung und noch an keiner echten Mühle geprüft.

1. Schalte in der Konfiguration des Add-ons „Mahlgrad an die Mühle senden“ ein, trage unter „Netzwerk“
   bei `8080/tcp` den Port `80` ein und starte das Add-on neu. Startet es nicht, ist Port 80 belegt.
2. An der Mühle unter Settings → Connectivity → Machine To Machine: „Enable Cloud Device“ aus, „Enable
   Xenia“ an und dort die IP-Adresse des Raspberry Pi eintragen. Die Mahlkönig-App bekommt dann
   vermutlich keine Daten mehr.
3. Schalte im Rezept der Mühle „Enable GbS“ ein und trage Brew Time, Brew Weight und als Start deinen
   jetzigen Mahlgrad ein. „GbS Brew Time Tolerance“ muss aus oder klein sein, sonst ignoriert die Mühle
   kleine Änderungen.
4. Setze „Disc Distance lower limit“ etwas unter deinen Mahlgrad, falls deine Mühle das anbietet.
   Feiner kann sie sich dann nicht stellen.

**Ablauf:** mahlen, Bezug machen, Geschmack angeben, Tipp holen, „An Mühle senden“ tippen und erst dann
den Drehknopf der Mühle drücken. Nach etwa einer Minute steht beim Tipp, auf welchem Mahlgrad die Mühle
steht. Drückst du den Knopf ohne Auftrag, meldet die App einen Abbruch und die Mühle sollte nichts
ändern. Die App startet nie einen Bezug.

Läuft das Add-on nicht, mahlt die Mühle Rezepte mit Grind-by-Sync möglicherweise nicht. Schalte dann
„Enable GbS“ im Rezept aus. Außerdem kann es sein, dass die Mühle nicht mehr in den Standby geht.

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

- **Kein KI-Tipp:** Die Meldung neben dem Knopf nennt den Grund. Oft hilft ein anderes Modell.
- **„Sucht Roxy“:** Maschine aus, zu weit weg oder mit einem anderen Gerät verbunden.
- **„Bluetooth ist nicht erreichbar“:** Prüfe, ob die Bluetooth-Integration in Home Assistant läuft.
- **Die Verbindung bricht ab:** Unter Einstellungen → Diagnose zeigt das Protokoll, wann und warum.
- **Werte stimmen nicht:** Unter Einstellungen → Diagnose stehen die Nachrichten der Maschine im
  Original.

## Hinweis

- Dies ist ein unabhängiges Hobbyprojekt. Es ist mit dem Hersteller der Roxy weder verbunden noch von
  ihm geprüft oder unterstützt. „Roxy“ beschreibt nur, wozu die App passt.
- Das Bluetooth-Protokoll stammt aus [roxy-display](https://github.com/jeurgen/roxy-display). Dessen
  Autor hat dafür nach eigener Angabe den Bluetooth-Verkehr der eigenen Maschine beobachtet und weder
  Firmware noch App dekompiliert oder verändert.
- An die Roxy schreibt die App nichts. Sie ist keine Sicherheitseinrichtung.
- Nutzung auf eigene Gefahr. Ein Firmware-Update der Maschine kann die Verbindung jederzeit unbrauchbar
  machen.
