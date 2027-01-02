# Roxy Home App

Bei jeder Anleitung steht, **an welchem Gerät** du sie machst. „Roxy Home App“ ist diese App, „Roxy-App“ die
App des Herstellers. Die Menünamen stammen aus Home Assistant 2026.11. In älteren Versionen heißen „Apps“
noch „Add-ons“.

## Optionen in Home Assistant ändern

Diesen Weg brauchst du für KI-Tipps, Mühle und direkten Zugriff.

**In Home Assistant**, angemeldet als Administrator:

1. Tippe in der Seitenleiste auf **Einstellungen**, dann auf **Apps** und **Roxy Home App**.
   Am iPhone öffnest du die Seitenleiste mit dem Menüsymbol oben links.
2. Wechsle oben zum Reiter **Konfiguration**.
3. Schalte im Kasten **Optionen** den Schalter **Nicht verwendete optionale Konfigurationsoptionen
   einblenden** ein. Ohne ihn fehlen leere Felder wie Schlüssel, Mühle und Bluetooth-Adresse.
4. Trage den Wert ein und tippe im selben Kasten auf **Speichern**.
5. Fragt Home Assistant nach einem Neustart, tippe auf **Neu starten**. Sonst wechsle zum Reiter **Info**
   und tippe dort auf **Neu starten**. Erst danach gilt die Änderung.

## Erster Start

1. **An Handy und Tablet:** Schließe die Roxy-App auf allen Geräten ganz. Die Maschine lässt nur **eine**
   Bluetooth-Verbindung zu. Auch eine andere Roxy-Integration in Home Assistant würde sie belegen.
2. **An der Roxy:** Schalte die Maschine ein.
3. **In Home Assistant:** Tippe in der Seitenleiste auf **Roxy**. Oben rechts steht nach kurzer Zeit
   „Verbunden“.
   - „Roxy“ fehlt in der Seitenleiste: Öffne Einstellungen → Apps → Roxy Home App → Reiter **Info** und
     schalte **In Seitenleiste anzeigen** ein.
   - Dort steht „Sucht Roxy“: siehe [Wenn etwas nicht klappt](#wenn-etwas-nicht-klappt).
4. **An der Roxy:** Starte einen Bezug wie gewohnt. Er öffnet sich in der Roxy Home App von selbst, wenn du
   gerade auf der Liste „Bezüge“ oder einem alten Bezug bist. Sonst tippe oben auf „Bezug läuft“.

### Zwischendurch die Roxy-App benutzen

1. **In der Roxy Home App:** Tippe unten auf **Einstellungen** und setze den Haken bei **Für die Roxy-App
   freigeben**.
2. **Am Handy:** Öffne die Roxy-App und verbinde sie wie gewohnt.
3. Bist du fertig, schließe die Roxy-App ganz und nimm den Haken wieder heraus. Bis dahin zeichnet die Roxy
   Home App nichts auf.

### Auf eine neue Version aktualisieren

**In Home Assistant:**

1. Öffne Einstellungen → Apps → Roxy Home App. Ist eine neue Version da, steht sie im Reiter **Info**.
2. Tippe dort auf **Aktualisieren**. Der Raspberry Pi baut die App dabei neu, das kann einige Minuten dauern.
3. Wird keine angeboten: Gehe zurück zu **Apps**, tippe auf **App installieren**, dann oben rechts auf
   **⋮** → **Nach Updates suchen**.
4. Lade die Seite der Roxy Home App danach neu.

## Was die Werte bedeuten

- **Große Zahl:** Messwert. **Kleine Zahl:** Ziel. Ein Finger auf der Kurve zeigt die Werte dort.
- **Solldruck und Sollflow** sind je nach Profilstufe Ziel oder Obergrenze.
- **Bezugszeit** endet mit dem Pumpenstopp. Nachlaufende Tropfen bis 5 g zählen zum Gewicht.
- **Spülen und Heißwasser** (unter 1 bar oder unter 5 g) sind in der Liste so gekennzeichnet und
  lassen sich unten auf der Seite „Bezüge“ ausblenden. Liegt die App falsch, öffne den Bezug und ändere
  es unter **Tipp & Details**.

## Rezepte

Ein Rezept ist ein Notizbuch-Eintrag, an die Maschine wird nichts übertragen.

**In der Roxy Home App:**

1. Tippe unten auf **Rezepte**, dann auf **Neues Rezept**.
2. Fülle aus, was du weißt, und tippe auf **Speichern**. Die Profil-Stufen brauchst du nur für „Profil
   verbessern“.
3. Wähle auf der Seite „Rezepte“ oben bei **Neue Bezüge diesem Rezept zuordnen** dein Rezept aus. Ab jetzt
   bekommt es jeder neue Bezug.

**Aus einem gelungenen Bezug:** Öffne ihn unter **Bezüge**, tippe auf **Tipp & Details** und ganz unten auf
**Als Rezept übernehmen**.

Jeder Bezug behält eine Kopie: Änderst du das Rezept, bleiben alte Bezüge, wie sie waren.

## Nächste Änderung

Ein Entscheidungsbaum sagt dir nach jedem Bezug, was du änderst. Er braucht weder KI noch Internet.

**In der Roxy Home App:**

1. Tippe unten auf **Bezüge** und öffne den Bezug.
2. Tippe auf **Tipp & Details** und gib unter „Wie hat er geschmeckt?“ den Geschmack an. Setze den Haken bei
   **Er spritzte oder lief einseitig**, falls das so war.
3. Darunter steht unter „Nächste Änderung“ ein einziger Schritt. Stell ihn selbst an Mühle oder Maschine ein
   und mach den nächsten Bezug.
4. Hat er nicht gereicht, tippe auf **Falls das nicht reicht**. Dort stehen die weiteren Schritte der Reihe nach.

Genauer wird er mit einem Rezept:

- **Bezugszeit:** Bis 3 s neben deinem Ziel passt sie. Ohne Rezept gelten 25–30 s. Hat das Rezept
  Profil-Stufen, aber keine Bezugszeit, lässt der Baum die Zeit weg.
- **Röstung:** Sie begrenzt, wie heiß oder kühl er vorschlägt. Nach der Auswahl zeigt das Rezept auch
  Startwerte für eine neue Bohne.
- **Profil-Stufen:** Regelt die letzte Stufe den Flow, kommt bei falscher Bezugszeit der Flow vor dem Mahlgrad.

Die Regeln sind Faustregeln aus der Barista-Praxis.

## KI-Tipps

Die KI erklärt die nächste Änderung an deinen Messwerten. Die Richtung gibt der Entscheidungsbaum vor: Nennt
die KI zweimal etwas anderes, zeigt die App keinen Tipp. Ohne Angabe zum Geschmack fehlt diese Prüfung.

### Einrichten

1. **Im Browser:** Öffne [openrouter.ai/keys](https://openrouter.ai/keys), melde dich an und lege einen
   API-Schlüssel an. Guthaben brauchst du nicht. Kopiere den Schlüssel gleich, er wird nur einmal angezeigt.
2. **In Home Assistant:** Öffne Einstellungen → Apps → Roxy Home App → Reiter **Konfiguration**. Füge den
   Schlüssel bei **API-Schlüssel von OpenRouter** ein. Fehlt das Feld, schalte **Nicht verwendete optionale
   Konfigurationsoptionen einblenden** ein.
3. Tippe auf **Speichern** und starte die App neu (Reiter **Info** → **Neu starten**).
4. **In der Roxy Home App:** Tippe unten auf **Einstellungen**. Steht unter „KI-Tipps“ nichts mehr von einem
   fehlenden Schlüssel, ist sie bereit. Dort wählst du auch das Modell.

### Tipp holen

**In der Roxy Home App:**

1. Tippe unten auf **Bezüge** und öffne einen Bezug.
2. Gib Sterne und tippe auf **Tipp & Details**.
3. Gib unter „Wie hat er geschmeckt?“ den Geschmack an.
4. Tippe unter „KI-Tipp“ auf **Tipp holen**. Das kann etwas dauern.

### Profil verbessern

1. **In der Roxy-App:** Öffne dein Profil und lass dir die Werte jeder Stufe anzeigen.
2. **In der Roxy Home App:** Öffne unter **Rezepte** dein Rezept, trage diese Werte unter „Profil-Stufen“ ein
   und tippe auf **Speichern**. Steht der Weiterschaltdruck auf „Aus“, lass das Feld leer.
3. Mach mindestens zwei Bezüge mit Kaffee und diesem Rezept und gib bei jedem Geschmack und Sterne an.
4. Öffne das Rezept wieder, tippe auf **Profil verbessern** und dann auf **Vorschlag holen**.
5. **In der Roxy-App:** Stell die vorgeschlagenen Werte ein. Die Roxy Home App schreibt nichts an die Maschine.
6. **In der Roxy Home App:** Tippe danach auf **Ins Rezept übernehmen**. Spätere Vorschläge können dann altes
   und neues Profil vergleichen.

### Was die KI bekommt

Die App schickt Messwerte, Rezept, Bewertung, Geschmack und Notizen dieses Bezugs sowie Eckdaten der
letzten fünf Bezüge mit demselben Rezept, auch Mahlgrad und Dosis. Anbieter kostenloser Modelle können
Eingaben speichern oder zum Training nutzen. Die KI kann an der Maschine nichts auslösen.

Zur Wahl stehen nur kostenlose Modelle, ein Tipp kostet also kein Guthaben. Mit eingeschaltetem
direktem Zugriff kann jedes Gerät im Heimnetz Tipps holen und so das Tageskontingent verbrauchen. Der
Schlüssel selbst ist in der App nicht zu sehen.

## Mühle

Mit einer Mahlkönig E64 WS im selben Heimnetz trägt die App Mahlgrad und Dosis selbst ein.

### Mahlgrad und Dosis lesen

1. **Im Router:** Such in der Geräteliste die IP-Adresse der Mühle, zum Beispiel `192.168.178.50`. Sie heißt
   dort oft „Mahlkoenig“ oder beginnt mit „hemrohsg“. Fehlt sie, verbinde die Mühle zuerst mit dem WLAN.
   Lass den Router ihr immer dieselbe Adresse geben, falls er das kann.
2. **Am Handy oder Computer im selben WLAN:** Öffne `https://<Adresse der Mühle>` im Browser. Vor dem
   Zertifikat warnt er, weil die Mühle es selbst ausstellt. Erscheint die Seite der Mühle, stimmt die Adresse.
   - Steht dort „no owner password has been set“, hat die Mühle kein Besitzer-Passwort. Die App kann
     trotzdem lesen. Besser setzt du eines an der Mühle: Ohne Passwort kann jedes Gerät im Heimnetz die Daten
     der Mühle laden, darunter dein WLAN-Passwort.
   - Sonst prüfe dort, ob du dich mit dem Besitzer-Passwort anmelden kannst.
3. **In Home Assistant:** Öffne Einstellungen → Apps → Roxy Home App → Reiter **Konfiguration**. Trage die
   Zahlen ohne `https://` bei **Adresse der Mühle** ein und das Passwort bei **Besitzer-Passwort der Mühle**.
   Ohne Passwort bleibt das Feld leer. Fehlen die Felder, schalte **Nicht verwendete optionale
   Konfigurationsoptionen einblenden** ein.
4. Tippe auf **Speichern** und starte die App neu (Reiter **Info** → **Neu starten**).
5. **In der Roxy Home App:** Tippe unten auf **Einstellungen** und im Abschnitt „Mühle“ auf **Mühle jetzt
   lesen**. Dort steht dann die letzte Mahlung mit µm und Gramm.

Zu einem Bezug gehört die letzte Mahlung ab 5 g in der halben Stunde davor. Von Hand Eingetragenes
bleibt stehen. War die Mühle nicht erreichbar, öffne den Bezug und tippe unter **Tipp & Details** auf
**Aus der Mühle holen**.

Auf diesem Weg liest die App nur. Das Passwort erlaubt in der Weboberfläche der Mühle aber auch
Änderungen und steht wie der API-Schlüssel in den Backups von Home Assistant. Die Anbindung ist
inoffiziell, ein Update der Mühle kann sie unterbrechen.

### An Mühle senden (Versuch)

Einen Mahlgrad nimmt die Mühle von außen nicht an. Mit Grind-by-Sync (GbS) rechnet sie ihn aber selbst aus
der Zeit des letzten Bezugs aus. Die App gibt sich deshalb als Xenia-Maschine aus und meldet die Zeit, die
zum gewünschten Mahlgrad führen soll. Das ist eine Näherung und noch an keiner echten Mühle geprüft.

Fang erst an, wenn „Mühle jetzt lesen“ deinen echten Mahlgrad zeigt.

**Schritt 1: In Home Assistant**

1. Öffne Einstellungen → Apps → Roxy Home App → Reiter **Konfiguration**.
2. Schalte im Kasten **Optionen** den Schalter **Mahlgrad an die Mühle senden** ein. Fehlt er, schalte
   **Nicht verwendete optionale Konfigurationsoptionen einblenden** ein. Tippe auf **Speichern**.
3. Scrolle auf derselben Seite zum Kasten **Netzwerk**. Trage bei `8080/tcp` die Zahl `80` ein. Fehlt das
   Feld, schalte **Deaktivierte Ports einblenden** ein. Tippe auch in diesem Kasten auf **Speichern**.
4. Starte die App neu (Reiter **Info** → **Neu starten**). Startet sie nicht, benutzt vermutlich schon eine
   andere App Port 80. Der Reiter **Protokoll** zeigt den Grund.
5. Such die IP-Adresse des Raspberry Pi heraus: Einstellungen → System → **Netzwerk**. Du brauchst sie gleich.

**Schritt 2: Am Display der Mühle, Verbindung**

1. Öffne das Hauptmenü mit der Taste links unten und gehe zu **Connectivity → Machine To Machine**. Findest
   du Connectivity dort nicht, schau unter **Settings**.
2. Schalte **Enable Cloud Device** aus. Solange es an ist, bleibt Xenia gesperrt. Die Mahlkönig-App bekommt
   dann vermutlich keine Daten mehr.
3. Schalte **Enable Xenia** ein.
4. Öffne **Configuration → Edit Host** und gib die IP-Adresse des Raspberry Pi von Hand ein. Die Suche der
   Mühle findet ihn nicht.
5. **In der Roxy Home App** unter **Einstellungen**, Abschnitt „Mühle“: Nach einigen Sekunden steht dort
   „„An Mühle senden“ ist bereit“. Öffne die Seite neu, falls nicht. Bleibt es dabei, schalte Enable Xenia
   aus und wieder ein.

**Schritt 3: Am Display der Mühle, Rezept**

1. Öffne das Menü des Rezepts, mit dem du mahlst, und schalte **Enable GbS** ein.
2. Trage **Brew Time** (Zielzeit in Sekunden), **Brew Weight** (Zielgewicht in der Tasse) und bei **GbS start
   DD** deinen jetzigen Mahlgrad in µm ein.
3. Stell **GbS Brew Time Tolerance** auf aus oder klein, sonst ignoriert die Mühle kleine Änderungen.
4. Setze **Disc Distance lower limit** etwas unter deinen Mahlgrad. Feiner kann sie sich dann nicht stellen.

Ein blaues Kettensymbol am Rezept zeigt, dass GbS an ist. Die beiden letzten Einstellungen bietet nicht jede
Mühle an.

**So benutzt du es**

1. **An der Mühle:** Mahle mit diesem Rezept. Drück danach den Drehknopf **noch nicht**, auch wenn sie dich
   dazu auffordert.
2. **An der Roxy:** Mach deinen Bezug wie immer und probiere ihn.
3. **In der Roxy Home App:** Öffne den Bezug, gib unter **Tipp & Details** den Geschmack an und tippe auf
   **Tipp holen**.
4. Nennt der Tipp einen neuen Mahlgrad, tippe auf den Knopf **an Mühle senden** darunter.
5. **An der Mühle:** Steht in der App „Drück jetzt den Drehknopf an der Mühle“, drück ihn. Du hast dafür zehn
   Minuten. An der Roxy passiert dabei nichts.
6. Nach etwa einer Minute steht beim Tipp, auf welchem Mahlgrad die Mühle steht. Stimmt er nicht, stell ihn
   von Hand ein.

Drückst du den Knopf ohne Auftrag, meldet die App einen Abbruch und die Mühle sollte nichts ändern. Die App
startet nie einen Bezug.

**Wieder ausschalten:** Schalte an der Mühle **Enable GbS** im Rezept und **Enable Xenia** aus, dann in Home
Assistant **Mahlgrad an die Mühle senden**.

Läuft die Roxy Home App nicht, mahlt die Mühle Rezepte mit GbS möglicherweise nicht. Schalte dann **Enable
GbS** im Rezept aus. Außerdem kann es sein, dass die Mühle nicht mehr in den Standby geht.

## Direkter Zugriff und Symbol auf dem Home-Bildschirm

So öffnest du die App ohne die Leisten von Home Assistant. Dort gibt es keine Anmeldung: Jedes Gerät im
Heimnetz kann Bezüge und Rezepte ändern und löschen.

1. **In Home Assistant:** Öffne Einstellungen → Apps → Roxy Home App → Reiter **Konfiguration** und schalte
   **Direkter Zugriff im Heimnetz** ein. Tippe auf **Speichern** und starte die App neu (Reiter **Info** →
   **Neu starten**).
2. Such die IP-Adresse des Raspberry Pi heraus: Einstellungen → System → **Netzwerk**.
3. **Am iPhone oder iPad im selben WLAN:** Öffne in Safari `http://<Adresse des Pi>:8099`, zum Beispiel
   `http://192.168.178.20:8099`.
4. Tippe auf **Teilen** und dann auf **Zum Home-Bildschirm**.

Lädt die Seite nicht, prüfe in der Konfiguration im Kasten **Netzwerk**, ob bei `8099/tcp` die Zahl `8099`
steht. Alte Geräte ab iOS 9 bekommen von selbst eine passende Fassung.

## Weitere Optionen

Beide stehen in Home Assistant unter Einstellungen → Apps → Roxy Home App → Reiter **Konfiguration**.

- **Demo:** spielt einen aufgezeichneten Bezug ab. Demo-Daten liegen getrennt von deinen.
- **Bluetooth-Adresse:** nur bei mehreren Roxys in Reichweite nötig.

Alle Daten bleiben auf dem Raspberry Pi und sind in den Backups von Home Assistant enthalten.

## Wenn etwas nicht klappt

- **„Sucht Roxy“:** Prüfe, ob die Maschine an ist, ob auf einem Handy oder Tablet noch die Roxy-App läuft
  und ob der Raspberry Pi nah genug steht.
- **„Bluetooth ist nicht erreichbar“:** Öffne in Home Assistant Einstellungen → Geräte & Dienste und prüfe,
  ob „Bluetooth“ dort steht und läuft.
- **Die Verbindung bricht ab:** Öffne in der Roxy Home App Einstellungen → „Diagnose“ und tippe auf
  **Protokoll zeigen**. Es zeigt, wann und warum.
- **Werte stimmen nicht:** Ebenfalls unter „Diagnose“ zeigt **Rohdaten zeigen** die Nachrichten der Maschine
  im Original.
- **Kein KI-Tipp:** Die Meldung neben dem Knopf nennt den Grund. Oft hilft ein anderes Modell unter
  Einstellungen → „KI-Tipps“.
- **Die Mühle lässt sich nicht lesen:** Die Meldung steht unter Einstellungen → „Mühle“. Prüfe, ob sie an ist
  und ob sich ihre IP-Adresse im Router geändert hat.
- **Die App startet nicht:** Öffne in Home Assistant Einstellungen → Apps → Roxy Home App → Reiter
  **Protokoll**.

## Hinweis

- Dies ist ein unabhängiges Hobbyprojekt. Es ist mit dem Hersteller der Roxy weder verbunden noch von
  ihm geprüft oder unterstützt. „Roxy“ beschreibt nur, wozu die App passt.
- Das Bluetooth-Protokoll stammt aus [roxy-display](https://github.com/jeurgen/roxy-display). Dessen
  Autor hat dafür nach eigener Angabe den Bluetooth-Verkehr der eigenen Maschine beobachtet und weder
  Firmware noch App dekompiliert oder verändert.
- An die Roxy schreibt die App nichts. Sie ist keine Sicherheitseinrichtung.
- Nutzung auf eigene Gefahr. Ein Firmware-Update der Maschine kann die Verbindung jederzeit unbrauchbar
  machen.
