"""Constants for the BoxLo integration."""

DOMAIN = "boxlo"
API_BASE = "https://api.boxlo.co.uk"
WS_URL = "wss://api.boxlo.co.uk/v1/ha/ws"
KEY_PREFIX = "bxha_"

CONF_KEY = "key"

# The snapshot is refreshed this often as a safety net; changes normally arrive over the live feed.
SCAN_SECONDS = 120

MANUFACTURER = "MagicBoxes"
MODEL = "BoxLo shelf node"
DASHBOARD_URL = "https://boxlo.co.uk/dashboard/"

EFFECT_STEADY = "Steady"
EFFECT_FLASH = "Flash"
