# Änderungen

## 1.2.0

- Wartungsmodus, Serverfehler und kurze Ausfälle sperren die App nicht mehr, kein Neustart nötig
- Falsches Passwort: auch nach einem Neustart kein neuer Versuch, bis du die Zugangsdaten änderst
- Abgelaufener Token (Moodle-Standard nach 12 Wochen): die App meldet sich selbst neu an statt "Schnittstelle aus" zu melden
- Klare Meldungen bei falscher Adresse, Zertifikatsfehler, abgeschalteter Schnittstelle und abgelaufenem Token
- Statusseite für Handy, hell und dunkel, mit Hilfe zu jedem Fehler
- Neu: Glossare lesen. Seiten und Buchkapitel heißen wie in Moodle, Kapitel in der richtigen Reihenfolge
- Große Kurse erst als Übersicht, dann abschnittsweise. Gesperrte Inhalte werden markiert
- Dateien: gedrehte Scans, Handyfotos, HEIC, Passwort-PDFs, beschädigte Dateien, Dateien ohne Endung, RTF, Fußnoten in Word, leere Zellen in Excel
- Jeder Aufruf bleibt sicher unter dem Zeitlimit von Home Assistant, lange Dateien kommen in Teilen
- Healthcheck, englische Übersetzung, Icon, alle Pakete fest versioniert
- Streng lesend: Bewertungen entfernt, weil Moodle beim Abruf Einträge anlegt oder Rückmeldungen als gesehen markiert. Status kommt jetzt aus dem Kalender, Rückmeldungen aus den Benachrichtigungen
- Viele Kurse: was rechtzeitig da ist, wird gezeigt
- Getestet gegen echte Moodle-Versionen 4.1, 4.2, 4.3, 4.4, 4.5 und 5.0

## 1.1.0

- Neu: Überblick, Suche, Fristen mit Quizzen, Ankündigungen, Benachrichtigungen, Bewertungen und Rückmeldungen
- Liest jetzt auch Excel, OpenOffice, altes Word und Bilder in Word-Dateien
- Findet Dateien und Links, die direkt im Text einer Aufgabe stecken
- Statusseite in Home Assistant mit Hilfe für die Anmeldung über SSO
- Schneller durch Zwischenspeicher, feste Liste erlaubter Abfragen (alle nur lesend)

## 1.0.0

- Erste Version
