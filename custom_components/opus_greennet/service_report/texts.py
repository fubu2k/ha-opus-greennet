"""Texts of the service report, in English and German.

They are written for somebody who does not know this installation: the support of
the manufacturer, an electrician or a developer of the gateway.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from ..config_backup.texts import LANGUAGE

ENGLISH: Final[Mapping[str, str]] = {
    "file": "Service-package",
    "title": "Service package OPUS GreenNet",
    "page_line": "Service package of {date}",
    "part_overview": "Part 1: Overview for support and electricians",
    "part_technical": "Part 2: Technical details for the developers of the gateway",
    "problem": "What it is about",
    "no_problem": "No description was given.",
    "contact": "Contact",
    "created": "Created",
    "gateway": "Gateway",
    "gateway_id": "Gateway ID",
    "firmware": "Firmware",
    "devices": "Devices",
    "state": "Connection",
    "state_ok": "The gateway answers",
    "state_starting": "Home Assistant is still connecting",
    "state_unavailable": "The gateway does not answer",
    "state_login": "The gateway refuses the login",
    "state_setup_failed": "Home Assistant could not set up the gateway",
    "state_failed": "The check of the gateway did not work",
    "state_empty": "The gateway sent an empty device list",
    "id_hint": (
        "Of the gateway ID only the end is given: on older gateways the whole ID is "
        "the factory password. If support needs it, please ask the owner."
    ),
    "not_checked": (
        "The gateway gave no device list for this report. What follows is what Home "
        "Assistant last knew. It is not rated."
    ),
    "no_connection": (
        "Home Assistant has no connection to the gateway since its last start. So "
        "there is nothing to say about devices, reception and firmware."
    ),
    "affected": "Affected devices",
    "stands_out": "What stands out",
    "nothing": "Nothing stands out at any device.",
    "rated_by": (
        "Rated by the Home Assistant integration “Opus GreenNet Bridge”, not by the "
        "manufacturer. Actuators count as weak from {actuator} dBm on, everything "
        "else below {sensor} dBm."
    ),
    "ticked_off": "The owner called {count} more notes fine, see part 2.",
    "products": "Installed products",
    "repeaters": "Devices working as repeater",
    "none": "None known",
    "unknown": "unknown",
    "device": "Device",
    "room": "Room",
    "finding": "What stands out there",
    "article": "Article number",
    "product": "Product",
    "count": "Number",
    "software": "Software",
    "hardware": "Hardware",
    "device_id": "Device ID",
    "product_id": "Product ID",
    "profile": "Profile (EEP)",
    "status": "Result",
    "status_problem": "Problem",
    "status_attention": "Worth a look",
    "status_unknown": "Too little data",
    "status_ok": "All right",
    "status_none": "Not checked",
    "last_contact": "Last contact",
    "last_value": "Last value",
    "reception": "Reception",
    "reception_direct": "direct {dbm} dBm",
    "reception_repeater": "through a repeater {dbm} dBm",
    "reception_last": "last value {dbm} dBm",
    "reception_note": (
        "Direct and through a repeater: median of the last 7 days, as counted by "
        "Home Assistant. Behind a repeater the value is that of the repeater. “Last "
        "value” can be either."
    ),
    "installation": "Gateway and connection",
    "application": "Application",
    "api": "API version",
    "os": "Operating system",
    "frequency": "Frequency",
    "uptime": "Running time of the gateway service",
    "uptime_value": "{days} d {hours} h",
    "received": "Telegrams received",
    "average": "Average strength",
    "access": "Access",
    "access_legacy": "HTTP with basic authentication",
    "access_webui2026": "HTTPS with token (WebUI 2026)",
    "outages": "Outages since the start of Home Assistant",
    "reconnects": "Event stream connected again",
    "limits": "Event stream refused (too many)",
    "integration": "Integration",
    "services": "Services of the gateway",
    "service": "Service",
    "version": "Version",
    "running": "State",
    "activated": "Activated",
    "yes": "yes",
    "no": "no",
    "hardware_list": "Hardware of the gateway",
    "failures": "Failed radio operations",
    "failures_note": (
        "{failed} of the last {total} radio operations failed, as Home Assistant saw "
        "them. The newest {shown} are listed. The list starts again with every start "
        "of Home Assistant."
    ),
    "no_requests": "Home Assistant has sent nothing by radio yet.",
    "home_assistant": "Home Assistant",
    "no_failures": "None of the last {total} radio operations failed.",
    "time": "Time",
    "request": "Operation",
    "answer": "Answer",
    "duration": "Duration",
    "all_devices": "All devices",
    "details": "{name}: data",
    "details_failed": "The gateway gave no details of this device.",
    "other_settings": "Settings without a known meaning, value left out: {names}",
    "link_own_gateway": "this gateway",
    "link_other_gateway": "another gateway",
    "link_unknown": "unknown device",
    "channel": "channel {channel}",
    "switched_by": "Switched by",
    "reports_to": "Reports to",
    "days": "Reception by day",
    "day": "Day",
    "direct": "Direct",
    "repeated": "Through a repeater",
    "strengths": "{median} dBm ({weakest} to {strongest}, {count} telegrams)",
    "log": "Radio log",
    "log_none": "The gateway gave no radio log for this device.",
    "log_empty": "No telegram since the last restart of the gateway.",
    "log_note": (
        "The newest {shown} of {total} telegrams since {since}. Values of functions "
        "this integration does not know are left out."
    ),
    "direction": "Direction",
    "sent": "sent",
    "heard": "received",
    "way": "Way",
    "way_0": "direct",
    "way_1": "1 repeater",
    "way_2": "2 repeaters",
    "content": "Content",
    "session": "remote management: {result}",
    "output": "output {channel}",
    "accepted": "ticked off by the owner",
    "footer": (
        "This report holds no passwords, keys or security codes. It does hold names "
        "and rooms of the devices, and for the affected ones when they were switched."
    ),
    "find_not_listed": "The gateway no longer knows this device.",
    "find_not_added": "Home Assistant has not added this device yet.",
    "find_reception_unusable": "Reception too weak ({dbm} dBm)",
    "find_reception_weak": "Weak reception ({dbm} dBm)",
    "find_reception_by_repeater": (
        "Weak directly ({dbm} dBm), good through a repeater ({repeater_dbm} dBm)"
    ),
    "find_silent": "Nothing heard for {days} days",
    "find_gateway_link_missing": "The link to the gateway is missing in the device",
    "find_link_deleted": "Linked to a deleted device (ID ends in {id_end})",
    "find_link_unknown": (
        "Linked to a device the gateway does not know (ID ends in {id_end})"
    ),
    "find_holding_time_shorter_than_travel_time": (
        "Maximum holding time ({larger} s) shorter than the travel time ({smaller} s)"
    ),
    "find_travel_time_shorter_than_rotation_time": (
        "Travel time ({larger} s) shorter than the rotation time ({smaller} s)"
    ),
    "find_cleaning_time_shorter_than_run_on_time": (
        "Timer for a long press ({larger} s) shorter than the normal one ({smaller} s)"
    ),
    "find_switch_off_warning_longer_than_run_on_time": (
        "Switch-off warning ({smaller} s) longer than the timer ({larger} s)"
    ),
    "find_upper_limit_below_lower_limit": (
        "Upper dimming limit ({larger} %) below the lower one ({smaller} %)"
    ),
    "find_battery_low": "The device reports a low battery",
    "find_device_fault": "The device reports a fault",
    "find_device_notice": (
        "The device reports something unusual, for example a power failure"
    ),
}

GERMAN: Final[Mapping[str, str]] = {
    "file": "Servicepaket",
    "title": "Servicepaket OPUS GreenNet",
    "page_line": "Servicepaket vom {date}",
    "part_overview": "Teil 1: Übersicht für Support und Elektriker",
    "part_technical": "Teil 2: Technische Details für die Entwickler des Gateways",
    "problem": "Worum es geht",
    "no_problem": "Es wurde keine Beschreibung angegeben.",
    "contact": "Kontakt",
    "created": "Erstellt",
    "gateway": "Gateway",
    "gateway_id": "Gateway-ID",
    "firmware": "Firmware",
    "devices": "Geräte",
    "state": "Verbindung",
    "state_ok": "Das Gateway antwortet",
    "state_starting": "Home Assistant verbindet sich noch",
    "state_unavailable": "Das Gateway antwortet nicht",
    "state_login": "Das Gateway lehnt die Anmeldung ab",
    "state_setup_failed": "Home Assistant konnte das Gateway nicht einrichten",
    "state_failed": "Die Prüfung des Gateways hat nicht geklappt",
    "state_empty": "Das Gateway hat eine leere Geräteliste geschickt",
    "id_hint": (
        "Von der Gateway-ID steht hier nur das Ende: Bei älteren Gateways ist die "
        "ganze ID das Werkspasswort. Braucht der Support sie, bitte beim Betreiber "
        "nachfragen."
    ),
    "not_checked": (
        "Das Gateway hat für diesen Bericht keine Geräteliste geliefert. Es folgt, "
        "was Home Assistant zuletzt wusste, ohne Bewertung."
    ),
    "no_connection": (
        "Home Assistant hat seit seinem letzten Start keine Verbindung zum Gateway. "
        "Zu Geräten, Empfang und Firmware lässt sich deshalb nichts sagen."
    ),
    "affected": "Betroffene Geräte",
    "stands_out": "Was auffällt",
    "nothing": "Bei keinem Gerät fällt etwas auf.",
    "rated_by": (
        "Bewertet von der Home-Assistant-Integration „Opus GreenNet Bridge“, nicht "
        "vom Hersteller. Aktoren gelten ab {actuator} dBm als schwach, alles andere "
        "unter {sensor} dBm."
    ),
    "ticked_off": (
        "{count} weitere Hinweise hat der Betreiber als ok abgehakt, siehe Teil 2."
    ),
    "products": "Verbaute Produkte",
    "repeaters": "Geräte, die als Repeater arbeiten",
    "none": "Keine bekannt",
    "unknown": "unbekannt",
    "device": "Gerät",
    "room": "Raum",
    "finding": "Was dort auffällt",
    "article": "Artikelnummer",
    "product": "Produkt",
    "count": "Anzahl",
    "software": "Software",
    "hardware": "Hardware",
    "device_id": "Geräte-ID",
    "product_id": "Produkt-ID",
    "profile": "Profil (EEP)",
    "status": "Ergebnis",
    "status_problem": "Problem",
    "status_attention": "Auffällig",
    "status_unknown": "Zu wenig Daten",
    "status_ok": "In Ordnung",
    "status_none": "Nicht geprüft",
    "last_contact": "Letzter Kontakt",
    "last_value": "Letzter Wert",
    "reception": "Empfang",
    "reception_direct": "direkt {dbm} dBm",
    "reception_repeater": "über Repeater {dbm} dBm",
    "reception_last": "zuletzt {dbm} dBm",
    "reception_note": (
        "Direkt und über Repeater: Median der letzten 7 Tage, gezählt von Home "
        "Assistant. Hinter einem Repeater ist es der Wert des Repeaters. „Letzter "
        "Wert“ kann beides sein."
    ),
    "installation": "Gateway und Verbindung",
    "application": "Anwendung",
    "api": "API-Version",
    "os": "Betriebssystem",
    "frequency": "Frequenz",
    "uptime": "Laufzeit des Gateway-Dienstes",
    "uptime_value": "{days} d {hours} h",
    "received": "Empfangene Telegramme",
    "average": "Mittlere Stärke",
    "access": "Zugriff",
    "access_legacy": "HTTP mit Basic-Anmeldung",
    "access_webui2026": "HTTPS mit Token (WebUI 2026)",
    "outages": "Ausfälle seit dem Start von Home Assistant",
    "reconnects": "Ereignis-Stream neu verbunden",
    "limits": "Ereignis-Stream abgelehnt (zu viele)",
    "integration": "Integration",
    "services": "Dienste des Gateways",
    "service": "Dienst",
    "version": "Version",
    "running": "Zustand",
    "activated": "Aktiviert",
    "yes": "ja",
    "no": "nein",
    "hardware_list": "Hardware des Gateways",
    "failures": "Fehlgeschlagene Funk-Vorgänge",
    "failures_note": (
        "{failed} der letzten {total} Funk-Vorgänge von Home Assistant sind "
        "fehlgeschlagen. Hier stehen die neuesten {shown}. Mit jedem Start von Home "
        "Assistant beginnt die Liste neu."
    ),
    "no_requests": "Home Assistant hat noch nichts gefunkt.",
    "home_assistant": "Home Assistant",
    "no_failures": (
        "Von den letzten {total} Funk-Vorgängen von Home Assistant ist keiner "
        "fehlgeschlagen."
    ),
    "time": "Zeit",
    "request": "Vorgang",
    "answer": "Antwort",
    "duration": "Dauer",
    "all_devices": "Alle Geräte",
    "details": "{name}: Daten",
    "details_failed": "Das Gateway hat zu diesem Gerät keine Details geliefert.",
    "other_settings": (
        "Einstellungen ohne bekannte Bedeutung, Wert weggelassen: {names}"
    ),
    "link_own_gateway": "dieses Gateway",
    "link_other_gateway": "anderes Gateway",
    "link_unknown": "unbekanntes Gerät",
    "channel": "Kanal {channel}",
    "switched_by": "Geschaltet von",
    "reports_to": "Meldet an",
    "days": "Empfang je Tag",
    "day": "Tag",
    "direct": "Direkt",
    "repeated": "Über Repeater",
    "strengths": "{median} dBm ({weakest} bis {strongest}, {count} Telegramme)",
    "log": "Funkverlauf",
    "log_none": "Das Gateway hat zu diesem Gerät keinen Funkverlauf geliefert.",
    "log_empty": "Seit dem letzten Neustart des Gateways kam kein Telegramm.",
    "log_note": (
        "Die neuesten {shown} von {total} Telegrammen seit {since}. Werte von "
        "Funktionen, die diese Integration nicht kennt, sind weggelassen."
    ),
    "direction": "Richtung",
    "sent": "gesendet",
    "heard": "empfangen",
    "way": "Weg",
    "way_0": "direkt",
    "way_1": "1 Repeater",
    "way_2": "2 Repeater",
    "content": "Inhalt",
    "session": "Fernwartung: {result}",
    "output": "Ausgang {channel}",
    "accepted": "vom Betreiber abgehakt",
    "footer": (
        "Dieser Bericht enthält keine Passwörter, Schlüssel oder Sicherheitscodes. "
        "Er enthält Namen und Räume der Geräte und bei den betroffenen auch, wann sie "
        "geschaltet wurden."
    ),
    "find_not_listed": "Das Gateway kennt dieses Gerät nicht mehr.",
    "find_not_added": "Home Assistant hat dieses Gerät noch nicht übernommen.",
    "find_reception_unusable": "Empfang zu schwach ({dbm} dBm)",
    "find_reception_weak": "Schwacher Empfang ({dbm} dBm)",
    "find_reception_by_repeater": (
        "Direkt schwach ({dbm} dBm), über Repeater gut ({repeater_dbm} dBm)"
    ),
    "find_silent": "Seit {days} Tagen nichts gehört",
    "find_gateway_link_missing": "Im Gerät fehlt die Verknüpfung zum Gateway",
    "find_link_deleted": (
        "Mit einem gelöschten Gerät verknüpft (ID endet auf {id_end})"
    ),
    "find_link_unknown": (
        "Mit einem Gerät verknüpft, das das Gateway nicht kennt (ID endet auf {id_end})"
    ),
    "find_holding_time_shorter_than_travel_time": (
        "Maximale Haltezeit ({larger} s) kürzer als die Fahrzeit ({smaller} s)"
    ),
    "find_travel_time_shorter_than_rotation_time": (
        "Fahrzeit ({larger} s) kürzer als die Rotationszeit ({smaller} s)"
    ),
    "find_cleaning_time_shorter_than_run_on_time": (
        "Timer für langen Druck ({larger} s) kürzer als der normale ({smaller} s)"
    ),
    "find_switch_off_warning_longer_than_run_on_time": (
        "Abschaltwarnung ({smaller} s) länger als der Timer ({larger} s)"
    ),
    "find_upper_limit_below_lower_limit": (
        "Oberes Dimmlimit ({larger} %) unter dem unteren ({smaller} %)"
    ),
    "find_battery_low": "Das Gerät meldet eine schwache Batterie",
    "find_device_fault": "Das Gerät meldet eine Störung",
    "find_device_notice": (
        "Das Gerät meldet etwas Ungewöhnliches, zum Beispiel einen Stromausfall"
    ),
}


def say(key: str, /, **values: object) -> str:
    """Return a text in the language of the request, with its values."""
    text = (GERMAN if LANGUAGE.get() == "de" else ENGLISH)[key]
    return text.format(**values) if values else text
