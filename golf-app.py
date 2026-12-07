import streamlit as st
import pandas as pd
import json
import re
from datetime import datetime, time, date

try:
    import gspread
    from google.oauth2.service_account import Credentials
    HAS_GSPREAD = True
except ImportError:
    HAS_GSPREAD = False

st.set_page_config(page_title="WSF Golf Registration", page_icon="⛳", layout="wide")

# Mobile-first CSS matching your Hockey app style
st.markdown("""
<style>
div[data-testid="stButton"] button {
    border-radius: 12px !important;
    min-height: 46px !important;
    font-weight: 800 !important;
}
div[data-testid="stLinkButton"] a {
    border-radius: 10px !important;
    min-height: 44px !important;
    font-weight: 700 !important;
}
</style>
""", unsafe_allow_html=True)

# Your WSF Golf Google Sheet URL
DEFAULT_GOOGLE_SHEET_URL = "https://docs.google.com/spreadsheets/d/1R5Lj6JC90CJko_aI7hcB4FVwIXN2UjuocBkLZwJIJus/edit"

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
    try:
        return datetime.strptime(str(date_str).strip(), "%Y-%m-%d").date()
    except Exception:
        return date.today()

def parse_time_safe(time_str):
    s = str(time_str).strip()
    for fmt in ("%I:%M %p", "%H:%M", "%I:%M%p"):
        try:
            return datetime.strptime(s, fmt).time()
        except Exception:
            continue
    return time(8, 30)

def load_golf_data(sheet_url):
    client, err = get_gspread_client()
    if err:
        return None, None, err
    sid = extract_sheet_id(sheet_url)
    try:
        spreadsheet = client.open_by_key(sid)

        # Load Tee_Times
        ws_tee = spreadsheet.worksheet("Tee_Times")
        tee_records = ws_tee.get_all_records()
        tee_cols = ["id", "course_name", "tee_date", "tee_time", "player1", "player2", "player3", "player4"]
        tee_df = pd.DataFrame(tee_records) if tee_records else pd.DataFrame(columns=tee_cols)
        for c in tee_cols:
            if c not in tee_df.columns:
                tee_df[c] = ""
        tee_df = tee_df.fillna("")

        # Load Roster
        ws_ros = spreadsheet.worksheet("Roster")
        ros_records = ws_ros.get_all_records()
        ros_cols = ["player_name", "status", "handicap", "phone"]
        ros_df = pd.DataFrame(ros_records) if ros_records else pd.DataFrame(columns=ros_cols)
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
        return True, "Added!"
    except Exception as e:
        return False, f"Error saving tee time: {e}"

def update_tee_details_in_sheet(sheet_url, tee_id, new_course, new_date_str, new_time_str):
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
                    value_input_option="USER_ENTERED"
                )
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
                current_val = row[col_idx - 1].strip() if len(row) >= col_idx else ""
                if current_val == "":
                    ws_tee.update_cell(r_idx, col_idx, player_name)
                    return True, "Spot claimed!"
                else:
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
    return ["-- Select Player --"] + regulars + spares + ["Other / Guest"]

# --- UI HEADER & TOP BAR ---
st.title("⛳ WSF Golf Day Registration")

top_c1, top_c2 = st.columns(2)
with top_c1:
    if st.button("🔄 Refresh Sheet", type="secondary", use_container_width=True):
        st.rerun()
with top_c2:
    st.link_button("📄 Open Google Sheet", DEFAULT_GOOGLE_SHEET_URL, use_container_width=True)

tee_df, ros_df, err_msg = load_golf_data(DEFAULT_GOOGLE_SHEET_URL)
if err_msg:
    st.error(f"❌ {err_msg}")
    st.stop()

player_options = build_player_options(ros_df)

# --- SECTION 1: POST A NEW TEE TIME ---
with st.expander("➕ Post a Booked Tee Time (Captains)", expanded=False):
    with st.form("new_tee_time_form", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            course = st.text_input("Golf Course", placeholder="e.g., Ambassador Golf Club")
        with c2:
            t_date = st.date_input("Date")
        with c3:
            # step=300 gives a clean 5-minute dropdown time wheel
            t_time = st.time_input("Tee Time", value=time(8, 30), step=300)
        with c4:
            booker_choice = st.selectbox("Your Name (Player 1)", options=player_options)
            custom_booker = st.text_input("If Guest, enter name:", placeholder="Guest Full Name")

        if st.form_submit_button("Add Tee Time to Board", type="primary", use_container_width=True):
            final_booker = custom_booker.strip() if booker_choice == "Other / Guest" else booker_choice
            if not course.strip() or final_booker in ["", "-- Select Player --"]:
                st.error("Please enter the Golf Course and select or enter your name.")
            else:
                existing_ids = pd.to_numeric(tee_df["id"], errors="coerce").dropna()
                new_id = int(existing_ids.max()) + 1 if not existing_ids.empty else 1
                new_row = [
                    new_id,
                    course.strip(),
                    str(t_date),
                    t_time.strftime("%I:%M %p"),
                    final_booker,
                    "",
                    "",
                    ""
                ]
                ok, msg = append_tee_time_to_sheet(DEFAULT_GOOGLE_SHEET_URL, new_row)
                if ok:
                    st.success(f"Added {t_time.strftime('%I:%M %p')} at {course}!")
                    st.rerun()
                else:
                    st.error(msg)

st.divider()

# --- SECTION 2: AVAILABLE FOURSOMES ---
st.subheader("🏌️ Available Foursomes")

if tee_df.empty:
    st.info("No tee times posted yet. Expand the section above after booking with the course to add the first foursome!")
else:
    # Sort chronologically using parsed date and time
    tee_df["_sort_dt"] = tee_df.apply(
        lambda r: datetime.combine(parse_date_safe(r["tee_date"]), parse_time_safe(r["tee_time"])),
        axis=1
    )
    tee_df = tee_df.sort_values(by="_sort_dt").drop(columns=["_sort_dt"]).reset_index(drop=True)
    cols = st.columns(2)

    for idx, row in tee_df.iterrows():
        with cols[idx % 2]:
            with st.container(border=True):
                players = [str(row[f"player{i}"]).strip() for i in range(1, 5)]
                open_spots = players.count("")

                h1, h2 = st.columns([3, 1])
                with h1:
                    st.markdown(f"### {row['tee_time']} — {row['course_name']}")
                    st.caption(f"📅 {row['tee_date']}")
                with h2:
                    if open_spots == 0:
                        st.error("FULL (4/4)")
                    else:
                        st.success(f"{open_spots} Open")

                # Edit Date / Time / Course expander right inside the card
                with st.expander("✏️ Edit Date, Time or Course", expanded=False):
                    with st.form(f"edit_form_{row['id']}"):
                        ec1, ec2, ec3 = st.columns([2, 1.5, 1.5])
                        with ec1:
                            edit_course = st.text_input("Course", value=str(row["course_name"]), key=f"ec_{row['id']}")
                        with ec2:
                            edit_date = st.date_input("Date", value=parse_date_safe(row["tee_date"]), key=f"ed_{row['id']}")
                        with ec3:
                            edit_time = st.time_input(
                                "Time",
                                value=parse_time_safe(row["tee_time"]),
                                step=300,
                                key=f"et_{row['id']}"
                            )

                        btn_c1, btn_c2 = st.columns(2)
                        with btn_c1:
                            save_edit = st.form_submit_button("💾 Save Changes", type="primary", use_container_width=True)
                        with btn_c2:
                            del_tee = st.form_submit_button("🗑️ Delete Tee Time", use_container_width=True)

                        if save_edit:
                            if not edit_course.strip():
                                st.error("Course name cannot be empty.")
                            else:
                                ok, msg = update_tee_details_in_sheet(
                                    DEFAULT_GOOGLE_SHEET_URL,
                                    row["id"],
                                    edit_course.strip(),
                                    str(edit_date),
                                    edit_time.strftime("%I:%M %p")
                                )
                                if ok:
                                    st.rerun()
                                else:
                                    st.error(msg)

                        if del_tee:
                            ok, msg = delete_tee_time_in_sheet(DEFAULT_GOOGLE_SHEET_URL, row["id"])
                            if ok:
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
                                key=f"sel_{row['id']}_{slot_num}",
                                label_visibility="collapsed"
                            )
                            guest_name = ""
                            if selected == "Other / Guest":
                                guest_name = st.text_input(
                                    "Guest Name",
                                    key=f"guest_{row['id']}_{slot_num}",
                                    placeholder="Enter guest name...",
                                    label_visibility="collapsed"
                                )
                        with c_btn:
                            if st.button("Join", key=f"btn_{row['id']}_{slot_num}", use_container_width=True):
                                final_name = guest_name.strip() if selected == "Other / Guest" else selected
                                if final_name in ["", "-- Select Player --"]:
                                    st.toast("Select your name first!", icon="⚠️")
                                else:
                                    ok, msg = claim_spot_in_sheet(DEFAULT_GOOGLE_SHEET_URL, row["id"], col_name, final_name)
                                    if ok:
                                        st.rerun()
                                    else:
                                        st.warning(msg)
                                        st.rerun()