# Datenschutzerklaerung

Diese Erklaerung beschreibt die Datenverarbeitung der lokal-first App
ZunaroDo.

---

## 1. Verantwortlicher

Verantwortlicher fuer die Datenverarbeitung im Sinne der DSGVO ist:

**ZunaroDo**
Open-Source-Projekt: <https://github.com/Toto241/ZunaroDo>
E-Mail: torsteneppmann@googlemail.com

## 2. Grundsatz - Lokale Datenhaltung

ZunaroDo ist eine **lokal laufende Anwendung**. Alle Nutzdaten
(Vertraege, Termine, Familie, Finanzen, Notizen) werden ausschliesslich
auf dem Geraet des Nutzers in einer SQLite-Datenbank gespeichert -
optional verschluesselt mit SQLCipher (siehe README).

Eine Uebertragung an unsere Server findet **nicht** statt, soweit nicht
ausdruecklich konfiguriert (siehe Punkt 4 - optionale Cloud-Dienste).

## 3. Welche Daten verarbeitet werden

| Datenart | Wo | Zweck | Rechtsgrundlage |
| --- | --- | --- | --- |
| Vertraege, Termine, Finanzen, Familie, Kontakte | lokal | Kernfunktion der App | Art. 6 Abs. 1 lit. b DSGVO (Vertrag) |
| Crash-Logs (`logs/`) | lokal | Fehlersuche | Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse) |
| Lizenz-Token (signiert) | lokal | Pro-Aktivierung | Art. 6 Abs. 1 lit. b DSGVO |
| Zahlungsdaten | beim Bezahldienstleister | Abwicklung | Art. 6 Abs. 1 lit. b DSGVO |

## 4. Optionale Cloud-Dienste

Folgende Dienste sind standardmaessig **deaktiviert** und werden nur
nach ausdruecklicher Konfiguration durch den Nutzer aktiv:

### 4.1 Google Gemini (KI-Assistent)
Wenn `GOOGLE_API_KEY` gesetzt ist, werden die Nutzer-Eingaben an die
Chat-Funktion an Google uebertragen (Vertragspartner: Google Ireland
Ltd., Dublin; die Verarbeitung erfolgt auch auf Servern der Google LLC
in den USA). Rechtsgrundlage ist Ihre Einwilligung (Art. 6 Abs. 1
lit. a DSGVO), die Sie durch das aktive Setzen des API-Keys erteilen
und jederzeit durch Entfernen der Konfiguration widerrufen koennen.
Die Uebermittlung in die USA stuetzt sich auf den Angemessenheits-
beschluss zum EU-US Data Privacy Framework (Art. 45 DSGVO), unter dem
Google zertifiziert ist.
Datenschutzerklaerung: <https://policies.google.com/privacy>.

### 4.2 Mehrgeraete-Sync
Sync-Daten werden entweder in einem geteilten Ordner (Dropbox/OneDrive
- jeweils eigener Datenschutzhinweis des Anbieters) oder zu einem
selbst gehosteten HTTP/HTTPS-Sync-Server gespiegelt. Ohne Konfiguration
findet keine Synchronisation statt. Rechtsgrundlage ist Ihre
Einwilligung (Art. 6 Abs. 1 lit. a DSGVO) durch aktive Einrichtung des
Sync; jederzeit widerrufbar durch Deaktivieren der Synchronisation.

### 4.3 IMAP-Mail-Import
Wenn `ALLTAGSHELFER_IMAP_*` konfiguriert ist, werden Mails vom
angegebenen Server abgerufen und lokal in Vorschlaege umgewandelt.
Anmeldedaten verbleiben auf dem Endgeraet. Rechtsgrundlage ist Ihre
Einwilligung (Art. 6 Abs. 1 lit. a DSGVO) durch aktive Konfiguration;
jederzeit widerrufbar durch Entfernen der Zugangsdaten.

### 4.4 Bezahldienstleister (Lizenz-Aktivierung)
Fuer den Erwerb einer Pro-Lizenz kann der Anbieter Paddle oder Lemon
Squeezy als Merchant of Record nutzen. Dort gilt deren jeweilige
Datenschutzerklaerung:
- Paddle: <https://www.paddle.com/legal/privacy>
- Lemon Squeezy: <https://www.lemonsqueezy.com/privacy>

Beim Kauf ueber Google Play uebernimmt Google (Google Ireland Ltd.
bzw. Google Commerce Ltd.) die Zahlungsabwicklung; es gilt die
Google-Datenschutzerklaerung: <https://policies.google.com/privacy>.

Wir erhalten vom Bezahldienstleister bzw. von Google Play: Kunden-ID,
Abo-Status, Ablaufdatum - keine Zahlungsdaten (Kontonummern,
Kreditkarten) und keine Rechnungsanschrift.

## 5. KI-Verarbeitung (Gemini)

Bei aktivem Gemini werden folgende Daten an Google uebertragen:
- die konkrete Nutzer-Anfrage im Chat
- ggf. zusammengefasster Kontext aus der App (z.B. anstehende Termine)

Die App **uebertraegt nicht automatisch**:
- die gesamte DB
- Vertragsdetails ohne ausdrueckliche Anfrage
- Klartextfelder von Mails ausser im Posteingangs-Modul

Empfehlung: Wenn Sie keine Cloud-KI wollen, lassen Sie `GOOGLE_API_KEY`
ungesetzt - die App laeuft dann im Offline-Modus mit regelbasiertem
Router.

## 6. Cookies, Tracking, Werbung

Die App setzt **keine Cookies**, sendet **keine Telemetrie** und
zeigt **keine Werbung** an. Affiliate-Empfehlungen im Vertragsmodul
sind statische Links ohne Tracking-Parameter.

## 7. Ihre Rechte (Art. 15 - 22 DSGVO)

Sie haben das Recht auf:
- **Auskunft** (Art. 15): Was haben wir ueber Sie gespeichert?
- **Berichtigung** (Art. 16): Korrektur falscher Daten.
- **Loeschung** (Art. 17): Loeschung Ihrer Daten. Die App bietet einen
   vollstaendigen In-App-Loeschpfad: **"Mehr" -> "Alle Daten loeschen"**
   leert die lokale Datenbank und alle App-Verzeichnisse unwiderruflich
   (es gibt kein Server-Konto, daher ist keine serverseitige Loeschung
   noetig). Alternativ entfernt die Deinstallation alle lokalen Daten;
   Lizenz-/Zahlungsdaten loeschen wir auf Anfrage per Mail.
- **Einschraenkung der Verarbeitung** (Art. 18).
- **Datenuebertragbarkeit** (Art. 20): CSV-/JSON-Export ist in der App
   eingebaut (Android: "Mehr" -> "Daten exportieren"; Desktop
   zusaetzlich ueber die Kommandozeile).
- **Beschwerde bei der Aufsichtsbehoerde** (Art. 77).

**Widerspruchsrecht (Art. 21 DSGVO):** Soweit Daten auf Grundlage
berechtigter Interessen verarbeitet werden (lokale Crash-Logs),
koennen Sie dieser Verarbeitung jederzeit widersprechen.

Die Bereitstellung Ihrer Daten ist freiwillig; ohne sie koennen
einzelne Funktionen (z.B. Erinnerungen oder Auswertungen) nicht
genutzt werden.

## 8. Speicherdauer

- Lokale Nutzdaten: bis zur Loeschung durch den Nutzer.
- Lizenz-/Zahlungsbelege: solange gesetzliche (insbesondere
  steuerrechtliche) Aufbewahrungspflichten bestehen (§147 AO,
  derzeit bis zu 8 Jahre fuer Belege). Zahlungsdaten selbst liegen
  beim Bezahldienstleister und unterliegen dessen Fristen.

## 9. Aenderungen dieser Erklaerung

Wir behalten uns vor, diese Datenschutzerklaerung anzupassen, um sie
an geaenderte Rechtslagen oder neue Funktionen anzupassen. Die
jeweils aktuelle Version finden Sie in der App unter
Einstellungen -> Datenschutz.

Stand: 2026-07-02
