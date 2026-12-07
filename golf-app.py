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

st.set_page_config(
    page_title="WSF Golf Registration",
    page_icon="⛳",
    layout="wide",
)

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

st.markdown(f"""
<style>
div[data-testid="stButton"] button {{
    border-radius: 12px !important;
    min-height: 46px !important;
    font-weight: 800 !important;
}}

/* Prominent Green Button for Posting a Booked Tee Time */
.st-key-toggle_add_form button {{
    background-color: #16a34a !important;
    border: 3px solid #86efac !important;
    min-height: 58px !important;
    box-shadow: 0 4px 12px rgba(22, 163, 74, 0.38) !important;
}}
.st-key-toggle_add_form button p,
.st-key-toggle_add_form button span {{
    color: #ffffff !important;
    font-size: 1.12rem !important;
    font-weight: 800 !important;
    text-shadow: 0 1px 2px rgba(0, 0, 0, 0.30) !important;
}}
.st-key-toggle_add_form button:hover {{
    background-color: #15803d !important;
}}

{palette_css}
</style>
""", unsafe_allow_html=True)

DEFAULT_GOOGLE_SHEET_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1R5Lj6JC90CJko_aI7hcB4FVwIXN2UjuocBkLZwJIJus/edit"
)

if "open_edit_ids" not in st.session_state:
    st.session_state.open_edit_ids = set()
if "add_form_open" not in st.session_state:
    st.session_state.add_form_open = False

TWELVE_HOUR_SLOTS = [
    f"{h}:{m:02d}"
    for h in [12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    for m in range(0, 60, 5)
]


def local_today():
    return datetime.now(timezone.utc).astimezone(LOCAL_TZ).date()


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
        if isinstance(raw_secret, str):
            creds_json_str = raw_secret
        else:
            creds_json_str = json.dumps(dict(raw_secret))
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
    if ampm_str in ("AM", "PM"):
        ampm = ampm_str
    else:
        ampm = "AM"
    dt = datetime.strptime(f"{slot_str} {ampm}", "%I:%M %p")
    return dt.strftime("%I:%M %p")


def render_time_ampm_picker(
    label_prefix,
    default_slot="8:30",
    default_ampm="AM",
    key_suffix="",
):
    t_col, ap_col = st.columns([1.3, 1])
    with t_col:
        if default_slot in TWELVE_HOUR_SLOTS:
            idx = TWELVE_HOUR_SLOTS.index(default_slot)
        else:
            idx = TWELVE_HOUR_SLOTS.index("8:30")
        chosen_slot = st.selectbox(
            f"{label_prefix} Time",
            options=TWELVE_HOUR_SLOTS,
            index=idx,
            key=f"slot_{key_suffix}",
        )
    with ap_col:
        chosen_ampm = st.segmented_control(
            "AM / PM",
            options=["AM", "PM"],
            default=default_ampm,
            selection_mode="single",
            key=f"ampm_{key_suffix}",
        )
    return format_12h_ampm(chosen_slot, chosen_ampm or default_ampm)


@st.cache_data(ttl=60)
def load_golf_data(sheet_url):
    client, err = get_gspread_client()
    if err:
        return None, None, err
    sid = extract_sheet_id(sheet_url)
    try:
        spreadsheet = client.open_by_key(sid)

        ws_tee = spreadsheet.worksheet("Tee_Times")
        tee_records = ws_tee.get_all_records()
        tee_cols = [
            "id", "course_name", "tee_date", "tee_time",
            "player1", "player2", "player3", "player4",
        ]
        if tee_records:
            tee_df = pd.DataFrame(tee_records)
        else:
            tee_df = pd.DataFrame(columns=tee_cols)
        for c in tee_cols:
            if c not in tee_df.columns:
                tee_df[c] = ""
        tee_df = tee_df.fillna("")

        ws_ros = spreadsheet.worksheet("Roster")
        ros_records = ws_ros.get_all_records()
        ros_cols = ["player_name", "status", "handicap", "phone"]
        if ros_records:
            ros_df = pd.DataFrame(ros_records)
        else:
            ros_df = pd.DataFrame(columns=ros_cols)
        for c in ros_cols:
            if c not in ros_df.columns:
                ros_df[c] = ""
        ros_df = ros_df.fillna("")

        return tee_df, ros_df, None
    except Exception as e:
        return None, None, f"Error reading Google Sheet: {e}"


def append_tee_time_to_sheet(sheet_url, new_row_list):
    client, err = get_gspread_client()
    if err:
        return False, err
    sid = extract_sheet_id(sheet_url)
    try:
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        ws_tee.append_row(new_row_list, value_input_option="USER_ENTERED")
        load_golf_data.clear()
        return True, "Added!"
    except Exception as e:
        return False, f"Error saving tee time: {e}"


def update_tee_details_in_sheet(
    sheet_url, tee_id, new_course, new_date_str, new_time_str
):
    client, err = get_gspread_client()
    if err:
        return False, err
    sid = extract_sheet_id(sheet_url)
    try:
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        all_vals = ws_tee.get_all_values()
        for r_idx, row in enumerate(all_vals[1:], start=2):
            if row and str(row[0]).strip() == str(tee_id).strip():
                ws_tee.update(
                    f"B{r_idx}:D{r_idx}",
                    [[new_course, new_date_str, new_time
