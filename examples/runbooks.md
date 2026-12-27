# Diagnose an der Prüfstation

## CAM-104 | Bild fehlt nach Lichtschranke
Triggerflanke und Zeitstempel im Kameraprotokoll vergleichen. Mit gespeicherter Testsequenz die Bildankunft prüfen.

## CAM-115 | Unscharfes Referenzbild
Kontrast der Referenzkante gegen die zuletzt freigegebene Fokusreihe auswerten. Bildserie mit identischem Muster vergleichen.

## CAM-128 | Glanzstelle im Hellfeld
Histogramm der weißen Referenzfläche und Belichtungsprofil für das Hellfeld vergleichen. Glanzzone als eigenen Ausschnitt auswerten.

## CAM-139 | Doppelbelichtung pro Takt
Pulsabstand im aufgezeichneten Signal mit der Entprellzeit abgleichen. Sequenznummern auf doppelte Aufnahme prüfen.

## CAL-201 | Geometrische Abweichung
Gespeicherte Kalibrierpunkte mit den Sollpositionen der Referenzplatte überlagern. Verzeichnung am Bildrand untersuchen.

## CAL-216 | Falsche Maßeinheit
Einheit der gespeicherten Maßstabstabelle mit der Einheit des Exportformats abgleichen. Umrechnung am Referenzteil nachvollziehen.

## PLC-307 | Quittung bleibt aus
Aufgezeichnete Anforderung und Quittierungsbit über denselben SPS-Zyklus legen. Sequenzzähler im Busmitschnitt vergleichen.

## PLC-312 | Veraltete Rückmeldung
Teilkennung des Prüfauftrags und des Antworttelegramms gemeinsam auswerten. Erste Abweichung der Zähler markieren.

## NET-403 | Uhren laufen auseinander
Zeitquelle beider Geräte in den Diagnoseprotokollen vergleichen. Offsetverlauf zum selben Messzeitpunkt prüfen.

## NET-421 | Unvollständige Pakete
Paketnummern im aufgezeichneten Bildstrom auf Lücken prüfen. Verlustzähler der Netzwerkschnittstelle gegenüberstellen.

## DB-501 | Verbindungspool erschöpft
Belegungsdauer der Datenbanksitzungen auswerten. Offene Transaktionen im archivierten Ablauf mit der Poolgröße vergleichen.

## DB-518 | Doppelter Prüfschlüssel
Schlüssel aus Los und Teilnummer in beiden Exportereignissen vergleichen. Wiederholbarkeit mit einem isolierten Datenbestand prüfen.

## OCR-610 | Zeichen verwechselt
Zeichenvorrat der OCR mit dem freigegebenen Nummernformat vergleichen. Ausschnitt der Gravur zur Nachprüfung anzeigen.

## OCR-627 | Beschnitt der Gravur
Position der Gravur mit dem gespeicherten OCR-Fenster überlagern. Randabstand am Referenzbild messen.

## ML-703 | Veränderte Eingabeverteilung
Histogramme der Trainingsbilder und der aktuellen Charge vergleichen. Abweichungen nach Beleuchtungsprofil getrennt auswerten.

## ML-714 | Zu viele Gutteile abgelehnt
Konfusionsmatrix auf dem freigegebenen Gutteilsatz prüfen. Entscheidungsgrenze und Modellversion mit dem Referenzlauf vergleichen.

## CI-811 | Instabiler Wiederholungstest
Zufallsstartwert und Reihenfolge der Testfälle im Bericht vergleichen. Test mit identischen Eingabedaten isoliert wiederholen.

## CI-836 | Referenzdatei fehlt
Manifest des Testpakets gegen die Liste der Referenzbilder prüfen. Artefaktkennung mit dem erfolgreichen Lauf abgleichen.
