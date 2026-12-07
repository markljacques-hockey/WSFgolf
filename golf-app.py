import streamlit as st
import pandas as pd
import json
import re
from datetime import datetime, time, date, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    LOCAL_TZ = ZoneInfo("America/Toronto")
except Exception:
    LOCAL_TZ = timezone(timedelta(hours=-5))

try:
    import gspread
    from google.oauth2.service_account import Credentials
    HAS_GSPREAD = True
except ImportError:
    HAS_GSPREAD = False

st.set_page_config(page_title="WSF Golf Registration", page_icon="⛳", layout="wide")

# Distinct border colors for each scheduled tee time card
CARD_PALETTE = [
    {"border": "#16a34a", "bg": "rgba(22, 163, 74, 0.06)"},    # Emerald Green
    {"border": "#2563eb", "bg": "rgba(37, 99, 235, 0.06)"},    # Royal Blue
    {"border": "#eab308", "bg": "rgba(234, 179, 8, 0.07)"},    # Gold / Yellow
    {"border": "#dc2626", "bg": "rgba(220, 38, 38, 0.06)"},    # Crimson Red
    {"border": "#9333ea", "bg": "rgba(147, 51, 234, 0.06)"},   # Purple
    {"border": "#0d9488", "bg": "rgba(13, 148, 136, 0.06)"},   # Teal
    {"border": "#ea580c", "bg": "rgba(234, 88, 12, 0.06)"},    # Orange
    {"border": "#db2777", "bg": "rgba(219, 39, 119, 0.06)"},   # Pink
]

palette_css = "\n".join(
    f"""
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.tee-card-color-{i}) {{
        border: 3px solid {c['border']} !important;
        border-radius: 14px !important;
        background-color: {c['bg']} !important;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.12) !important;
    }}
    """
    for i, c in enumerate(CARD_PALETTE)
)

# Mobile-first CSS matching your Hockey app style
st.markdown(f"""
<style>
div[data-testid="stButton"] button {{
    border-radius: 12px !important;
    min-height: 46px !important;
    font-weight: 800 !important;
}}
div[data-testid="stLinkButton"] a {{
    border-radius: 10px !important;
    min-height: 44px !important;
    font-weight: 700 !important;
}}
{palette_css}
</style>
""", unsafe_allow_html=True)

# Your WSF Golf Google Sheet URL
DEFAULT_GOOGLE_SHEET_URL = "https://docs.google.com/spreadsheets/d/1R5Lj6JC90CJko_aI7hcB4FVwIXN2UjuocBkLZwJIJus/edit"

if "open_edit_ids" not in st.session_state:
    st.session_state.open_edit_ids = set()
if "add_form_open" not in st.session_state:
    st.session_state.add_form_open = False

# 12-hour dropdown choices (1:00 to 12:55 in 5-minute intervals)
TWELVE_HOUR_SLOTS = [
    f"{h}:{m:02d}"
    for h in [12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    for m in range(0, 60, 5)
]

def local_today():
    """Returns current calendar date in Windsor/Toronto local time."""
    return datetime.now(timezone.utc).astimezone(LOCAL_TZ).date()

# --- GOOGLE SHEETS CONNECTION ---
@st.cache_resource
def _authorize_gspread_cached(creds_json_str):
    creds_dict = json.loads(creds_json_str)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    return gspread.authorize(creds)

def get_gspread_client():
    if not HAS_GSPREAD:
        return None, "gspread library not installed."
    if "gcp_service_account" not in st.secrets:
        return None, "gcp_service_account not found in Streamlit Secrets."
    try:
        raw_secret = st.secrets["gcp_service_account"]
        creds_json_str = raw_secret if isinstance(raw_secret, str) else json.dumps(dict(raw_secret))
        return _authorize_gspread_cached(creds_json_str), None
    except Exception as e:
        return None, f"Service account auth error: {e}"

def extract_sheet_id(sheet_url):
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", sheet_url)
    return m.group(1) if m else None

def parse_date_safe(date_str):
    s = str(date_str).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            continue
    return local_today()

def parse_time_safe(time_str):
    s = str(time_str).strip()
    for fmt in ("%I:%M %p", "%H:%M", "%I:%M%p"):
        try:
            return datetime.strptime(s, fmt).time()
        except Exception:
            continue
    return time(8, 30)

def split_12h_ampm(time_str):
    t_obj = parse_time_safe(time_str)
    ampm = "PM" if t_obj.hour >= 12 else "AM"
    h12 = t_obj.hour % 12
    if h12 == 0:
        h12 = 12
    m_snap = (t_obj.minute // 5) * 5
    slot = f"{h12}:{m_snap:02d}"
    if slot not in TWELVE_HOUR_SLOTS:
        slot = "8:30"
    return slot, ampm

def format_12h_ampm(slot_str, ampm_str):
    ampm = ampm_str if ampm_str in