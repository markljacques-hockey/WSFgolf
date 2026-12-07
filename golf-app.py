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

LOCAL_COURSES = [
    "Ambassador Golf Club",
    "Belleview Golf Club",
    "Coachwood Golf & Country Club",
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
    ["-- Select Golf Course --"]
    + LOCAL_COURSES
    + ["Other / Out of Town"]
)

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


def render_course_picker(current_course="", key_suffix=""):
    """Dropdown of local courses plus write-in box for out-of-town courses."""
    cur = str(current_course).strip()
    if cur in LOCAL_COURSES:
        default_idx = COURSE_OPTIONS.index(cur)
        default_custom = ""
    elif cur:
        default_idx = COURSE_OPTIONS.index("Other / Out of Town")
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
    custom_course = st.text_input(
        "If Other / Out of Town, enter course name:",
        value=default_custom,
        placeholder="e.g., Forest City National (London)",
        key=f"course_custom_{key_suffix}",
    )

    if chosen_opt == "Other / Out of Town":
        return custom_course.strip()
    if chosen_opt == "-- Select Golf Course --":
        return ""
    return chosen_opt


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
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        all_vals = ws_tee.get_all_values()
        for r_idx, row in enumerate(all_vals[1:], start=2):
            if row and str(row[0]).strip() == str(tee_id).strip():
                ws_tee.delete_rows(r_idx)
                load_golf_data.clear()
                return True, "Tee time removed."
        return False, "Tee time row not found."
    except Exception as e:
        return False, f"Error deleting tee time: {e}"


def claim_spot_in_sheet(sheet_url, tee_id, col_name, player_name):
    client, err = get_gspread_client()
    if err:
        return False, err
    sid = extract_sheet_id(sheet_url)
    col_map = {"player1": 5, "player2": 6, "player3": 7, "player4": 8}
    col_idx = col_map[col_name]
    try:
        spreadsheet = client.open_by_key(sid)
        ws_tee = spreadsheet.worksheet("Tee_Times")
        all_vals = ws_tee.get_all_values()
        for r_idx, row in enumerate(all_vals[1:], start=2):
            if row and str(row[0]).strip() == str(tee_id).strip():
                if len(row) >= col_idx:
                    current_val = row[col_idx - 1].strip()
                else:
                    current_val = ""
                if current_val == "":
                    ws_tee.update_cell(r_idx, col_idx, player_name)
                    load_golf_data.clear()
                    return True, "Spot claimed!"
                else:
                    load_golf_data.clear()
                    return False, "Someone just claimed that spot!"
        return False, "Tee time row not found."
    except Exception as e:
        return False, f"Error updating sheet: {e}"


def build_player_options(roster_df):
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

    return ["-- Select Player --"] + regulars + spares + ["Other / Guest"]


# --- UI HEADER & TOP BAR ---
st.title("⛳ WSF Golf Day Registration")

if st.button("🔄 Refresh Sheet", type="secondary", use_container_width=True):
    load_golf_data.clear()
    st.rerun()

tee_df, ros_df, err_msg = load_golf_data(DEFAULT_GOOGLE_SHEET_URL)
if err_msg:
    st.error(f"❌ {err_msg}")
    st.stop()

player_options = build_player_options(ros_df)
today_date = local_today()

# --- SECTION 1: POST A NEW TEE TIME (Prominent Green Button) ---
if st.session_state.add_form_open:
    add_btn_label = "✖️ Close New Tee Time Form"
else:
    add_btn_label = "➕ Post a Booked Tee Time"

if st.button(
    add_btn_label,
    type="primary",
    use_container_width=True,
    key="toggle_add_form",
):
    st.session_state.add_form_open = not st.session_state.add_form_open
    st.rerun()

if st.session_state.add_form_open:
    with st.container(border=True):
        with st.form("new_tee_time_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                final_course = render_course_picker(
                    current_course="",
                    key_suffix="new",
                )
                booker_choice = st.selectbox(
                    "Your Name (Player 1)",
                    options=player_options,
                )
                custom_booker = st.text_input(
                    "If Guest, enter name:",
                    placeholder="Guest Full Name",
                )
            with c2:
                t_date = st.date_input("Date", value=today_date)
                formatted_new_time = render_time_ampm_picker(
                    label_prefix="Tee",
                    default_slot="8:30",
                    default_ampm="AM",
                    key_suffix="new",
                )

            submitted = st.form_submit_button(
                "Add Tee Time to Board",
                type="primary",
                use_container_width=True,
            )
            if submitted:
                if booker_choice == "Other / Guest":
                    final_booker = custom_booker.strip()
                else:
                    final_booker = booker_choice

                if not final_course or final_booker in ["", "-- Select Player --"]:
                    st.error(
                        "Please select or enter a Golf Course and your name."
                    )
                else:
                    existing_ids = pd.to_numeric(
                        tee_df["id"], errors="coerce"
                    ).dropna()
                    new_id = int(existing_ids.max()) + 1 if not existing_ids.empty else 1
                    new_row = [
                        new_id,
                        final_course,
                        str(t_date),
                        formatted_new_time,
                        final_booker,
                        "",
                        "",
                        "",
                    ]
                    ok, msg = append_tee_time_to_sheet(
                        DEFAULT_GOOGLE_SHEET_URL, new_row
                    )
                    if ok:
                        st.session_state.add_form_open = False
                        st.toast(
                            f"Added {formatted_new_time} at {final_course}!",
                            icon="⛳",
                        )
                        st.rerun()
                    else:
                        st.error(msg)

st.divider()

# --- SPLIT ACTIVE (TODAY & UPCOMING) VS PAST TEE TIMES ---
if not tee_df.empty:
    tee_df["_parsed_date"] = tee_df["tee_date"].apply(parse_date_safe)
    tee_df["_sort_dt"] = tee_df.apply(
        lambda r: datetime.combine(
            r["_parsed_date"], parse_time_safe(r["tee_time"])
        ),
        axis=1,
    )
    active_df = (
        tee_df[tee_df["_parsed_date"] >= today_date]
        .sort_values(by="_sort_dt")
        .drop(columns=["_parsed_date", "_sort_dt"])
        .reset_index(drop=True)
    )
    past_df = (
        tee_df[tee_df["_parsed_date"] < today_date]
        .sort_values(by="_sort_dt", ascending=False)
        .drop(columns=["_parsed_date", "_sort_dt"])
        .reset_index(drop=True)
    )
else:
    active_df = tee_df.copy()
    past_df = tee_df.copy()

# --- SECTION 2: ACTIVE FOURSOMES (TODAY & FUTURE DATES ONLY) ---
st.subheader("🏌️ Upcoming & Today's Foursomes")

if active_df.empty:
    st.info(
        "No upcoming tee times on the board. Tap 'Post a Booked Tee Time' "
        "above after booking with the course to add one!"
    )
else:
    cols = st.columns(2)

    for idx, row in active_df.iterrows():
        tid = str(row["id"]).strip()
        color_idx = idx % len(CARD_PALETTE)
        is_today = parse_date_safe(row["tee_date"]) == today_date
        if is_today:
            date_badge = f"📅 {row['tee_date']} (TODAY)"
        else:
            date_badge = f"📅 {row['tee_date']}"
        is_editing = tid in st.session_state.open_edit_ids

        with cols[idx % 2]:
            with st.container(border=True):
                st.markdown(
                    f'<span class="tee-card-color-{color_idx}" '
                    f'style="display:none;"></span>',
                    unsafe_allow_html=True,
                )

                players = [
                    str(row[f"player{i}"]).strip() for i in range(1, 5)
                ]
                open_spots = players.count("")

                h1, h2 = st.columns([3, 1])
                with h1:
                    st.markdown(
                        f"### {row['tee_time']} — {row['course_name']}"
                    )
                    st.caption(date_badge)
                with h2:
                    if open_spots == 0:
                        st.error("FULL (4/4)")
                    else:
                        st.success(f"{open_spots} Open")

                if is_editing:
                    toggle_lbl = "▲ Close Edit"
                else:
                    toggle_lbl = "✏️ Edit Date, Time or Course"

                if st.button(
                    toggle_lbl,
                    key=f"toggle_edit_{tid}",
                    use_container_width=True,
                ):
                    if is_editing:
                        st.session_state.open_edit_ids.discard(tid)
                    else:
                        st.session_state.open_edit_ids.add(tid)
                    st.rerun()

                if is_editing:
                    cur_slot, cur_ampm = split_12h_ampm(row["tee_time"])
                    with st.container(border=True):
                        with st.form(f"edit_form_{tid}"):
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
                                default_slot=cur_slot,
                                default_ampm=cur_ampm,
                                key_suffix=f"edit_{tid}",
                            )

                            btn_c1, btn_c2 = st.columns(2)
                            with btn_c1:
                                save_edit = st.form_submit_button(
                                    "💾 Save Changes",
                                    type="primary",
                                    use_container_width=True,
                                )
                            with btn_c2:
                                del_tee = st.form_submit_button(
                                    "🗑️ Delete Tee Time",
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
                                    st.toast("Tee time removed.", icon="🗑️")
                                    st.rerun()
                                else:
                                    st.error(msg)

                st.write(f"**1. (Booker):** {row['player1']}")

                for slot_num in [2, 3, 4]:
                    col_name = f"player{slot_num}"
                    p_name = str(row[col_name]).strip()

                    if p_name:
                        st.write(f"**{slot_num}.** {p_name}")
                    else:
                        c_sel, c_btn = st.columns([3, 1])
                        with c_sel:
                            selected = st.selectbox(
                                f"Spot {slot_num}",
                                options=player_options,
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
                            if st.button(
                                "Join",
                                key=f"btn_{tid}_{slot_num}",
                                use_container_width=True,
                            ):
                                if selected == "Other / Guest":
                                    final_name = guest_name.strip()
                                else:
                                    final_name = selected

                                if final_name in ["", "-- Select Player --"]:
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
            ]
            st.write(
                f"**{prow['tee_date']} — {prow['tee_time']} @ "
                f"{prow['course_name']}:** {', '.join(foursome)}"
            )
