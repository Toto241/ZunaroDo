# Entwurf fuer die anwaltliche Pruefung der Rechtstexte (Stand 2026-07-02)

> **Internes Arbeitsdokument - wird NICHT mit der App ausgeliefert**
> (docs/ ist in buildozer `source.exclude_dirs`; die ausgelieferten
> Rechtstexte liegen unter `legal/`). Grundlage: Multi-Agent-Review der
> Rechtstexte vom 2026-07-02 (Verstaendlichkeit + Klausel-Risiken,
> Befunde adversarial gegen Wortlaut und Rechtsstand Juli 2026
> verifiziert). Die Formulierungsvorschlaege sind **Entwuerfe eines
> Nicht-Juristen** als Arbeitsgrundlage fuer die Kanzlei - keine
> Rechtsberatung, nicht ungeprueft uebernehmen.

---

## 0. Vorab zu klaerende Grundsatzfragen (blockieren alles Weitere)

### 0.1 Anbieteridentitaet und ladungsfaehige Anschrift  **[KRITISCH]**

"ZunaroDo Open-Source-Projekt" mit `street: Kontakt ausschliesslich
digital` (legal/provider.yml) ist kein Rechtstraeger und keine
Anschrift. Betroffen: §5 DDG (Impressum), Art. 13 Abs. 1 lit. a DSGVO
(Verantwortlicher), Gestaltungshinweis 2 der Muster-Widerrufsbelehrung
(ohne Anschrift keine Musterschutzwirkung, Widerrufsfrist laeuft bis
12 Monate + 14 Tage, §356 Abs. 3 BGB) sowie die DSA-Trader-Verifikation
des Google Play Store (Art. 30/31 DSA: veroeffentlichte Adresse und
Telefonnummer bei Bezahlfunktionen).

**Zu klaeren:** Klarname + ladungsfaehige Anschrift der Privatperson
oder angemietete Impressum-/Geschaeftsadresse. Danach zentral in
`legal/provider.yml` pflegen (Felder `street`/`zip_city`/`phone`) und
in IMPRESSUM(_en).md, DATENSCHUTZ.md §1 und WIDERRUF.md (zweimal:
Belehrung + Musterformular) durchreichen.

### 0.2 Vertriebsmodell und Vertragspartner  **[KRITISCH]**

Die AGB behaupten Vertragsschluss mit "ZunaroDo" (§1, §3), §4 nennt
aber Paddle/Lemon Squeezy als **Merchant of Record** - bei MoR schliesst
der Verbraucher den Kaufvertrag typischerweise mit dem MoR. PAYMENT.md
bestaetigt: Refunds und 14-Tage-Widerruf wickelt der MoR ab. Zusaetzlich
existiert ein implementierter **Google-Play-Billing**-Kaufweg
(services/play_billing_android.py), der in der verbindlichen deutschen
Fassung nirgends vorkommt, waehrend `playstore.yml` derzeit
`in_app_purchases: false` deklariert.

**Zu klaeren:**
1. Rollenverteilung: Lizenz-/Nutzungsvertrag mit dem Anbieter +
   Kaufabwicklung ueber MoR? Dann §1/§3/§4 entsprechend zweistufig
   formulieren und die MoR-AGB mit Fundstelle/Link einbeziehen
   (§305 Abs. 2 BGB) inkl. Rangfolgeregel.
2. Launch-Konfiguration Android: ohne IAP (dann duerfen In-App-Kaufwege
   und Upsell-Buttons auf Android nicht erreichbar sein -
   Anti-Steering-Policy) oder mit Play Billing (dann §4/§5 ergaenzen,
   `in_app_purchases: true`, Widerruf/Erstattung laeuft ueber Google).
3. Widerrufsbelehrung kaufwegspezifisch aufspalten (siehe §6-Entwurf).

---

## 1. Klausel-Neufassungen (Entwuerfe)

### §2 Vertragsgegenstand - Nutzungsmodelle vollstaendig

Ist-Probleme: "drei Nutzungsmodelle" (tatsaechlich fuenf Tiers +
Grandfathered-Bestandsschutz), Free-Beschreibung "2 Module" (real: 2
waehlbare + 4 immer offene Basismodule), Preisanker "Pricing-Seite"
kollidiert mit dem plattformabhaengigen Mobile-Aufschlag (Code:
`MOBILE_PRICE_MARKUP = 0.25`).

**Entwurf §2 Abs. 2:**

> (2) Es bestehen folgende Nutzungsmodelle:
>
> - **Free:** kostenlos; 1 Person, 2 waehlbare Fachmodule zuzueglich
>   der Basisfunktionen (Suche, Notizen, Statistiken, Tagesstruktur);
>   keine KI-Funktionen, kein Mehrgeraete-Sync.
> - **Trial:** 14 Tage kostenloser Pro-Vollzugriff, einmalig je
>   Installation; keine Zahlungsdaten erforderlich; nach Ablauf faellt
>   die Nutzung automatisch auf Free zurueck, ein kostenpflichtiges
>   Abonnement entsteht nicht.
> - **Pro:** kostenpflichtiges Abonnement (monatlich oder jaehrlich),
>   personenabhaengige Preisstaffel.
> - **Pro Familie:** kostenpflichtiges Abonnement zum Pauschalpreis
>   fuer bis zu 5 Personen.
>
> Massgeblich ist der im jeweiligen Vertriebskanal (Checkout bzw.
> App-Store) zum Zeitpunkt der Bestellung angezeigte Preis; die Preise
> koennen sich je Vertriebskanal unterscheiden.

*Anmerkung fuer die Kanzlei:* "einmalig pro Geraet" (Ist-Text) wird
technisch nur pro Installation/Profil durchgesetzt - Formulierung
"je Installation" entspricht der Realitaet. Zu klaeren, ob der
Grandfathered-Bestandsschutz (unbefristeter Lese-Zugriff fuer
Bestandsnutzer) vertraglich abgebildet werden muss.

### §3 Vertragsschluss - realer Kaufflow + Button-Beschriftung

Ist-Probleme: Der beschriebene "Abo abschliessen"-Button existiert so
nicht (realer Flow: In-App-Button -> externer Browser-Checkout beim MoR
-> Lizenz-Token per Mail -> Token-Eingabe in der App); Beschriftung
ohne Zahlungspflicht-Hinweis genuegt §312j Abs. 3 BGB nicht (EuGH
C-249/21 "Fuhrmann-2"; Rechtsfolge §312j Abs. 4: kein Vertrag).

**Entwurf §3 Abs. 2:**

> (2) Der Vertrag ueber die Pro-Nutzung kommt zustande, indem der
> Nutzer im Checkout des Zahlungsdienstleisters den mit
> "zahlungspflichtig bestellen" (oder einer entsprechend eindeutigen
> Formulierung) beschrifteten Button anklickt und zuvor diese AGB und
> die Datenschutzerklaerung akzeptiert. Nach Zahlungseingang erhaelt
> der Nutzer einen Lizenz-Token per E-Mail, dessen Eingabe die
> Pro-Funktionen in der App freischaltet.

*Anmerkung:* Die Checkout-Seite liegt beim MoR - dessen
Button-Beschriftung verifizieren. Zustimmung/Kenntnisbestaetigung fuer
das Widerrufs-Erloeschen muss VOR der Zahlung eingeholt werden (siehe
§6); aktuell fragt `services/activation_flow.py` erst bei der
Token-Eingabe (nach Zahlung) - Flow-Aenderung noetig.

### §5 Laufzeit und Kuendigung - §309 Nr. 9 BGB n.F., Familie, §312k

Ist-Probleme: 12-Monats-Verlaengerung unwirksam (§309 Nr. 9 lit. b BGB
i.d.F. seit 01.03.2022); auch die Monats-Formulierung "Verlaengerung um
einen Monat" ist formal nicht wortlautkonform; "zum Monatsende" passt
nicht zur 30-Tage-Abrechnungsperiode ab Kaufdatum (Code); Pro Familie
ist ungeregelt; kein Kuendigungsbutton-Hinweis (§312k BGB).

**Entwurf §5:**

> (1) Pro-Abonnements (einschliesslich Pro Familie) haben eine
> Erstlaufzeit von einem Monat (Monatsabo) bzw. zwoelf Monaten
> (Jahresabo).
>
> (2) Nach Ablauf der Erstlaufzeit verlaengert sich der Vertrag jeweils
> auf unbestimmte Zeit. Der Nutzer kann den verlaengerten Vertrag
> jederzeit mit einer Frist von einem Monat kuendigen; die Kuendigung
> wird zum Ende der jeweils laufenden Abrechnungsperiode wirksam.
>
> (3) Die Kuendigung ist moeglich ueber die Kuendigungsschaltflaeche
> auf unserer Website [URL], ueber das Kundenportal des
> Zahlungsdienstleisters, bei Kauf ueber Google Play ueber die
> Play-Store-Aboverwaltung, oder in Textform per E-Mail an
> [Support-Adresse].
>
> (4) Grace-Period: [Ist-Text unveraendert uebernehmen - deckt sich mit
> dem Code, GRACE_PERIOD_DAYS = 7]

*Anmerkungen:* (a) §312k-Kuendigungsbutton auf der Website ist zu
implementieren, sobald dort der Abo-Abschluss angeboten wird -
Anwendbarkeit bei reinem MoR-/Play-Vertrieb bitte klaeren.
(b) Sicherstellen, dass `manage_url` (Kundenportal-Link) bei jedem
Pro-Abo gesetzt wird - `services/license_ui.py` erlaubt derzeit leer.
(c) Abrechnungslogik bei Paddle/Lemon/Play auf das Modell "unbestimmte
Zeit + Monatsfrist" abgleichen.

### §8 Haftung - §309 Nr. 7 lit. a BGB + Kardinalpflicht-Definition

Ist-Probleme: keine Ausnahme fuer Leben/Koerper/Gesundheit; pauschaler
Ausschluss in Abs. 3 erfasst dem Wortlaut nach auch grobe
Fahrlaessigkeit; "wesentliche Vertragspflicht" undefiniert
(Transparenzgebot); Kollision mit zwingenden §§327 ff. BGB.

**Entwurf §8:**

> (1) Der Anbieter haftet unbeschraenkt fuer Vorsatz und grobe
> Fahrlaessigkeit, fuer die schuldhafte Verletzung von Leben, Koerper
> oder Gesundheit, nach den Vorschriften des Produkthaftungsgesetzes
> sowie im Umfang einer vom Anbieter uebernommenen Garantie.
>
> (2) Bei leicht fahrlaessiger Verletzung einer wesentlichen
> Vertragspflicht (d.h. einer Pflicht, deren Erfuellung die
> ordnungsgemaesse Durchfuehrung des Vertrags ueberhaupt erst
> ermoeglicht und auf deren Einhaltung der Nutzer regelmaessig
> vertrauen darf) ist die Haftung auf den vertragstypischen,
> vorhersehbaren Schaden begrenzt. Im Uebrigen ist die Haftung fuer
> leichte Fahrlaessigkeit ausgeschlossen.
>
> (3) Die gesetzlichen Rechte des Nutzers bei Maengeln digitaler
> Produkte (§§327 ff. BGB) bleiben von den vorstehenden Regelungen
> unberuehrt.

*Anmerkung:* Die bisherige Spiegelstrich-Liste (Datenverluste,
Cloud-Dienste, Fehlbedienung) ersatzlos streichen oder als
unverbindliche Klarstellung UNTER den Vorbehalt von Abs. 1-3 stellen.

### NEU: § Gewaehrleistung und Aktualisierungen (§§327 ff. BGB)

Fehlt bisher komplett (zwingendes Recht seit 01.01.2022,
Abweichungsverbot §327h BGB; Aktualisierungspflicht §327f BGB).

**Entwurf:**

> (1) Fuer Maengel der App gelten die gesetzlichen Vorschriften ueber
> Vertraege ueber digitale Produkte (§§327 ff. BGB).
>
> (2) Der Anbieter stellt waehrend des Bereitstellungszeitraums
> (Pro-Abonnement: Vertragslaufzeit; Free: der nach §327f BGB
> massgebliche Zeitraum) die Aktualisierungen bereit, die fuer den
> Erhalt der Vertragsgemaessheit der App erforderlich sind
> (insbesondere Sicherheitsupdates), und informiert den Nutzer
> hierueber ueber die Update-Mechanismen des jeweiligen App-Stores.

### §9 Aenderungen - BGH-konforme Aenderungsklausel

Ist-Problem: unbegrenzte Zustimmungsfiktion (BGH XI ZR 26/20).

**Entwurf §9:**

> (1) Der Anbieter kann diese AGB mit Wirkung fuer die Zukunft aendern,
> soweit die Aenderung erforderlich ist, um sie an eine geaenderte
> Rechtslage oder Rechtsprechung anzupassen, neu eingefuehrte
> Funktionen abzubilden oder Regelungsluecken zu schliessen, und das
> vertragliche Gleichgewicht dadurch nicht zu Lasten des Nutzers
> verschoben wird. Aenderungen des Leistungsumfangs zum Nachteil des
> Nutzers oder der Preise sind auf diesem Weg ausgeschlossen und
> beduerfen der ausdruecklichen Zustimmung des Nutzers.
>
> (2) Aenderungen werden mindestens sechs Wochen vor Inkrafttreten in
> Textform angekuendigt. Widerspricht der Nutzer nicht bis zum
> Inkrafttreten, gelten die geaenderten AGB als angenommen; auf diese
> Folge sowie auf das Recht, den Vertrag bis zum Inkrafttreten
> kostenlos und fristlos zu kuendigen (Sonderkuendigungsrecht), wird in
> der Ankuendigung gesondert hingewiesen.

### §6 / WIDERRUF.md - Abgrenzung Abs. 4/Abs. 5 und Kaufwege

Ist-Probleme: (a) Erloeschen wird auf §356 Abs. 5 BGB (digitale
Inhalte) gestuetzt; ein laufendes Abo mit fortlaufender Bereitstellung
ist eher eine digitale Dienstleistung (§356 Abs. 4 BGB: Erloeschen erst
bei vollstaendiger Erbringung, anteiliger Wertersatz nach §357a BGB) -
**Einordnung bitte anwaltlich entscheiden**. (b) Der reale Kaufflow
holt die Zustimmung erst NACH Zahlung ein (Token-Eingabe) und die
Token-Mail ist keine Bestaetigung i.S.d. §312f Abs. 3 BGB mit
Wiedergabe der Zustimmung - das behauptete Erloeschen traete im Zweifel
nie ein. (c) Widerrufsadressat je Kaufweg: MoR (Paddle/Lemon) bzw.
Google - die aktuelle Belehrung nennt nur den Anbieter und bietet den
Postweg ohne Postanschrift an. (d) "Lieferkosten"-Passus aus dem
Warenmuster bei rein digitaler Leistung pruefen (Musterschutz vs.
Verstaendlichkeit).

**Vorschlag Struktur:** je Kaufweg eine Belehrungsvariante ausliefern
(Direktkauf/MoR-Checkout vs. Google Play) und in der App die zum
Kaufweg passende anzeigen; Zustimmung + Kenntnisbestaetigung als
Pflicht-Checkboxen VOR dem Checkout-Redirect; Bestaetigungs-Mail um die
Vertragsbestaetigung nach §312f Abs. 3 BGB inkl. Wiedergabe der
Zustimmung ergaenzen.

---

## 2. Weitere offene Punkte fuer die Kanzlei (Kurzliste)

1. **BFSG** (seit 28.06.2025): Greift die Kleinstunternehmen-Ausnahme
   (§3 Abs. 3 BFSG) fuer den App-Vertrieb? (Einschaetzung: ja, aber
   unsicher.)
2. **§312k Kuendigungsbutton**: Pflicht bei MoR-Checkout ueber die
   eigene Website? Wer muss den Button vorhalten - Anbieter oder MoR?
3. **Steuern/USt**: Kleinunternehmerregelung (§19 UStG) vs.
   MoR-Konstellation und Play-Store-Verkaeufe - mit Steuerberater.
4. **E-Commerce-Pflichtinfos** (Art. 246c EGBGB): Vertragstextspeicherung,
   Vertragssprache, Korrekturmoeglichkeiten - derzeit nirgends geregelt.
5. **Telefonnummer** fuer Play-Trader-Verifikation (DSA) beschaffen
   (VoIP genuegt vermutlich).
6. **DPF-Zertifizierung von Google** vor Launch verifizieren
   (Aussage in DATENSCHUTZ.md §4.1).

## 3. Bereits umgesetzt (redaktionelle Fixes, PR vom 2026-07-02)

- EU-ODR-Verweis entfernt (Plattform seit 20.07.2025 abgeschaltet),
  VSBG-Satz vereinheitlicht ("weder verpflichtet noch bereit").
- Falsches Normzitat "§7 Abs. 1 DDG" neutralisiert.
- Interne Redaktionsvermerke aus allen ausgelieferten Rechtstexten
  entfernt.
- AGB_en.md spiegelt jetzt alle 10 Paragraphen der verbindlichen
  deutschen Fassung (inkl. Widerruf, Haftung, Aenderungsklausel,
  Laufzeit/Verlaengerung) mit identischer Nummerierung.
- DATENSCHUTZ.md: Gemini-Drittlandtransfer (USA/DPF), Rechtsgrundlagen
  fuer optionale Dienste inkl. Widerrufshinweis, Google Play Billing
  als Zahlungsweg, Aufbewahrungsfristen (§147 AO statt "10 Jahre
  handelsrechtlich"), In-App-Exportpfad statt CLI-Verweis,
  hervorgehobenes Art.-21-Widerspruchsrecht, Freiwilligkeit der
  Bereitstellung.
- Branding-Rest "/ Alltagshelfer" aus AGB und Widerrufsformular
  entfernt; Datei-/README-Verweise durch verbraucherlesbare Verweise
  ersetzt.
