"""Generate strings.json and translations/{en,de}.json from one table.

Run from the repository root:  python3 scripts/gen_translations.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "isg_portal"

# key -> (English, German)
SENSOR = {
    "system_status": ("System status", "Anlagenstatus"),
    "operating_status": ("Operating status", "Betriebsstatus"),
    "heating_stage": ("Heating stage", "Heizstufe"),
    "energy_management": ("Energy management", "Energiemanagement"),
    "evaporator_temperature": ("Evaporator temperature", "Verdampfertemperatur"),
    "condenser_temperature": ("Condenser temperature", "Verflüssigertemperatur"),
    "exhaust_fan_speed": ("Exhaust air fan speed", "Fortluft Lüfterdrehzahl"),
    "exhaust_air_target": ("Exhaust air target", "Fortluft Soll"),
    "hot_gas_temperature": ("Hot gas temperature", "Heißgastemperatur"),
    "heat_heating_today": ("Heat heating today", "Wärme Heizen heute"),
    "heat_dhw_today": ("Heat hot water today", "Wärme Warmwasser heute"),
    "heat_recovery_today": ("Heat recovery today", "Wärme WRG heute"),
    "consumed_heating_today": ("Electricity heating today", "Strom Heizen heute"),
    "consumed_dhw_today": ("Electricity hot water today", "Strom Warmwasser heute"),
    "heat_heating_total": ("Heat heating total", "Wärme Heizen gesamt"),
    "heat_dhw_total": ("Heat hot water total", "Wärme Warmwasser gesamt"),
    "heat_recovery_total": ("Heat recovery total", "Wärme WRG gesamt"),
    "consumed_heating_total": ("Electricity heating total", "Strom Heizen gesamt"),
    "consumed_dhw_total": ("Electricity hot water total", "Strom Warmwasser gesamt"),
    "controller_software": ("Controller software", "Softwarestand Regler"),
    "isg_version": ("ISG version", "ISG-Version"),
    "room_temp_day_hk1": ("Room temperature day HC1", "Raumtemp. Tag HK1"),
    "room_temp_night_hk1": ("Room temperature night HC1", "Raumtemp. Nacht HK1"),
    "room_temp_standby_hk1": ("Room temperature standby HC1", "Raumtemp. Bereitschaft HK1"),
    "hk_setpoint_manual": ("Heating circuit setpoint manual", "Heizkreissoll Hand"),
    "curve_rise_hk1": ("Heating curve rise HC1", "Steigung HK1"),
    "curve_low_end_hk1": ("Heating curve low end HC1", "Fußpunkt HK1"),
    "room_influence_hk1": ("Room influence HC1", "Raumeinfluss HK1"),
    "flow_share_hk1": ("Flow share HC1", "Anteil Vorlauf HK1"),
    "hk_setpoint_max": ("Heating circuit setpoint max.", "HK-Soll max."),
    "hk_setpoint_min": ("Heating circuit setpoint min.", "HK-Soll min."),
    "integral_heating": ("Integral part heating", "Integralanteil Heizen"),
    "max_stages_heating": ("Max. stages heating", "Max. Stufen Heizung"),
    "max_flow_temp_heating": ("Max. flow temperature heating", "Max. Vorlauftemp. Heizen"),
    "summer_mode": ("Summer mode", "Sommerbetrieb"),
    "hysteresis_summer_winter": ("Hysteresis summer/winter", "Hysterese Sommer/Winter"),
    "outdoor_temp_damping": ("Outdoor temperature damping", "Dämpfung Außentemp."),
    "bivalence_heating": ("Bivalence point heating", "Bivalenz Heizen"),
    "time_lock_backup_heating": ("Time lock backup heater heating", "Zeitsperre NE Heizen"),
    "outdoor_temp_correction": ("Outdoor temperature correction", "Korrektur AT"),
    "masking_time": ("Masking time temperature measurement", "Maskierzeit Temp.-Messung"),
    "hysteresis_1": ("Hysteresis 1", "Hysterese 1"),
    "hysteresis_2": ("Hysteresis 2", "Hysterese 2"),
    "hysteresis_3": ("Hysteresis 3", "Hysterese 3"),
    "hysteresis_4": ("Hysteresis 4", "Hysterese 4"),
    "hysteresis_5": ("Hysteresis 5", "Hysterese 5"),
    "hysteresis_asymmetry": ("Hysteresis asymmetry", "Asymmetrie Hysterese"),
    "dhw_setpoint_day": ("Hot water setpoint day", "WW-Soll Tag"),
    "dhw_setpoint_night": ("Hot water setpoint night", "WW-Soll Nacht"),
    "dhw_setpoint_standby": ("Hot water setpoint standby", "WW-Soll Bereitschaft"),
    "dhw_setpoint_manual": ("Hot water setpoint manual", "WW-Soll Hand"),
    "dhw_hysteresis": ("Hot water hysteresis", "WW-Hysterese"),
    "dhw_time_lock_backup": ("Time lock backup heater hot water", "Zeitsperre NE WW"),
    "dhw_backup_release_temp": ("Backup heater release temperature hot water", "Temp. Freigabe NE WW"),
    "legionella_interval": ("Anti-legionella interval", "Antilegionellen-Intervall"),
    "dhw_max_duration": ("Max. hot water heating duration", "Max. Dauer WW-Erzeugung"),
    "legionella_temperature": ("Anti-legionella temperature", "Antilegionellen-Temperatur"),
    "dhw_backup_stage": ("Backup heater stage hot water", "NE-Stufe WW"),
    "dhw_max_flow_temp": ("Max. flow temperature hot water", "Max. Vorlauftemp. WW"),
    "fan_stage_day": ("Fan stage day", "Lüfterstufe Tag"),
    "fan_stage_night": ("Fan stage night", "Lüfterstufe Nacht"),
    "fan_stage_standby": ("Fan stage standby", "Lüfterstufe Bereitschaft"),
    "fan_stage_party": ("Fan stage party", "Lüfterstufe Party"),
    "fan_stage_manual": ("Fan stage manual", "Lüfterstufe Hand"),
    "ventilation_time_unscheduled_0": ("Unscheduled ventilation time 0", "Lüftungszeit außerpl. 0"),
    "ventilation_time_unscheduled_1": ("Unscheduled ventilation time 1", "Lüftungszeit außerpl. 1"),
    "ventilation_time_unscheduled_2": ("Unscheduled ventilation time 2", "Lüftungszeit außerpl. 2"),
    "ventilation_time_unscheduled_3": ("Unscheduled ventilation time 3", "Lüftungszeit außerpl. 3"),
    "supply_air_stage_1": ("Supply air flow stage 1", "Volumenstrom Zuluft Stufe 1"),
    "supply_air_stage_2": ("Supply air flow stage 2", "Volumenstrom Zuluft Stufe 2"),
    "supply_air_stage_3": ("Supply air flow stage 3", "Volumenstrom Zuluft Stufe 3"),
    "extract_air_stage_1": ("Extract air flow stage 1", "Volumenstrom Abluft Stufe 1"),
    "extract_air_stage_2": ("Extract air flow stage 2", "Volumenstrom Abluft Stufe 2"),
    "extract_air_stage_3": ("Extract air flow stage 3", "Volumenstrom Abluft Stufe 3"),
    "hx_defrost_max_duration": ("Heat exchanger max. defrost duration", "LL-WT max. Abtaudauer"),
    "hx_defrost_start_threshold": ("Heat exchanger defrost start threshold", "LL-WT Abtaubeginnschwelle"),
    "hx_defrost_filter_speed": ("Heat exchanger defrost filter speed", "LL-WT Drehzahl Filter"),
    "solar_temp_difference": ("Solar temperature difference", "Solar Temp.-Differenz"),
    "solar_dhw_compressor_delay": ("Solar compressor delay hot water", "Solar Verz. Verdichter WW"),
    "solar_dhw_temp": ("Solar hot water temperature", "WW-Temp. Solar"),
    "solar_hysteresis": ("Solar hysteresis", "Hysterese Solar"),
    "collector_limit_temp": ("Collector limit temperature", "Kollektorgrenztemp."),
    "collector_protection_temp": ("Collector protection temperature", "Kollektorschutztemp."),
    "collector_lock_temp": ("Collector lock temperature", "Kollektorsperrtemp."),
    "upper_room_buffer_temp_hk1": ("Upper room/buffer temperature HC1", "Obere Raum-/Puffertemp. HK1"),
    "upper_dhw_setpoint": ("Upper hot water setpoint", "Obere WW-Solltemp."),
    "can_interval": ("CAN interval", "CAN-Intervall"),
}

# enum sensors: key -> (English, German, {state: (English, German)})
SENSOR_ENUM = {
    "passive_cooling": (
        "Passive cooling",
        "Passivkühlung",
        {"off": ("Off", "Aus"), "extract": ("Extract air", "Ablüften"), "supply": ("Supply air", "Zulüften")},
    ),
    "stove_mode": (
        "Stove / fireplace",
        "Ofen/Kamin",
        {
            "off": ("Off", "Aus"),
            "nc_off": ("NC contact / off", "Schließer / Aus"),
            "no_off": ("NO contact / off", "Öffner / Aus"),
            "nc_monitoring": ("NC contact / monitoring", "Schließer / Überwachung"),
            "no_monitoring": ("NO contact / monitoring", "Öffner / Überwachung"),
        },
    ),
    "sg_ready_input": (
        "SG Ready input",
        "SG-Ready Eingang",
        {"off": ("Off", "Aus"), "modbus": ("Modbus", "Modbus"), "isg_plus": ("ISG plus", "ISG plus")},
    ),
    "heating_buffer": (
        "Heating buffer",
        "Heizungspuffer",
        {
            "none": ("No buffer", "Kein Puffer"),
            "with_mixer": ("Buffer with mixer", "Puffer mit Mischer"),
            "without_mixer": ("Buffer without mixer", "Puffer ohne Mischer"),
        },
    ),
}

BINARY_SENSOR = {
    "ventilation_hx_defrost": ("Ventilation heat exchanger defrost", "Abtauen LL-WT"),
    "status_switching_program": ("Switching program active", "Schaltprogramm aktiv"),
    "status_compressor": ("Compressor", "Verdichter"),
    "status_heating": ("Heating", "Heizen"),
    "status_hk_pump": ("Heating circuit pump", "Heizkreispumpe"),
    "can_status": ("CAN status", "CAN-Status"),
    "dhw_buffer_mode": ("Hot water buffer mode", "WW-Pufferbetrieb"),
    "dhw_eco": ("Hot water ECO", "WW-ECO"),
    "passive_cooling_exhaust": ("Passive cooling exhaust air", "Passivkühlung Fortluft"),
    "solar_enabled": ("Solar enabled", "Freigabe Solar"),
    "collector_protection": ("Collector protection", "Kollektorschutz"),
    "sg_ready_enabled": ("SG Ready enabled", "SG-Ready aktiviert"),
}

CONFIG = {
    "en": {
        "step": {
            "user": {
                "title": "ISG web portal",
                "description": "Read-only access to the web portal (Servicewelt) of a Tecalor or Stiebel Eltron ISG web.",
                "data": {"host": "Host", "username": "Username", "password": "Password"},
                "data_description": {
                    "host": "IP address or host name of the ISG, e.g. 192.168.1.77",
                    "username": "User name of the portal login",
                    "password": "Password of the portal login",
                },
            },
            "reauth_confirm": {
                "title": "Log in again",
                "description": "The ISG at {host} rejected the login. Enter the current credentials.",
                "data": {"username": "Username", "password": "Password"},
            },
            "reconfigure": {
                "title": "Change connection",
                "data": {"host": "Host", "username": "Username", "password": "Password"},
            },
        },
        "error": {
            "cannot_connect": "Failed to connect to the ISG web portal",
            "invalid_auth": "Invalid username or password",
            "unknown": "Unexpected error",
        },
        "abort": {
            "already_configured": "This ISG is already configured",
            "reauth_successful": "Re-authentication was successful",
            "reconfigure_successful": "Reconfiguration was successful",
            "wrong_device": "This is a different ISG (other MAC address)",
        },
    },
    "de": {
        "step": {
            "user": {
                "title": "ISG-Webportal",
                "description": "Nur lesender Zugriff auf das Webportal (Servicewelt) eines Tecalor- oder Stiebel-Eltron-ISG web.",
                "data": {"host": "Host", "username": "Benutzername", "password": "Passwort"},
                "data_description": {
                    "host": "IP-Adresse oder Hostname des ISG, z. B. 192.168.1.77",
                    "username": "Benutzername der Portal-Anmeldung",
                    "password": "Passwort der Portal-Anmeldung",
                },
            },
            "reauth_confirm": {
                "title": "Erneut anmelden",
                "description": "Das ISG unter {host} hat die Anmeldung abgelehnt. Bitte die aktuellen Zugangsdaten eingeben.",
                "data": {"username": "Benutzername", "password": "Passwort"},
            },
            "reconfigure": {
                "title": "Verbindung ändern",
                "data": {"host": "Host", "username": "Benutzername", "password": "Passwort"},
            },
        },
        "error": {
            "cannot_connect": "Verbindung zum ISG-Webportal fehlgeschlagen",
            "invalid_auth": "Benutzername oder Passwort falsch",
            "unknown": "Unerwarteter Fehler",
        },
        "abort": {
            "already_configured": "Dieses ISG ist bereits eingerichtet",
            "reauth_successful": "Erneute Anmeldung erfolgreich",
            "reconfigure_successful": "Neukonfiguration erfolgreich",
            "wrong_device": "Das ist ein anderes ISG (andere MAC-Adresse)",
        },
    },
}

OPTIONS = {
    "en": {
        "step": {
            "init": {
                "title": "Polling intervals",
                "data": {
                    "live_interval": "Live values (seconds)",
                    "settings_interval": "Settings (seconds)",
                },
                "data_description": {
                    "live_interval": "Status, process values and energy, 30 to 900 s",
                    "settings_interval": "Versions and settings pages, 600 to 86400 s",
                },
            }
        }
    },
    "de": {
        "step": {
            "init": {
                "title": "Abfrageintervalle",
                "data": {
                    "live_interval": "Live-Werte (Sekunden)",
                    "settings_interval": "Einstellungen (Sekunden)",
                },
                "data_description": {
                    "live_interval": "Status, Prozesswerte und Energie, 30 bis 900 s",
                    "settings_interval": "Versionen und Einstellungsseiten, 600 bis 86400 s",
                },
            }
        }
    },
}


def build(lang: int, code: str) -> dict:
    sensor = {key: {"name": names[lang]} for key, names in SENSOR.items()}
    for key, (en, de, states) in SENSOR_ENUM.items():
        sensor[key] = {
            "name": (en, de)[lang],
            "state": {state: names[lang] for state, names in states.items()},
        }
    return {
        "config": CONFIG[code],
        "options": OPTIONS[code],
        "entity": {
            "binary_sensor": {key: {"name": names[lang]} for key, names in BINARY_SENSOR.items()},
            "sensor": dict(sorted(sensor.items())),
        },
    }


def main() -> None:
    en = build(0, "en")
    de = build(1, "de")
    (ROOT / "translations").mkdir(exist_ok=True)
    for path, content in (
        (ROOT / "strings.json", en),
        (ROOT / "translations" / "en.json", en),
        (ROOT / "translations" / "de.json", de),
    ):
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
