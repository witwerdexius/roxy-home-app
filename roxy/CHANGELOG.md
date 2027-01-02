# Änderungen

## 0.8.0

- „Nächste Änderung“: Ein Entscheidungsbaum sagt beim Bezug sofort, was du als Nächstes änderst und was
  danach kommt. Er nutzt Geschmack, Bezugszeit und Rezept und braucht weder Schlüssel noch Internet
- Mehr Auswahl beim Geschmack: sauer und bitter, trocken, wässrig, zu intensiv. Dazu ein Haken, wenn der
  Bezug spritzte oder einseitig lief
- Röstung beim Rezept, mit Startwerten für eine neue Bohne. Sie begrenzt auch die vorgeschlagene Temperatur
- KI-Tipps müssen zum Entscheidungsbaum passen. Ältere Tipps, die nicht dazu passen, blendet die App aus

## 0.7.1

- Alle Anleitungen sind jetzt Schritt für Schritt beschrieben: an welchem Gerät, über welchen Menüweg und
  was du tust, wenn ein Feld fehlt. Auch die Hinweise unter „Einstellungen“ nennen den ganzen Weg

## 0.7.0

- Versuch: „An Mühle senden“. Die E64 WS soll den Mahlgrad aus einem KI-Tipp übernehmen, nachdem du
  ihren Drehknopf gedrückt hast. Danach liest die App ab, worauf die Mühle wirklich steht. Ab Werk
  aus, Einrichtung in der Dokumentation

## 0.6.0

- Mühle Mahlkönig E64 WS: Die App liest nach jedem Bezug Mahlgrad (µm) und Dosis aus der Mühle und
  trägt beides beim Bezug ein. Adresse und Besitzer-Passwort stehen in der Konfiguration des Add-ons
- KI-Tipps nennen dann den neuen Mahlgrad als Zahl, zum Beispiel „63 → 60 µm“. Einstellen musst du
  ihn selbst, an die Mühle schreibt die App nichts

## 0.5.3

- KI-Tipps passen zur Geschmacksangabe: Die Anweisung nennt jetzt, was die Extraktion erhöht und was
  sie senkt. Würde ein Tipp „sauer“ oder „bitter“ verstärken, fragt die App einmal nach und zeigt ihn
  nicht an
- Hinweis zu Unabhängigkeit und Haftung in der Anleitung

## 0.5.2

- Ein neuer Bezug öffnet sich auch dann von selbst, wenn noch der vorige angezeigt wird. Nur bei
  nicht gespeicherten Eingaben bleibt die Seite stehen, oben steht dann „Bezug läuft“
- Der Punkt neben „Verbunden“ ist auch auf alten Geräten (iOS 9) farbig

## 0.5.1

- Findet die App nach dem Verbinden keine Messwerte („Characteristic … was not found“), verwirft sie
  die gemerkte Geräteliste und liest sie neu ein. Das Protokoll zeigt, was die Roxy gemeldet hat

## 0.5.0

- Profil-Stufen beim Rezept eintragen, aufgebaut wie in der Roxy-App
- „Profil verbessern“: Die KI vergleicht die letzten Bezüge mit dem Rezept und schlägt geänderte
  Stufen vor. Einstellen musst du sie selbst in der Roxy-App

## 0.4.1

- Die Seite lässt sich am iPhone nicht mehr samt Leisten verschieben

## 0.4.0

- KI-Tipp zu jedem Bezug über OpenRouter: eine Änderung für den nächsten Bezug, mit Begründung.
  Nur auf Knopfdruck und nur mit kostenlosen Modellen, das Modell ist einstellbar
- Geschmack angeben: sauer, ausgewogen oder bitter

## 0.3.0

- Läuft auch auf alten Geräten ab iOS 9, zum Beispiel dem iPad mini 1. Sie bekommen von selbst eine
  passende Fassung mit denselben Funktionen, nur über den direkten Zugriff im Heimnetz

## 0.2.0

- Kein Live-Reiter mehr: Ein laufender Bezug öffnet sich von selbst und lässt sich nach dem Ende
  direkt bewerten
- Aktuelle Temperatur und Zieltemperatur stehen in der oberen Leiste
- Die Seite eines Bezugs zeigt Kurve und Sterne auf einen Blick, der Rest steht unter „Details“

## 0.1.3

- Live-Ansicht passt ohne Scrollen auf den Bildschirm, Buttons nebeneinander
- Kein Weichzeichner mehr über der Kopfzeile, wenn die App vom Home-Bildschirm startet
- In Ruhe zeigen die Kacheln Gewicht und Zeit des letzten Bezugs

## 0.1.2

- Bezüge ohne Kaffee (Spülen, Heißwasser) stehen jetzt in der Liste und lassen sich ausblenden
- Behoben: Nach einem solchen Bezug war die Live-Ansicht beim erneuten Öffnen leer
- Behoben: Die Werte unter dem Finger sprangen auf die aktuellen Werte zurück

## 0.1.1

- Behoben: Brauchte das Verbinden mehrere Versuche, trennte die App die Verbindung sofort wieder
- Bei Stille, etwa im Standby, bleibt die Verbindung bestehen
- Neu: Verbindungsprotokoll unter Einstellungen → Diagnose
- Kein leerer Rand mehr oben und unten in der Home-Assistant-App

## 0.1.0

- Live-Ansicht, Aufzeichnung der Bezüge, Bewertung und Rezepte
- Nur lesende Bluetooth-Verbindung, für die Roxy-App freigebbar
