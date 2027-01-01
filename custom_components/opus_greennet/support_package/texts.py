"""Texts of the support package, in English and German.

They are written for somebody who does not know this installation: the support of
the manufacturer, an electrician or a developer of the gateway.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from ..config_backup.texts import LANGUAGE

ENGLISH: Final[Mapping[str, str]] = {
    "file": "Support-package",
    "title": "Support package OPUS GreenNet",
    "page_line": "Support package of {date}",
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
    "ticked_off": "The owner called {count} more notes fine, see part 2.",
    "products": "Installed products and firmware",
    "repeaters": "Devices working as repeater",
    "none": "None known",
    "unknown": "unknown",
    "device": "Device",
    "room": "Room",
    "finding": "What stands out there",
    "article": "Article number",
    "product": "Product",
    "count": "Number",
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
    "since": "Since when",
    "by_hand": "Works with the wall switch or directly at the device",
    "by_hand_yes": "yes",
    "by_hand_sometimes": "sometimes",
    "by_hand_no": "no",
    "by_hand_untested": "not tried",
    "tried": "Already tried",
    "glance": "At a glance",
    "actuators": "Actuators among them",
    "standing_out": "Devices that stand out",
    "weak": "Actuators with weak reception",
    "failed": "Failed radio operations of Home Assistant",
    "of": "{part} of {total}",
    "signal_good": "good",
    "signal_close": "sufficient",
    "signal_weak": "weak",
    "trouble": "Failed radio operations by device",
    "locked": "Devices that cannot be read or set by radio",
    "locked_note": (
        "Switching can work all the same. This is the state of remote management "
        "as the gateway last named it."
    ),
    "answer_502": "no valid answer",
    "answer_504": "no answer from the device",
    "answer_timeout": "the gateway did not answer in time",
    "answer_4000": "no valid answer",
    "answer_4001": "no answer from the device",
    "answer_4002": "signal too weak",
    "reman": "Remote management",
    "reman_not_seen": "not seen",
    "reman_no_response": "no response",
    "reman_learned_in": "learned in",
    "reman_unsupported_eep": "EEP not supported",
    "reman_query_starting": "query starting",
    "reman_query_in_progress": "query in progress",
    "reman_queried": "queried",
    "reman_unsupported_product_id": "product ID not supported",
    "reman_invalid_product_id": "invalid product ID",
    "reman_unlock_failed": "unlock failed",
    "reman_wrong_secure_code": "wrong security code",
    "mixed": "Different firmware on the same product: {products}",
    "signal": "Signal strength and firmware of the actuators",
    "signal_note": (
        "The weakest first. Good: {good}, sufficient: {close}, weak but good through a "
        "repeater: {relayed}, weak: {weak}, unknown: {unknown}. Good is above "
        "{good_dbm} dBm, weak is {weak_dbm} dBm or less."
    ),
    "signal_relayed": "good through a repeater",
    "rated_by": (
        "Rated by the Home Assistant integration “Opus GreenNet Bridge”, not by the "
        "manufacturer. Actuators count as weak at {actuator} dBm or less, everything "
        "else below {other} dBm."
    ),
    "blinds": "Travel times of the blinds",
    "blinds_note": (
        "As stored in the actuator. If the travel time does not match the real "
        "one, the blind stops in the wrong place."
    ),
    "travel": "Travel time",
    "holding": "Maximum holding time",
    "rotation": "Rotation time of the slats",
    "links": "Linked devices",
    "no_links": "The gateway lists no direct links between devices.",
    "links_unread": "The gateway has not read the links of these devices: {names}",
    "link_tables": "All links",
    "from": "From",
    "to": "To",
    "link": "Link",
    "held_by": "Stored in",
    "held_to": "receiver",
    "held_from": "sender",
    "rocker": "rocker {rocker}",
    "role_centralOn": "all on [centralOn]",
    "role_centralOff": "all off [centralOff]",
    "role_centralUp": "all blinds up [centralUp]",
    "role_centralDown": "all blinds down [centralDown]",
    "role_illuminationThreshold": "only when dark [illuminationThreshold]",
    "role_smartMotionSensor": "on at motion [smartMotionSensor]",
    "end_unknown": "unknown device",
    "end_receiver": "unknown receiver",
    "end_base": "other gateway or radio stick",
    "end_deleted": "deleted",
}

GERMAN: Final[Mapping[str, str]] = {
    "file": "Supportpaket",
    "title": "Supportpaket OPUS GreenNet",
    "page_line": "Supportpaket vom {date}",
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
    "ticked_off": (
        "{count} weitere Hinweise hat der Betreiber als ok abgehakt, siehe Teil 2."
    ),
    "products": "Verbaute Produkte und Firmware",
    "repeaters": "Geräte, die als Repeater arbeiten",
    "none": "Keine bekannt",
    "unknown": "unbekannt",
    "device": "Gerät",
    "room": "Raum",
    "finding": "Was dort auffällt",
    "article": "Artikelnummer",
    "product": "Produkt",
    "count": "Anzahl",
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
    "since": "Seit wann",
    "by_hand": "Geht es am Taster oder direkt am Gerät?",
    "by_hand_yes": "ja",
    "by_hand_sometimes": "manchmal",
    "by_hand_no": "nein",
    "by_hand_untested": "nicht ausprobiert",
    "tried": "Schon versucht",
    "glance": "Auf einen Blick",
    "actuators": "Davon Aktoren",
    "standing_out": "Auffällige Geräte",
    "weak": "Aktoren mit schwachem Empfang",
    "failed": "Fehlgeschlagene Funk-Vorgänge",
    "of": "{part} von {total}",
    "signal_good": "gut",
    "signal_close": "ausreichend",
    "signal_weak": "schwach",
    "trouble": "Fehlgeschlagene Funk-Vorgänge je Gerät",
    "locked": "Geräte, die sich nicht per Funk auslesen oder einstellen lassen",
    "locked_note": (
        "Schalten kann trotzdem gehen. Es ist der Zustand der Fernverwaltung, den "
        "das Gateway zuletzt genannt hat."
    ),
    "answer_502": "keine gültige Antwort",
    "answer_504": "Gerät antwortet nicht",
    "answer_timeout": "Gateway hat nicht rechtzeitig geantwortet",
    "answer_4000": "keine gültige Antwort",
    "answer_4001": "Gerät antwortet nicht",
    "answer_4002": "Signal zu schwach",
    "reman": "Fernverwaltung",
    "reman_not_seen": "nicht gesehen",
    "reman_no_response": "keine Antwort",
    "reman_learned_in": "eingelernt",
    "reman_unsupported_eep": "EEP nicht unterstützt",
    "reman_query_starting": "Abfrage startet",
    "reman_query_in_progress": "Abfrage läuft",
    "reman_queried": "abgefragt",
    "reman_unsupported_product_id": "Produkt-ID nicht unterstützt",
    "reman_invalid_product_id": "ungültige Produkt-ID",
    "reman_unlock_failed": "Entsperren fehlgeschlagen",
    "reman_wrong_secure_code": "falscher Sicherheitscode",
    "mixed": "Unterschiedliche Firmware beim gleichen Produkt: {products}",
    "signal": "Funkstärke und Firmware der Aktoren",
    "signal_note": (
        "Die schwächsten zuerst. Gut: {good}, ausreichend: {close}, direkt schwach und "
        "über Repeater gut: {relayed}, schwach: {weak}, unbekannt: {unknown}. Gut ist "
        "über {good_dbm} dBm, schwach ab {weak_dbm} dBm abwärts."
    ),
    "signal_relayed": "über Repeater gut",
    "rated_by": (
        "Bewertet von der Home-Assistant-Integration „Opus GreenNet Bridge“, nicht vom "
        "Hersteller. Aktoren gelten ab {actuator} dBm abwärts als schwach, alles "
        "andere unter {other} dBm."
    ),
    "blinds": "Fahrzeiten der Jalousien",
    "blinds_note": (
        "So sind sie im Aktor gespeichert. Passt die Fahrzeit nicht zur echten, "
        "bleibt die Jalousie an der falschen Stelle stehen."
    ),
    "travel": "Fahrzeit",
    "holding": "Maximale Haltezeit",
    "rotation": "Drehzeit der Lamellen",
    "links": "Verknüpfte Geräte",
    "no_links": "Das Gateway nennt keine direkten Verknüpfungen zwischen Geräten.",
    "links_unread": (
        "Von diesen Geräten hat das Gateway die Verknüpfungen nicht gelesen: {names}"
    ),
    "link_tables": "Alle Verknüpfungen",
    "from": "Von",
    "to": "An",
    "link": "Verknüpfung",
    "held_by": "Gespeichert im",
    "held_to": "Empfänger",
    "held_from": "Sender",
    "rocker": "Wippe {rocker}",
    "role_centralOn": "Alles einschalten [centralOn]",
    "role_centralOff": "Alles ausschalten [centralOff]",
    "role_centralUp": "Alle Jalousien hoch [centralUp]",
    "role_centralDown": "Alle Jalousien runter [centralDown]",
    "role_illuminationThreshold": "Nur wenn es dunkel ist [illuminationThreshold]",
    "role_smartMotionSensor": "Bei Bewegung einschalten [smartMotionSensor]",
    "end_unknown": "unbekanntes Gerät",
    "end_receiver": "unbekannter Empfänger",
    "end_base": "anderes Gateway oder Funkstick",
    "end_deleted": "gelöscht",
}


def say(key: str, /, **values: object) -> str:
    """Return a text in the language of the request, with its values."""
    text = (GERMAN if LANGUAGE.get() == "de" else ENGLISH)[key]
    return text.format(**values) if values else text
