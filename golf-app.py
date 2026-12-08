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
    page_title="WSF Golf Day Registration",
    page_icon="⛳",
    layout="wide",
)

# High-contrast, distinct frame colors for each scheduled tee time
CARD_PALETTE = [
    {"border": "#16a34a", "bg": "rgba(22, 163, 74, 0.08)"},    # Emerald Green
    {"border": "#2563eb", "bg": "rgba(37, 99, 235, 0.08)"},    # Royal Blue
    {"border": "#f59e0b", "bg": "rgba(245, 158, 11, 0.10)"},   # Amber Gold
    {"border": "#dc2626", "bg": "rgba(220, 38, 38, 0.08)"},    # Crimson Red
    {"border": "#9333ea", "bg": "rgba(147, 51, 234, 0.08)"},   # Vivid Purple
    {"border": "#0891b2", "bg": "rgba(8, 145, 178, 0.08)"},    # Cyan / Teal
    {"border": "#ea580c", "bg": "rgba(234, 88, 12, 0.08)"},    # Burnt Orange
    {"border": "#db2777", "bg": "rgba(219, 39, 119, 0.08)"},   # Magenta Pink
]

palette_css = "\n".join(
    f"""
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.tee-card-color-{i}),
    div[data-testid="stContainer"]:has(.tee-card-color-{i}) {{
        border: 4px solid {c['border']} !important;
        border-left: 10px solid {c['border']} !important;
        border-radius: 14px !important;
        background-color: {c['bg']} !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.14) !important;
        padding: 4px 2px !important;
        margin-bottom: 12px !important;
    }}
    """
    for i, c in enumerate(CARD_PALETTE)
)

st.markdown(f"""
<style>
/* Compact top page padding */
.block-container {{
    padding-top: 1.0rem !important;
    padding-bottom: 2.0rem !important;
}}
header[data-testid="stHeader"] {{
    background: transparent !important;
    height: 2.2rem !important;
}}

/* Senior-friendly larger base typography across labels, inputs, captions & dropdowns */
html, body, [class*="css"] {{
    font-size: 18px !important;
}}
p, li, label, div[data-testid="stMarkdownContainer"] p {{
    font-size: 1.08rem !important;
    line-height: 1.4 !important;
}}
div[data-testid="stCaptionContainer"] p, .stCaption {{
    font-size: 1.05rem !important;
    font-weight: 600 !important;
}}
input, textarea, select,
div[data-baseweb="select"] span,
div[data-baseweb="input"] input {{
    font-size: 1.08rem !important;
}}

/* Single-line responsive title */
.app-main-title {{
    font-size: clamp(1.26rem, 5.3vw, 2.0rem);
    font-weight: 800;
    line-height: 1.15;
    margin: 0 0 10px 0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}

div[data-testid="stButton"] button {{
    border-radius: 12px !important;
    min-height: 48px !important;
    font-weight: 800 !important;
    font-size: 1.05rem !important;
}}

/* Keep top action buttons compact and side-by-side on mobile & desktop */
div[data-testid="stHorizontalBlock"]:has(.st-key-toggle_add_form) {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 8px !important;
    margin-bottom: 6px !important;
}}
div[data-testid="stHorizontalBlock"]:has(.st-key-toggle_add_form) > div[data-testid="stColumn"]:nth-child(1) {{
    flex: 2.2 1 0 !important;
    min-width: 0 !important;
}}
div[data-testid="stHorizontalBlock"]:has(.st-key-toggle_add_form) > div[data-testid="stColumn"]:nth-child(2) {{
    flex: 1 1 0 !important;
    min-width: 0 !important;
}}

/* Prominent Green Button for Posting a Booked Tee Time */
.st-key-toggle_add_form button {{
    background-color: #16a34a !important;
    border: 2px solid #86efac !important;
    min-height: 54px !important;
    padding: 8px 10px !important;
    box-shadow: 0 3px 10px rgba(22, 163, 74, 0.35) !important;
}}
.st-key-toggle_add_form button p,
.st-key-toggle_add_form button span {{
    color: #ffffff !important;
    font-size: clamp(0.96rem, 3.8vw, 1.12rem) !important;
    font-weight: 800 !important;
    white-space: nowrap !important;
    text-shadow: 0 1px 2px rgba(0, 0, 0, 0.30) !important;
}}
.st-key-toggle_add_form button:hover {{
    background-color: #15803d !important;
}}

/* Compact Refresh Button alongside it */
.st-key-refresh_sheet_btn button {{
    min-height: 54px !important;
    padding: 8px 8px !important;
}}
.st-key-refresh_sheet_btn button p,
.st-key-refresh_sheet_btn button span {{
    font-size: clamp(0.92rem, 3.5vw, 1.05rem) !important;
    white-space: nowrap !important;
}}

/* Small compact pencil icon button right next to tee time title */
div[class*="st-key-inline_edit_"] button {{
    min-height: 38px !important;
    height: 38px !important;
    padding: 2px 8px !important;
    border-radius: 10px !important;
    font-size: 1.05rem !important;
}}

/* Bright Yellow Join button ONLY for the specific slot whose dropdown has a player selected */
div[class*="st-key-btn_"]:has(.join-ready-hook) button,
div.element-container:has(.join-ready-hook) + div.element-container button {{
    background-color: #facc15 !important;
    border: 3px solid #ca8a04 !important;
    box-shadow: 0 0 12px rgba(250, 204, 21, 0.75) !important;
}}
div[class*="st-key-btn_"]:has(.join-ready-hook) button p,
div[class*="st-key-btn_"]:has(.join-ready-hook) button span,
div.element-container:has(.join-ready-hook) + div.element-container button p,
div.element-container:has(.join-ready-hook) + div.element-container button span {{
    color: #111827 !important;
    font-weight: 900 !important;
    font-size: 1.12rem !important;
}}
div[class*="st-key-btn_"]:has(.join-ready-hook) button:hover,
div.element-container:has(.join-ready-hook) + div.element-container button:hover {{
    background-color: #eab308 !important;
}}

/* Keep Hour | Minute | AM/PM dropdowns side-by-side on one line on mobile & desktop */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-hour_"]):not(:has(div[data-testid="stHorizontalBlock"])) {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 6px !important;
    margin-bottom: 10px !important;
}}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-hour_"]):not(:has(div[data-testid="stHorizontalBlock"])) > div[data-testid="stColumn"] {{
    flex: 1 1 0% !important;
    width: auto !important;
    min-width: 0 !important;
    max-width: none !important;
}}

/* Match ONLY the innermost player + Drop row (never an outer block containing nested horizontal blocks) */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-drop_"]):not(:has(div[data-testid="stHorizontalBlock"])) {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 6px !important;
    margin-bottom: 4px !important;
}}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-drop_"]):not(:has(div[data-testid="stHorizontalBlock"])) > div[data-testid="stColumn"]:nth-child(1) {{
    flex: 1 1 auto !important;
    width: auto !important;
    min-width: 0 !important;
    max-width: none !important;
}}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-drop_"]):not(:has(div[data-testid="stHorizontalBlock"])) > div[data-testid="stColumn"]:nth-child(2) {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 76px !important;
    max-width: none !important;
}}
.player-slot-label {{
    font-size: 1.04rem;
    line-height: 1.3;
    padding: 4px 0;
    margin: 0;
    word-break: break-word;
}}
div[class*="st-key-drop_"] {{
    display: flex !important;
    justify-content: flex-end !important;
    width: auto !important;
}}
div[class*="st-key-drop_"] button {{
    min-height: 36px !important;
    height: 36px !important;
    width: auto !important;
    min-width: 74px !important;
    padding: 2px 10px !important;
    font-size: 0.88rem !important;
    border-radius: 10px !important;
    white-space: nowrap !important;
}}

{palette_css}
</style>
""", unsafe_allow_html=True)

DEFAULT_GOOGLE_SHEET_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1R5Lj6JC90CJko_aI7hcB4FVwIXN2UjuocBkLZwJIJus/edit"
)

CLOSED_SLOT_MARKER = "---"

if "open_edit_ids" not in st.session_state:
    st.session_state.open_edit_ids = set()
if "open_roster_ids" not in st.session_state:
    st.session_state.open_roster_ids = set()
if "add_form_open" not in st.session_state:
    st.session_state.add_form_open = False

LOCAL_COURSES = [
    "Ambassador Golf Club",
    "Belleview Golf Club",
    "Coachwood Golf & Country Club",
    "Deer Run Golf Course",
    "Dominion Golf & Country Club",
    "Erie Shores Golf & Country Club",
    "Fox Glen Golf Club",
    "Hydeaway Golf Club",
    "Kingsville Golf & Country Club",
    "Orchard View Golf Course",
    "Oxley Beach Golf Course",
    "Rochester Place Golf Club & Resort",
    "Roseland Golf & Curling Club",
    "Royal Estate Golf Club",
    "Seven Lakes Championship Golf",
    "Sutton Creek Golf Club",
]

COURSE_OPTIONS = (
    [
        "-- Select Golf Course --",
        "✏️ Other / Out of Town (Write-In)",
    ]
    + LOCAL_COURSES
)

HOUR_OPTIONS = [str(h) for h in [5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3, 4]]
MINUTE_OPTIONS = [f"{m:02d}" for m in range(0, 60)]
AMPM_OPTIONS = ["AM", "PM"]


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
    s = str(time_str).strip().upper()
    s = re.sub(r"\s+", " ", s)
    for fmt in (
        "%I:%M %p",
        "%I:%M%p",
        "%I:%M:%S %p",
        "%H:%M",
        "%H:%M:%S",
        "%I %p",
        "%I%p",
    ):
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
    return str(h12), f"{t_obj.minute:02d}", ampm


def format_12h_ampm(hour_str, min_str, ampm_str):
    ampm = ampm_str if ampm_str in ("AM", "PM") else "AM"
    dt = datetime.strptime(f"{hour_str}:{min_str} {ampm}", "%I:%M %p")
    return dt.strftime("%I:%M %p").lstrip("0")


def render_time_ampm_picker(
    label_prefix,
    default_hour="8",
    default_min="30",
    default_ampm="AM",
    key_suffix="",
):
    st.markdown(
        f'<div style="font-size:1.05rem; font-weight:600; margin-bottom:4px;">{label_prefix} Time</div>',
        unsafe_allow_html=True,
    )
    h_col, m_col, ap_col = st.columns([1, 1, 1])
    with h_col:
        h_idx = HOUR_OPTIONS.index(str(default_hour)) if str(default_hour) in HOUR_OPTIONS else HOUR_OPTIONS.index("8")
        chosen_h = st.selectbox(
            "Hour",
            options=HOUR_OPTIONS,
            index=h_idx,
            key=f"hour_{key_suffix}",
            label_visibility="collapsed",
        )
    with m_col:
        m_idx = MINUTE_OPTIONS.index(str(default_min)) if str(default_min) in MINUTE_OPTIONS else MINUTE_OPTIONS.index("30")
        chosen_m = st.selectbox(
            "Minute",
            options=MINUTE_OPTIONS,
            index=m_idx,
            key=f"min_{key_suffix}",
            label_visibility="collapsed",
        )
    with ap_col:
        ap_idx = AMPM_OPTIONS.index(default_ampm) if default_ampm in AMPM_OPTIONS else 0
        chosen_ap = st.selectbox(
            "AM / PM",
            options=AMPM_OPTIONS,
            index=ap_idx,
            key=f"ampm_{key_suffix}",
            label_visibility="collapsed",
        )
    return format_12h_ampm(chosen_h, chosen_m, chosen_ap)


def render_course_picker(current_course="", key_suffix=""):
    """Places Write-In right at the top of the dropdown so mobile keyboards never cover it."""
    cur = str(current_course).strip()
    write_in_label = "✏️ Other / Out of Town (Write-In)"

    if cur in LOCAL_COURSES:
        default_idx = COURSE_OPTIONS.index(cur)
        default_custom = ""
    elif cur:
        default_idx = COURSE_OPTIONS.index(write_in_label)
        default_custom = cur
    else:
        default_idx = 0
        default_custom = ""

    chosen_opt = st.selectbox(
        "Golf Course",
        options=COURSE_OPTIONS,
        index=default_idx,
        key=f"course_sel_{key_suffix}",
    )

    if chosen_opt == write_in_label:
        custom_course = st.text_input(
            "Enter Golf Course Name:",
            value=default_custom,
            placeholder="e.g., Forest City National (London)",
            key=f"course_custom_{key_suffix}",
        )
        return custom_course.strip()

    if chosen_opt == "-- Select Golf Course --":
        return ""
    return chosen_opt


@st.cache_resource
def _ensure_tracking_columns_once(sheet_id):
    """Runs once per app server session so normal page refreshes don't waste API calls."""
    client, err = get_gspread_client()
    if err:
        return False
    try:
        spreadsheet = client.open_by_key(sheet_id)
        try:
            ws_ros = spreadsheet.worksheet("Roster")
            ros_headers = [h.strip().lower() for h in ws_ros.row_values(1)]
            if ros_headers and "email" not in ros_headers:
                ws_ros.update_cell(1, len(ros_headers) + 1, "email")
        except Exception:
            pass

        try:
            ws_tee = spreadsheet.worksheet("Tee_Times")
            tee_headers = [h.strip().lower() for h in ws_tee.row_values(1)]
            if tee_headers:
                for col_name in ("created_at", "notified", "dropped_log", "joined_log"):
                    if col_name not in tee_headers:
                        ws_tee.update_cell(1, len(tee_headers) + 1, col_name)
                        tee_headers.append(col_name)
        except Exception:
            pass
        return True
    except Exception:
        return False


@st.cache_data(ttl=60)
def load_golf_data(sheet_url):
    client, err = get_gspread_client()
    if err:
        return None, None, err
    sid = extract_sheet_id(sheet_url)
    try:
        _ensure_tracking_columns_once(sid)
        spreadsheet = client.open_by_key(sid)

        ws_tee = spreadsheet.worksheet("Tee_Times")
        tee_records = ws_tee.get_all_records()
        tee_cols = [
            "id", "course_name", "tee_date", "tee_time",
            "player1", "player2", "player3", "player4",
            "created_at", "notified", "dropped_log", "joined_log",
        ]
        if tee_records:
            tee_df = pd.DataFrame(tee_records)
        else:
            tee_df = pd.DataFrame(columns=tee_cols)
        for c in tee_cols:
            if c not in tee_df.columns:
                tee_df[c] = ""
        tee_df = tee_df.fillna("")
        if not tee_df.empty:
            tee_df = tee_df[
                ~tee_df["notified"].astype(str).str.strip().str.upper().str.startswith("DELETED")
            ].reset_index(drop=True)

        ws_ros = spreadsheet.worksheet("Roster")
        ros_records = ws_ros.get_all_records()
        ros_cols = ["player_name", "status", "handicap", "phone", "email"]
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
        _ensure_tracking_columns_once(sid)
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        ws_tee.append_row(new_row_list, value_input_option="USER_ENTERED")
        load_golf_data.clear()
        return True, "Added!"
    except Exception as e:
        return False, f"Error saving tee time: {e}"


def update_tee_details_in_sheet(
    sheet_url, tee_id, new_course, new_date_str, new_time_str, new_total_spots=None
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
                if new_total_spots in (2, 3, 4):
                    padded = list(row) + [""] * max(0, 8 - len(row))
                    p_slots = [str(padded[i]).strip() for i in range(4, 8)]
                    for idx_slot in range(1, 4):
                        slot_num = idx_slot + 1
                        cur_val = p_slots[idx_slot]
                        if slot_num > new_total_spots:
                            if cur_val == "" or cur_val == CLOSED_SLOT_MARKER:
                                p_slots[idx_slot] = CLOSED_SLOT_MARKER
                        else:
                            if cur_val == CLOSED_SLOT_MARKER:
                                p_slots[idx_slot] = ""
                    ws_tee.update(
                        f"B{r_idx}:H{r_idx}",
                        [[new_course, new_date_str, new_time_str] + p_slots],
                        value_input_option="USER_ENTERED",
                    )
                else:
                    ws_tee.update(
                        f"B{r_idx}:D{r_idx}",
                        [[new_course, new_date_str, new_time_str]],
                        value_input_option="USER_ENTERED",
                    )
                load_golf_data.clear()
                return True, "Tee time updated!"
        return False, "Tee time row not found."
    except Exception as e:
        return False, f"Error updating tee time: {e}"


def delete_tee_time_in_sheet(sheet_url, tee_id):
    client, err = get_gspread_client()
    if err:
        return False, err
    sid = extract_sheet_id(sheet_url)
    try:
        _ensure_tracking_columns_once(sid)
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        all_vals = ws_tee.get_all_values()
        headers = [h.strip().lower() for h in all_vals[0]] if all_vals else []
        idx_notified = headers.index("notified") if "notified" in headers else -1

        for r_idx, row in enumerate(all_vals[1:], start=2):
            if row and str(row[0]).strip() == str(tee_id).strip():
                notified_val = (
                    row[idx_notified].strip().upper()
                    if idx_notified != -1 and len(row) > idx_notified
                    else ""
                )
                if idx_notified != -1 and notified_val.startswith("SENT"):
                    ws_tee.update_cell(r_idx, idx_notified + 1, "DELETED")
                    load_golf_data.clear()
                    return True, "Tee time cancelled! Scheduled players will be emailed."
                else:
                    ws_tee.delete_rows(r_idx)
                    load_golf_data.clear()
                    return True, "Tee time removed."
        return False, "Tee time row not found."
    except Exception as e:
        return False, f"Error deleting tee time: {e}"


def claim_spot_in_sheet(sheet_url, tee_id, col_name, player_name):
    """Claims an open spot and logs the new player in joined_log so all scheduled players are notified."""
    client, err = get_gspread_client()
    if err:
        return False, err
    sid = extract_sheet_id(sheet_url)
    col_map = {"player1": 5, "player2": 6, "player3": 7, "player4": 8}
    col_idx = col_map[col_name]
    try:
        _ensure_tracking_columns_once(sid)
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        all_vals = ws_tee.get_all_values()
        headers = [h.strip().lower() for h in all_vals[0]] if all_vals else []
        idx_joined = headers.index("joined_log") if "joined_log" in headers else -1

        for r_idx, row in enumerate(all_vals[1:], start=2):
            if row and str(row[0]).strip() == str(tee_id).strip():
                current_val = row[col_idx - 1].strip() if len(row) >= col_idx else ""
                if current_val == "":
                    updates = [
                        {
                            "range": gspread.utils.rowcol_to_a1(r_idx, col_idx),
                            "values": [[player_name]],
                        }
                    ]
                    if idx_joined != -1 and player_name and player_name != CLOSED_SLOT_MARKER:
                        existing_joined = (
                            row[idx_joined].strip() if len(row) > idx_joined else ""
                        )
                        updated_joined = (
                            f"{existing_joined}|{player_name}"
                            if existing_joined
                            else player_name
                        )
                        updates.append(
                            {
                                "range": gspread.utils.rowcol_to_a1(r_idx, idx_joined + 1),
                                "values": [[updated_joined]],
                            }
                        )
                    ws_tee.batch_update(updates, value_input_option="USER_ENTERED")
                    load_golf_data.clear()
                    return True, "Spot claimed!"
                else:
                    load_golf_data.clear()
                    return False, "Someone just claimed that spot!"
        return False, "Tee time row not found."
    except Exception as e:
        return False, f"Error updating sheet: {e}"


def drop_player_from_spot_in_sheet(sheet_url, tee_id, col_name):
    """Clears a player's spot and logs their name in dropped_log in a single batch update."""
    client, err = get_gspread_client()
    if err:
        return False, err
    sid = extract_sheet_id(sheet_url)
    col_map = {"player1": 5, "player2": 6, "player3": 7, "player4": 8}
    col_idx = col_map[col_name]
    try:
        _ensure_tracking_columns_once(sid)
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        all_vals = ws_tee.get_all_values()
        headers = [h.strip().lower() for h in all_vals[0]] if all_vals else []
        idx_dropped = headers.index("dropped_log") if "dropped_log" in headers else -1

        for r_idx, row in enumerate(all_vals[1:], start=2):
            if row and str(row[0]).strip() == str(tee_id).strip():
                dropped_player = (
                    row[col_idx - 1].strip() if len(row) >= col_idx else ""
                )
                updates = [
                    {
                        "range": gspread.utils.rowcol_to_a1(r_idx, col_idx),
                        "values": [[""]],
                    }
                ]
                if (
                    idx_dropped != -1
                    and dropped_player
                    and dropped_player != CLOSED_SLOT_MARKER
                ):
                    existing_log = (
                        row[idx_dropped].strip() if len(row) > idx_dropped else ""
                    )
                    updated_log = (
                        f"{existing_log}|{dropped_player}"
                        if existing_log
                        else dropped_player
                    )
                    updates.append(
                        {
                            "range": gspread.utils.rowcol_to_a1(r_idx, idx_dropped + 1),
                            "values": [[updated_log]],
                        }
                    )
                ws_tee.batch_update(updates, value_input_option="USER_ENTERED")
                load_golf_data.clear()
                return True, "Spot opened up!"
        return False, "Tee time row not found."
    except Exception as e:
        return False, f"Error updating sheet: {e}"


def build_player_options(roster_df, placeholder="-- Select Player 1 --"):
    regulars, spares = [], []
    for _, row in roster_df.iterrows():
        name = str(row.get("player_name", "")).strip()
        status = str(row.get("status", "")).strip().lower()
        if not name:
            continue
        if status.startswith("s"):
            spares.append(f"{name} (Spare)")
        else:
            regulars.append(name)

    regulars.sort(key=lambda n: n.lower())
    spares.sort(key=lambda n: n.lower())

    return [placeholder] + regulars + spares + ["Other / Guest"]


# --- COMPACT SINGLE-LINE HEADER & SIDE-BY-SIDE ACTION BAR ---
st.markdown(
    '<div class="app-main-title">⛳ WSF Golf Day Registration</div>',
    unsafe_allow_html=True,
)

add_btn_label = "✖️ Close Form" if st.session_state.add_form_open else "➕ Post Booked Tee Time"

act_c1, act_c2 = st.columns([2.2, 1])
with act_c1:
    if st.button(
        add_btn_label,
        type="primary",
        use_container_width=True,
        key="toggle_add_form",
    ):
        st.session_state.add_form_open = not st.session_state.add_form_open
        st.rerun()
with act_c2:
    if st.button(
        "🔄 Refresh",
        type="secondary",
        use_container_width=True,
        key="refresh_sheet_btn",
    ):
        load_golf_data.clear()
        st.rerun()

tee_df, ros_df, err_msg = load_golf_data(DEFAULT_GOOGLE_SHEET_URL)
if err_msg:
    st.error(f"❌ {err_msg}")
    st.stop()

player1_options = build_player_options(ros_df, placeholder="-- Select Player 1 --")
today_date = local_today()

# --- POST NEW TEE TIME FORM ---
if st.session_state.add_form_open:
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            final_course = render_course_picker(
                current_course="",
                key_suffix="new",
            )
            booker_choice = st.selectbox(
                "Your Name (Player 1)",
                options=player1_options,
                key="new_booker_sel",
            )
            custom_booker = ""
            if booker_choice == "Other / Guest":
                custom_booker = st.text_input(
                    "Enter Guest Name:",
                    placeholder="Guest Full Name",
                    key="new_booker_guest",
                )
        with c2:
            t_date = st.date_input("Date", value=today_date, key="new_tee_date")
            formatted_new_time = render_time_ampm_picker(
                label_prefix="Tee",
                default_hour="8",
                default_min="30",
                default_ampm="AM",
                key_suffix="new",
            )
            total_spots = st.segmented_control(
                "# of Tee Times Booked",
                options=[2, 3, 4],
                default=4,
                selection_mode="single",
                key="new_total_spots",
            )
            total_spots = total_spots or 4

        if st.button(
            "Add Tee Time to Board",
            type="primary",
            use_container_width=True,
            key="submit_new_tee_btn",
        ):
            final_booker = (
                custom_booker.strip()
                if booker_choice == "Other / Guest"
                else booker_choice
            )

            if (
                not final_course
                or final_booker.startswith("-- Select Player")
                or final_booker == ""
            ):
                st.error(
                    "Please select or enter a Golf Course and your name."
                )
            else:
                existing_ids = pd.to_numeric(
                    tee_df["id"], errors="coerce"
                ).dropna()
                new_id = int(existing_ids.max()) + 1 if not existing_ids.empty else 1
                created_ts = datetime.now(timezone.utc).isoformat()
                p2_val = "" if total_spots >= 2 else CLOSED_SLOT_MARKER
                p3_val = "" if total_spots >= 3 else CLOSED_SLOT_MARKER
                p4_val = "" if total_spots >= 4 else CLOSED_SLOT_MARKER
                new_row = [
                    new_id,
                    final_course,
                    str(t_date),
                    formatted_new_time,
                    final_booker,
                    p2_val,
                    p3_val,
                    p4_val,
                    created_ts,
                    "",
                    "",
                    "",
                ]
                ok, msg = append_tee_time_to_sheet(
                    DEFAULT_GOOGLE_SHEET_URL, new_row
                )
                if ok:
                    st.session_state.add_form_open = False
                    open_cnt = total_spots - 1
                    st.toast(
                        f"Added {formatted_new_time} at {final_course} "
                        f"({total_spots} spots total, {open_cnt} open)! "
                        "Regulars will be emailed in 2 minutes.",
                        icon="⛳",
                    )
                    st.rerun()
                else:
                    st.error(msg)

# --- SPLIT ACTIVE (TODAY & UPCOMING) VS PAST TEE TIMES ---
if not tee_df.empty:
    tee_df["_parsed_date"] = tee_df["tee_date"].apply(parse_date_safe)
    tee_df["_parsed_time"] = tee_df["tee_time"].apply(parse_time_safe)
    tee_df["_sort_dt"] = tee_df.apply(
        lambda r: datetime.combine(r["_parsed_date"], r["_parsed_time"]),
        axis=1,
    )
    tee_df["_num_id"] = pd.to_numeric(tee_df["id"], errors="coerce").fillna(0)
    active_df = (
        tee_df[tee_df["_parsed_date"] >= today_date]
        .sort_values(by=["_sort_dt", "_num_id"], ascending=[True, True])
        .drop(columns=["_parsed_date", "_parsed_time", "_sort_dt", "_num_id"])
        .reset_index(drop=True)
    )
    past_df = (
        tee_df[tee_df["_parsed_date"] < today_date]
        .sort_values(by=["_sort_dt", "_num_id"], ascending=[False, False])
        .drop(columns=["_parsed_date", "_parsed_time", "_sort_dt", "_num_id"])
        .reset_index(drop=True)
    )
else:
    active_df = tee_df.copy()
    past_df = tee_df.copy()

# --- SECTION 2: ACTIVE FOURSOMES (TODAY & FUTURE DATES ONLY) ---
st.markdown("### 🏌️ Upcoming Foursomes")

if active_df.empty:
    st.info(
        "No upcoming tee times on the board. Tap 'Post Booked Tee Time' "
        "above after booking with the course to add one!"
    )
else:
    slot_options_by_num = {
        slot_num: build_player_options(ros_df, placeholder=f"-- Select Player {slot_num} --")
        for slot_num in (2, 3, 4)
    }

    for idx, row in active_df.iterrows():
        if idx % 2 == 0:
            cols = st.columns(2)
        tid = str(row["id"]).strip()
        try:
            color_idx = (int(float(tid)) - 1) % len(CARD_PALETTE)
        except Exception:
            color_idx = idx % len(CARD_PALETTE)
        card_theme = CARD_PALETTE[color_idx]

        is_today = parse_date_safe(row["tee_date"]) == today_date
        date_badge = (
            f"📅 {row['tee_date']} (TODAY)"
            if is_today
            else f"📅 {row['tee_date']}"
        )
        is_editing = tid in st.session_state.open_edit_ids

        with cols[idx % 2]:
            with st.container(border=True):
                st.markdown(
                    f'<div class="tee-card-color-{color_idx}" '
                    f'style="height: 8px; width: 100%; border-radius: 6px; '
                    f'background-color: {card_theme["border"]}; '
                    f'margin-bottom: 6px;"></div>',
                    unsafe_allow_html=True,
                )

                players = [
                    str(row[f"player{i}"]).strip() for i in range(1, 5)
                ]
                open_spots = players.count("")
                closed_spots = players.count(CLOSED_SLOT_MARKER)
                total_group_spots = 4 - closed_spots
                filled_spots = total_group_spots - open_spots
                booker_name = players[0] if players[0] else "Open"

                # Header row: Title + small inline pencil edit icon right beside it + status badge with booker name
                h_title, h_pencil, h_status = st.columns([3.8, 0.8, 2.1])
                with h_title:
                    st.markdown(
                        f"### {row['tee_time']} — {row['course_name']}"
                    )
                    st.caption(date_badge)
                with h_pencil:
                    if st.button(
                        "✏️",
                        key=f"inline_edit_{tid}",
                        help="Edit Date, Time, Course or Spots",
                        use_container_width=True,
                    ):
                        if is_editing:
                            st.session_state.open_edit_ids.discard(tid)
                        else:
                            st.session_state.open_edit_ids.add(tid)
                        st.rerun()
                with h_status:
                    if open_spots == 0:
                        st.error(
                            f"FULL ({filled_spots}/{total_group_spots}) • Booked by {booker_name}"
                        )
                    else:
                        st.success(
                            f"{open_spots} Open • Booked by {booker_name}"
                        )

                # Inline Edit Panel (opens directly when the pencil icon is tapped)
                if is_editing:
                    cur_h, cur_m, cur_ampm = split_12h_ampm(row["tee_time"])
                    cur_total_spots = max(2, min(4, total_group_spots))
                    with st.container(border=True):
                        edit_course = render_course_picker(
                            current_course=str(row["course_name"]),
                            key_suffix=f"edit_{tid}",
                        )
                        edit_date = st.date_input(
                            "Date",
                            value=parse_date_safe(row["tee_date"]),
                            key=f"ed_{tid}",
                        )
                        formatted_edit_time = render_time_ampm_picker(
                            label_prefix="Tee",
                            default_hour=cur_h,
                            default_min=cur_m,
                            default_ampm=cur_ampm,
                            key_suffix=f"edit_{tid}",
                        )
                        edit_total_spots = st.segmented_control(
                            "# of Tee Times Booked",
                            options=[2, 3, 4],
                            default=cur_total_spots,
                            selection_mode="single",
                            key=f"edit_spots_{tid}",
                        )
                        edit_total_spots = edit_total_spots or cur_total_spots

                        btn_c1, btn_c2 = st.columns(2)
                        with btn_c1:
                            save_edit = st.button(
                                "💾 Save Changes",
                                type="primary",
                                key=f"save_edit_{tid}",
                                use_container_width=True,
                            )
                        with btn_c2:
                            del_tee = st.button(
                                "🗑️ Delete",
                                key=f"del_tee_{tid}",
                                use_container_width=True,
                            )

                        if save_edit:
                            if not edit_course:
                                st.error(
                                    "Please select or enter a Golf Course."
                                )
                            else:
                                ok, msg = update_tee_details_in_sheet(
                                    DEFAULT_GOOGLE_SHEET_URL,
                                    tid,
                                    edit_course,
                                    str(edit_date),
                                    formatted_edit_time,
                                    new_total_spots=edit_total_spots,
                                )
                                if ok:
                                    st.session_state.open_edit_ids.discard(tid)
                                    st.toast("Tee time updated!", icon="✅")
                                    st.rerun()
                                else:
                                    st.error(msg)

                        if del_tee:
                            ok, msg = delete_tee_time_in_sheet(
                                DEFAULT_GOOGLE_SHEET_URL, tid
                            )
                            if ok:
                                st.session_state.open_edit_ids.discard(tid)
                                st.session_state.open_roster_ids.discard(tid)
                                st.toast(msg, icon="🗑️")
                                st.rerun()
                            else:
                                st.error(msg)

                is_roster_open = tid in st.session_state.open_roster_ids

                if is_roster_open:
                    roster_btn_lbl = "▲ Hide Players & Options"
                elif open_spots == 0:
                    roster_btn_lbl = f"👥 View / Edit Group ({filled_spots}/{total_group_spots} Full)"
                else:
                    spot_word = "Spot" if open_spots == 1 else "Spots"
                    roster_btn_lbl = f"🏌️ Join / Edit Group ({open_spots} {spot_word} Free)"

                if st.button(
                    roster_btn_lbl,
                    key=f"toggle_roster_{tid}",
                    type="primary" if (open_spots > 0 and not is_roster_open) else "secondary",
                    use_container_width=True,
                ):
                    if is_roster_open:
                        st.session_state.open_roster_ids.discard(tid)
                    else:
                        st.session_state.open_roster_ids.add(tid)
                    st.rerun()

                if is_roster_open:
                    for slot_num in [1, 2, 3, 4]:
                        col_name = f"player{slot_num}"
                        p_name = str(row[col_name]).strip()
                        role_suffix = " (Booker)" if slot_num == 1 else ""

                        if p_name == CLOSED_SLOT_MARKER:
                            continue
                        elif p_name:
                            p_col, drop_col = st.columns([3.2, 1], vertical_alignment="center")
                            with p_col:
                                st.markdown(
                                    f'<div class="player-slot-label"><strong>{slot_num}.</strong> {p_name}{role_suffix}</div>',
                                    unsafe_allow_html=True,
                                )
                            with drop_col:
                                if st.button(
                                    "✖ Drop",
                                    key=f"drop_{tid}_{slot_num}",
                                    help=f"Remove {p_name} to open this spot",
                                ):
                                    ok, msg = drop_player_from_spot_in_sheet(
                                        DEFAULT_GOOGLE_SHEET_URL,
                                        tid,
                                        col_name,
                                    )
                                    if ok:
                                        st.toast(
                                            f"Removed {p_name}. Spot {slot_num} is now open!",
                                            icon="🔄",
                                        )
                                        st.rerun()
                                    else:
                                        st.error(msg)
                        else:
                            slot_options = slot_options_by_num.get(
                                slot_num,
                                build_player_options(
                                    ros_df,
                                    placeholder=f"-- Select Player {slot_num} --",
                                ),
                            )
                            c_sel, c_btn = st.columns([3, 1])
                            with c_sel:
                                selected = st.selectbox(
                                    f"Spot {slot_num}",
                                    options=slot_options,
                                    key=f"sel_{tid}_{slot_num}",
                                    label_visibility="collapsed",
                                )
                                guest_name = ""
                                if selected == "Other / Guest":
                                    guest_name = st.text_input(
                                        "Guest Name",
                                        key=f"guest_{tid}_{slot_num}",
                                        placeholder="Enter guest name...",
                                        label_visibility="collapsed",
                                    )
                            with c_btn:
                                final_name = (
                                    guest_name.strip()
                                    if selected == "Other / Guest"
                                    else selected
                                )

                                is_ready = (
                                    final_name != ""
                                    and not final_name.startswith("-- Select Player")
                                )
                                if is_ready:
                                    st.markdown(
                                        '<span class="join-ready-hook" style="display:none;"></span>',
                                        unsafe_allow_html=True,
                                    )

                                if st.button(
                                    "Join",
                                    key=f"btn_{tid}_{slot_num}",
                                    use_container_width=True,
                                ):
                                    if not is_ready:
                                        st.toast("Select your name first!", icon="⚠️")
                                    else:
                                        ok, msg = claim_spot_in_sheet(
                                            DEFAULT_GOOGLE_SHEET_URL,
                                            tid,
                                            col_name,
                                            final_name,
                                        )
                                        if ok:
                                            st.rerun()
                                        else:
                                            st.warning(msg)
                                            st.rerun()

# --- OPTIONAL COLLAPSED HISTORY FOR PAST DATES ---
if not past_df.empty:
    st.divider()
    with st.expander(
        f"📜 Completed / Past Tee Times ({len(past_df)})",
        expanded=False,
    ):
        for _, prow in past_df.iterrows():
            foursome = [
                str(prow[f"player{i}"]).strip()
                for i in range(1, 5)
                if str(prow[f"player{i}"]).strip()
                not in ("", CLOSED_SLOT_MARKER)
            ]
            st.write(
                f"**{prow['tee_date']} — {prow['tee_time']} @ "
                f"{prow['course_name']}:** {', '.join(foursome)}"
            )
