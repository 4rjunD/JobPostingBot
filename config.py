import os
from dotenv import load_dotenv

load_dotenv()


def _list(val):
    return [v.strip().lower() for v in val.split(",") if v.strip()]


# API keys
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")

# Send settings
DAILY_SEND_LIMIT = int(os.getenv("DAILY_SEND_LIMIT", "10"))
SEND_START_HOUR = int(os.getenv("SEND_START_HOUR", "8"))
SEND_END_HOUR = int(os.getenv("SEND_END_HOUR", "17"))
SEND_TIMEZONE = os.getenv("SEND_TIMEZONE", "America/New_York")
MIN_DELAY_MINUTES = int(os.getenv("MIN_DELAY_MINUTES", "25"))
MAX_DELAY_MINUTES = int(os.getenv("MAX_DELAY_MINUTES", "75"))

# ICP filters
ICP_MIN_EMPLOYEES = int(os.getenv("ICP_MIN_EMPLOYEES", "50"))
ICP_MAX_EMPLOYEES = int(os.getenv("ICP_MAX_EMPLOYEES", "1000"))
ICP_INDUSTRIES = _list(os.getenv("ICP_INDUSTRIES", "saas,software,fintech,healthtech,devtools,cloud,data,ai"))
ICP_EXCLUDED_INDUSTRIES = _list(os.getenv("ICP_EXCLUDED_INDUSTRIES", "biotech,pharma,hardware,crypto,web3,cannabis,gambling,defense"))
ICP_LOCATIONS = _list(os.getenv("ICP_LOCATIONS", "us,canada,uk,eu,remote"))

# Sender info
SENDER_NAME = os.getenv("SENDER_NAME", "Rishi Y.")
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "yedavallirishi@gmail.com")

# Search config
JOB_TITLES = [
    "VP Engineering",
    "Head of Engineering",
    "Director of Engineering",
    "Engineering Manager",
    "Head of DevOps",
]

TOOL_KEYWORDS = ["github", "slack", "linear", "jira", "notion", "confluence"]

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "storage", "data.db"))
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "storage", "schema.sql")

# Freshness
MAX_POSTING_AGE_DAYS = 14
