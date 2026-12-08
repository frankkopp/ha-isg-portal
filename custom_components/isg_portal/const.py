"""Constants for the ISG Portal integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "isg_portal"

CONF_LIVE_INTERVAL: Final = "live_interval"
CONF_SETTINGS_INTERVAL: Final = "settings_interval"

DEFAULT_LIVE_INTERVAL: Final = 60  # seconds
DEFAULT_SETTINGS_INTERVAL: Final = 3600  # seconds
MIN_LIVE_INTERVAL: Final = 30
MAX_LIVE_INTERVAL: Final = 900
MIN_SETTINGS_INTERVAL: Final = 600
MAX_SETTINGS_INTERVAL: Final = 86400

REQUEST_TIMEOUT: Final = timedelta(seconds=15)

# Pages (value of the s= parameter)
PAGE_STATUS: Final = "2,0"  # Diagnose -> Status
PAGE_SYSTEM: Final = "1,0"  # Info -> Anlage
PAGE_HEAT_PUMP: Final = "1,1"  # Info -> Wärmepumpe
PAGE_VERSIONS: Final = "2,1"  # Diagnose -> Inbetriebnahme (Regler, ISG, CAN)
PAGE_NETWORK: Final = "5,0"  # Profil -> Netzwerk (MAC address)

LIVE_PAGES: Final = (PAGE_STATUS, PAGE_SYSTEM, PAGE_HEAT_PUMP)
SETTINGS_PAGES: Final = (
    "4,0",
    "4,0,2",
    "4,0,4",
    "4,0,5",
    "4,1",
    "4,1,1",
    "4,2",
    "4,2,1",
    "4,2,2",
    "4,2,3",
    "4,2,4",
    "4,2,5",
    "4,3",
    "4,3,1",
    "4,4",
    "4,6",
)

DEVICE_NAME: Final = "ISG Portal"
