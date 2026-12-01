import streamlit as st
import pandas as pd
import numpy as np
import requests
import urllib.parse
import re
import math
import json
import xml.etree.ElementTree as ET
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from scipy.stats import poisson
import plotly.graph_objects as go

# ==============================================================================
# PAGE CONFIG & FORENSIC DARK TERMINAL STYLING
# ==============================================================================
st.set_page_config(
    page_title="QUANT PITCH // Monte Carlo, HT/FT, Exact Score & Sports Terminal",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    .stApp { background-color: #070B12; color: #E5EDF5; }
    section[data-testid="stSidebar"] { background-color: #0B111D; border-right: 1px solid #1C2940; }

    .terminal-header {
        background: linear-gradient(135deg, #0D1726 0%, #09131F 55%, #082924 100%);
        border: 1px solid #1B3A4B;
        border-left: 4px solid #00F5A0;
        border-radius: 12px;
        padding: 18px 24px;
        margin-bottom: 16px;
    }
    .terminal-title { font-size: 1.7rem; font-weight: 800; letter-spacing: 0.5px; color: #FFFFFF; margin: 0; }
    .terminal-sub { color: #94AAC6; font-size: 0.9rem; margin-top: 4px; }

    .panel-card {
        background: #0D1522;
        border: 1px solid #1C2B42;
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
    .inspector-box {
        background: linear-gradient(145deg, #0B192C 0%, #091220 65%, #092420 100%);
        border: 1px solid #1E445A;
        border-left: 4px solid #00D9F5;
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
    .fire-box {
        background: linear-gradient(135deg, #240D12 0%, #170F1E 50%, #0D1522 100%);
        border: 1.5px solid #FF5E3A;
        border-left: 5px solid #FF5E3A;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
    .joker-box {
        background: linear-gradient(135deg, #1A1030 0%, #10162B 60%, #0B1B2B 100%);
        border: 1.5px solid #A855F7;
        border-left: 5px solid #C084FC;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
    .surprise-box {
        background: linear-gradient(135deg, #2A1D06 0%, #181326 60%, #0D1522 100%);
        border: 1.5px solid #F59E0B;
        border-left: 5px solid #FBBF24;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
    .leg-card {
        background: #0A111D;
        border: 1px solid #1B2B44;
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .arb-card {
        background: linear-gradient(135deg, #09211B 0%, #0D1726 100%);
        border: 1px solid #00F5A0;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 12px;
    }
    .odd-pill {
        display: inline-block; background: rgba(0, 245, 160, 0.14); color: #00F5A0;
        border: 1px solid #00F5A0; border-radius: 8px; padding: 3px 10px; font-weight: 800; font-size: 0.92rem;
    }
    .pick-title-won {
        color: #00F5A0 !important;
        font-size: 1.05rem;
        font-weight: 800;
    }
    .pick-title-lost {
        color: #FF4D6D !important;
        font-size: 1.05rem;
        font-weight: 800;
    }
    .pick-title-pending {
        color: #00D9F5 !important;
        font-size: 1.05rem;
        font-weight: 800;
    }
    .outcome-sub-won {
        color: #00F5A0;
        font-weight: 800;
        font-size: 0.92rem;
        margin-top: 4px;
    }
    .outcome-sub-lost {
        color: #FF4D6D;
        font-weight: 800;
        font-size: 0.92rem;
        margin-top: 4px;
    }
    .big-score-box {
        background: #0B1422;
        border: 1px solid #243854;
        border-radius: 10px;
        padding: 10px 16px;
        margin: 8px 0 12px 0;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
    }
    .big-score-item {
        font-size: 1.25rem;
        font-weight: 900;
        letter-spacing: 0.4px;
    }

    .odd-pill-lost {
        display: inline-block; background: rgba(255, 77, 109, 0.18); color: #FF4D6D;
        border: 1px solid #FF4D6D; border-radius: 8px; padding: 3px 10px; font-weight: 800; font-size: 0.92rem;
    }
    .ft-score-pill {
        display: inline-block; background: rgba(255, 77, 109, 0.12); color: #FFD0D8;
        border: 1px solid rgba(255, 77, 109, 0.55); border-radius: 8px; padding: 3px 10px; font-weight: 800; font-size: 0.86rem;
    }
    .fair-pill {
        display: inline-block; background: rgba(0, 217, 245, 0.12); color: #67E8F9;
        border: 1px solid #0891B2; border-radius: 8px; padding: 3px 10px; font-weight: 700; font-size: 0.85rem;
    }
    .live-badge {
        display: inline-block; background: rgba(255, 59, 92, 0.16); color: #FF4D6D;
        border: 1px solid #FF4D6D; border-radius: 999px; padding: 2px 10px; font-size: 0.75rem; font-weight: 700;
    }
    .pre-badge {
        display: inline-block; background: rgba(0, 217, 245, 0.12); color: #00D9F5;
        border: 1px solid #00D9F5; border-radius: 999px; padding: 2px 10px; font-size: 0.75rem; font-weight: 700;
    }
    .ft-badge {
        display: inline-block; background: rgba(142, 164, 192, 0.14); color: #9CB0C9;
        border: 1px solid #3C4F6B; border-radius: 999px; padding: 2px 10px; font-size: 0.75rem; font-weight: 700;
    }
    .bar-track {
        width: 100%; height: 9px; background: #162236; border-radius: 999px; overflow: hidden; margin-top: 4px;
    }
    .bar-fill-green { height: 100%; background: linear-gradient(90deg, #00C896, #00F5A0); border-radius: 999px; }
    .bar-fill-cyan { height: 100%; background: linear-gradient(90deg, #0284C7, #00D9F5); border-radius: 999px; }
    .bar-fill-amber { height: 100%; background: linear-gradient(90deg, #D97706, #FBBF24); border-radius: 999px; }
    .bar-fill-red { height: 100%; background: linear-gradient(90deg, #E11D48, #FF5E3A); border-radius: 999px; }
    .danger-box {
        background: rgba(255, 77, 109, 0.12); border: 1px solid #FF4D6D;
        border-radius: 8px; padding: 8px 12px; margin-top: 8px; font-size: 0.85rem; color: #FFD0D8;
    }
    .alert-box {
        background: rgba(0, 245, 160, 0.10); border: 1px solid #00F5A0;
        border-radius: 8px; padding: 8px 12px; margin-top: 8px; font-size: 0.85rem; color: #B8FFE4;
    }
    div[data-testid="metric-container"] {
        background-color: #0D1522; border: 1px solid #1B2A41; border-radius: 10px; padding: 12px 16px;
    }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; flex-wrap: wrap; }
    .stTabs [data-baseweb="tab"] {
        background-color: #0D1522; border: 1px solid #1C2940; border-radius: 8px;
        padding: 8px 16px; color: #9CB0C9; font-weight: 600;
    }
    .stTabs [aria-selected="true"] {
        background-color: #112A33 !important; border-color: #00F5A0 !important; color: #00F5A0 !important;
    }
</style>
""",
    unsafe_allow_html=True,
)

# ==============================================================================
# CONSTANTS & CONFIG
# ==============================================================================
ESPN_LEAGUES = {
    "🇬🇷 Super League Greece": "gre.1",
    "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League": "eng.1",
    "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Championship": "eng.2",
    "🇪🇸 La Liga": "esp.1",
    "🇮🇹 Serie A": "ita.1",
    "🇩🇪 Bundesliga": "ger.1",
    "🇫🇷 Ligue 1": "fra.1",
    "🏆 Champions League": "uefa.champions",
    "🏆 Europa League": "uefa.europa",
    "🏆 Conference League": "uefa.europa.conf",
    "🇳🇱 Eredivisie": "ned.1",
    "🇵🇹 Liga Portugal": "por.1",
    "🇹🇷 Super Lig": "tur.1",
    "🇧🇪 Belgian Pro League": "bel.1",
    "🇧🇷 Brasileirao": "bra.1",
    "🇦🇷 Liga Profesional": "arg.1",
    "🇲🇽 Liga MX": "mex.1",
    "🇺🇸 MLS": "usa.1",
}

FD_LEAGUES = {
    "🇬🇷 Super League Greece (G1)": "G1",
    "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League (E0)": "E0",
    "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Championship (E1)": "E1",
    "🇪🇸 La Liga (SP1)": "SP1",
    "🇮🇹 Serie A (I1)": "I1",
    "🇩🇪 Bundesliga (D1)": "D1",
    "🇫🇷 Ligue 1 (F1)": "F1",
    "🇳🇱 Eredivisie (N1)": "N1",
    "🇵🇹 Liga Portugal (P1)": "P1",
    "🇹🇷 Super Lig (T1)": "T1",
    "🇧🇪 Jupiler Pro League (B1)": "B1",
}

ODDS_API_SPORTS = {
    "🇬🇷 Super League Greece": "soccer_greece_super_league",
    "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League": "soccer_epl",
    "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Championship": "soccer_efl_champ",
    "🇪🇸 La Liga": "soccer_spain_la_liga",
    "🇮🇹 Serie A": "soccer_italy_serie_a",
    "🇩🇪 Bundesliga": "soccer_germany_bundesliga",
    "🇫🇷 Ligue 1": "soccer_france_ligue_one",
    "🏆 Champions League": "soccer_uefa_champs_league",
    "🏆 Europa League": "soccer_uefa_europa_league",
    "🏆 Conference League": "soccer_uefa_europa_conference_league",
    "🇹🇷 Super Lig": "soccer_turkey_super_league",
    "🇳🇱 Eredivisie": "soccer_netherlands_eredivisie",
    "🇵🇹 Primeira Liga": "soccer_portugal_primeira_liga",
}

NEGATIVE_NEWS_KEYWORDS = [
    "injury", "injured", "out for", "suspended", "red card", "doubtful", "ruled out",
    "misses", "sidelined", "hamstring", "acl", "surgery", "ban", "strike",
    "sacked", "fired", "resign", "crisis", "unpaid", "protest", "rotated",
    "investigation", "match fixing", "fixing", "allegations", "sanction", "points deduction",
    "τραυματισμ", "εκτός αποστολής", "απουσίες", "τιμωρημέν", "απολύθ", "παραίτηση",
    "κρίση", "απλήρωτ", "ένταση", "πρόεδρος", "διαιτητ", "στημέν", "ύποπτ", "θλάση",
]

POSITIVE_NEWS_KEYWORDS = [
    "returns", "back in training", "fit to play", "boost", "unbeaten", "winning streak",
    "confident", "full squad", "key player back", "record win", "dominant",
    "επιστρέφει", "ετοιμοπόλεμ", "νίκη", "σερί", "αήττητ", "φορμαρισμέν", "πλήρης αποστολή",
]

PICK_LABELS_GR = {
    "H": "1 (Νίκη Γηπεδούχου)",
    "D": "X (Ισοπαλία)",
    "A": "2 (Νίκη Φιλοξενούμενου)",
    "1X": "1X (Διπλή Ευκαιρία)",
    "X2": "X2 (Διπλή Ευκαιρία)",
    "12": "12 (Νικητής / Χωρίς Ισοπαλία)",
    "O15": "Over 1.5 Γκολ",
    "O25": "Over 2.5 Γκολ",
    "U25": "Under 2.5 Γκολ",
    "O35": "Over 3.5 Γκολ",
    "U35": "Under 3.5 Γκολ",
    "BTTS": "Goal / Goal (BTTS)",
    "NG": "No Goal",
    "1_O15": "1 & Over 1.5 Γκολ",
    "2_O15": "2 & Over 1.5 Γκολ",
    "BTTS_O25": "Goal/Goal & Over 2.5",
    "HT_1": "Ημίχρονο: 1",
    "HT_X": "Ημίχρονο: X",
    "HT_2": "Ημίχρονο: 2",
    "HTFT_11": "Η/Τ: 1/1",
    "HTFT_X1": "Η/Τ: X/1",
    "HTFT_XX": "Η/Τ: X/X",
    "HTFT_X2": "Η/Τ: X/2",
    "HTFT_22": "Η/Τ: 2/2",
}

VENUE_COORDS = {
    "karaiskakis": (37.946, 23.664, "Αθήνα / Πειραιάς"),
    "toumba": (40.634, 22.972, "Θεσσαλονίκη"),
    "opap": (38.033, 23.725, "Νέα Φιλαδέλφεια"),
    "apostolos nikolaidis": (37.988, 23.753, "Αθήνα"),
    "emirates": (51.555, -0.108, "Λονδίνο"),
    "anfield": (53.431, -2.961, "Λίβερπουλ"),
    "etihad": (53.483, -2.200, "Μάντσεστερ"),
    "old trafford": (53.463, -2.291, "Μάντσεστερ"),
    "stamford bridge": (51.482, -0.191, "Λονδίνο"),
    "tottenham": (51.604, -0.066, "Λονδίνο"),
    "bernabeu": (40.453, -3.688, "Μαδρίτη"),
    "camp nou": (41.381, 2.123, "Βαρκελώνη"),
    "metropolitano": (40.436, -3.599, "Μαδρίτη"),
    "san siro": (45.478, 9.124, "Μιλάνο"),
    "allianz stadium": (45.109, 7.641, "Τορίνο"),
    "allianz arena": (48.219, 11.625, "Μόναχο"),
    "westfalenstadion": (51.493, 7.452, "Ντόρτμουντ"),
    "parc des princes": (48.841, 2.253, "Παρίσι"),
    "velodrome": (43.270, 5.396, "Μασσαλία"),
    "johan cruijff": (52.314, 4.942, "Άμστερνταμ"),
    "de kuip": (51.894, 4.523, "Ρότερνταμ"),
    "da luz": (38.753, -9.185, "Λισαβόνα"),
    "do dragao": (41.162, -8.584, "Πόρτο"),
    "rams park": (41.103, 29.001, "Κωνσταντινούπολη"),
    "sukru saracoglu": (40.988, 29.037, "Κωνσταντινούπολη"),
}

LEAGUE_DEFAULT_COORDS = {
    "gre.1": (37.984, 23.728, "Ελλάδα"),
    "eng.1": (51.507, -0.128, "Αγγλία"),
    "eng.2": (52.486, -1.890, "Αγγλία"),
    "esp.1": (40.417, -3.704, "Ισπανία"),
    "ita.1": (41.903, 12.496, "Ιταλία"),
    "ger.1": (52.520, 13.405, "Γερμανία"),
    "fra.1": (48.857, 2.352, "Γαλλία"),
    "ned.1": (52.368, 4.904, "Ολλανδία"),
    "por.1": (38.722, -9.139, "Πορτογαλία"),
    "tur.1": (41.008, 28.978, "Τουρκία"),
}


def md_bold_to_html(text):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", str(text))


def render_bar(label, pct, color_class="bar-fill-green", right_text=None):
    pct_clamped = float(np.clip(pct, 0.0, 100.0))
    r_txt = right_text if right_text is not None else f"{pct_clamped:.1f}%"
    st.markdown(
        f"""
        <div style="margin-bottom:8px;">
            <div style="display:flex; justify-content:space-between; font-size:0.83rem; color:#C8D8EA;">
                <span>{label}</span>
                <b>{r_txt}</b>
            </div>
            <div class="bar-track">
                <div class="{color_class}" style="width:{pct_clamped:.1f}%;"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# DATA FEEDS: ESPN LIVE & STANDINGS, WEATHER (OPEN-METEO), NEWS, FD, ODDS API
# ==============================================================================
def american_to_decimal(us_odd):
    try:
        val = float(us_odd)
        if val == 0:
            return None
        if val > 0:
            return round(1.0 + (val / 100.0), 2)
        return round(1.0 + (100.0 / abs(val)), 2)
    except Exception:
        return None


def _parse_espn_moneyline(odds_obj):
    res = {}
    if not isinstance(odds_obj, dict):
        return res
    h_ml = odds_obj.get("homeTeamOdds", {}).get("moneyLine")
    a_ml = odds_obj.get("awayTeamOdds", {}).get("moneyLine")
    d_ml = odds_obj.get("drawOdds", {}).get("moneyLine")
    if h_ml is not None:
        res["H"] = american_to_decimal(h_ml)
    if a_ml is not None:
        res["A"] = american_to_decimal(a_ml)
    if d_ml is not None:
        res["D"] = american_to_decimal(d_ml)
    return {k: v for k, v in res.items() if v and v > 1.02}


def fetch_espn_league_scoreboard(league_label, league_slug, date_str=None):
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_slug}/scoreboard"
    params = {"dates": date_str} if date_str else {}
    try:
        r = requests.get(url, params=params, timeout=9)
        if r.status_code != 200:
            return []
        data = r.json()
        matches = []
        for ev in data.get("events", []):
            comp = ev.get("competitions", [{}])[0]
            status = comp.get("status", {})
            state = status.get("type", {}).get("state", "pre")
            clock = status.get("displayClock", "")
            short_detail = status.get("type", {}).get("shortDetail", "")
            competitors = comp.get("competitors", [])
            home = next((c for c in competitors if c.get("homeAway") == "home"), None)
            away = next((c for c in competitors if c.get("homeAway") == "away"), None)
            if not home or not away:
                continue

            odds_list = comp.get("odds", [])
            odds_obj = odds_list[0] if odds_list else {}
            odds_summary = odds_obj.get("details", "") if isinstance(odds_obj, dict) else ""
            over_under = odds_obj.get("overUnder", None) if isinstance(odds_obj, dict) else None
            espn_ml = _parse_espn_moneyline(odds_obj)

            def rec_str(c):
                recs = c.get("records", [])
                return recs[0].get("summary", "") if recs else ""

            venue_obj = comp.get("venue", {})
            v_name = venue_obj.get("fullName", "")
            v_city = venue_obj.get("address", {}).get("city", "")
            v_country = venue_obj.get("address", {}).get("country", "")
            location_str = ", ".join([x for x in [v_city, v_country] if x]) or v_name

            matches.append(
                {
                    "event_id": ev.get("id"),
                    "league_label": league_label,
                    "league_slug": league_slug,
                    "date": ev.get("date", ""),
                    "state": state,
                    "clock": clock,
                    "detail": short_detail,
                    "home_id": str(home.get("team", {}).get("id", "")),
                    "away_id": str(away.get("team", {}).get("id", "")),
                    "home_name": home.get("team", {}).get("displayName", "Home"),
                    "away_name": away.get("team", {}).get("displayName", "Away"),
                    "home_score": str(home.get("score", "0")),
                    "away_score": str(away.get("score", "0")),
                    "home_form": home.get("form", ""),
                    "away_form": away.get("form", ""),
                    "home_record": rec_str(home),
                    "away_record": rec_str(away),
                    "venue": v_name,
                    "location": location_str,
                    "odds_summary": odds_summary,
                    "over_under": over_under,
                    "espn_ml": espn_ml,
                }
            )
        return matches
    except Exception:
        return []


def fetch_all_espn_matches(selected_labels, date_str=None):
    all_matches = []
    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = [
            ex.submit(fetch_espn_league_scoreboard, lbl, ESPN_LEAGUES[lbl], date_str)
            for lbl in selected_labels
            if lbl in ESPN_LEAGUES
        ]
        for f in futures:
            all_matches.extend(f.result())
    order = {"in": 0, "pre": 1, "post": 2}
    all_matches.sort(key=lambda x: (order.get(x["state"], 3), x["date"]))
    return all_matches


def fetch_espn_standings(league_slug):
    url = f"https://site.api.espn.com/apis/v2/sports/soccer/{league_slug}/standings"
    out = {}
    try:
        r = requests.get(url, timeout=8)
        if r.status_code != 200:
            return out
        data = r.json()
        children = data.get("children", [])
        entries = []
        for ch in children:
            entries.extend(ch.get("standings", {}).get("entries", []))
        if not entries and "standings" in data:
            entries = data["standings"].get("entries", [])

        total_teams = max(len(entries), 1)
        for idx, ent in enumerate(entries, start=1):
            team = ent.get("team", {})
            t_name = team.get("displayName", "")
            t_id = str(team.get("id", ""))
            stats = {s.get("name"): s.get("value", 0.0) for s in ent.get("stats", [])}
            gp = float(stats.get("gamesPlayed", 0.0))
            gf = float(stats.get("pointsFor", 0.0))
            ga = float(stats.get("pointsAgainst", 0.0))
            pts = float(stats.get("points", 0.0))
            rank = int(stats.get("rank", idx)) if stats.get("rank") else idx
            wins = int(stats.get("wins", 0))
            draws = int(stats.get("ties", 0))
            losses = int(stats.get("losses", 0))

            rec = {
                "team": t_name,
                "rank": rank,
                "total_teams": total_teams,
                "gp": max(gp, 1.0),
                "raw_gp": int(gp),
                "gf_pg": gf / gp if gp > 0 else 1.35,
                "ga_pg": ga / gp if gp > 0 else 1.35,
                "pts": int(pts),
                "ppg": pts / gp if gp > 0 else 1.35,
                "wdl": f"{wins}-{draws}-{losses}",
            }
            if t_name:
                out[t_name.lower()] = rec
            if t_id:
                out[t_id] = rec
        return out
    except Exception:
        return out


def fetch_multiple_standings(league_slugs):
    standings_map = {}
    unique_slugs = list(set(league_slugs))
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_espn_standings, slug): slug for slug in unique_slugs}
        for f, slug in futs.items():
            standings_map[slug] = f.result()
    return standings_map


def fetch_espn_match_summary(league_slug, event_id):
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_slug}/summary"
    try:
        r = requests.get(url, params={"event": event_id}, timeout=8)
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:
        return None


def parse_espn_stats(summary_json):
    if not summary_json:
        return {}, {}
    teams = summary_json.get("boxscore", {}).get("teams", [])
    if len(teams) < 2:
        return {}, {}

    def extract(team_obj):
        out = {}
        for s in team_obj.get("statistics", []):
            name = s.get("name", "")
            val = s.get("displayValue", "0")
            try:
                num = float(str(val).replace("%", "").strip())
            except Exception:
                num = 0.0
            out[name] = num
        return out

    home_obj = next((t for t in teams if t.get("homeAway") == "home"), teams[0])
    away_obj = next((t for t in teams if t.get("homeAway") == "away"), teams[1])
    return extract(home_obj), extract(away_obj)


def calc_live_pressure(stats):
    sot = stats.get("shotsOnTarget", 0.0)
    shots = stats.get("totalShots", 0.0)
    corners = stats.get("wonCorners", 0.0)
    poss = stats.get("possessionPct", 50.0)
    raw = (sot * 8.0) + (shots * 2.5) + (corners * 3.5) + (max(poss - 50.0, 0.0) * 0.6)
    return float(np.clip(raw, 0, 100))


def fetch_espn_team_recent_results(team_id, league_slug, limit=6):
    if not team_id:
        return [], 5
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_slug}/teams/{team_id}/schedule"
    try:
        r = requests.get(url, timeout=8)
        if r.status_code != 200:
            return [], 5
        data = r.json()
        events = data.get("events", [])
        finished = []
        for ev in events:
            comp = ev.get("competitions", [{}])[0]
            st = comp.get("status", {}).get("type", {})
            if st.get("state") != "post":
                continue
            competitors = comp.get("competitors", [])
            home = next((c for c in competitors if c.get("homeAway") == "home"), None)
            away = next((c for c in competitors if c.get("homeAway") == "away"), None)
            if not home or not away:
                continue
            h_name = home.get("team", {}).get("displayName", "Home")
            a_name = away.get("team", {}).get("displayName", "Away")
            h_sc = str(home.get("score", {}).get("displayValue", home.get("score", "0")))
            a_sc = str(away.get("score", {}).get("displayValue", away.get("score", "0")))
            dt_str = ev.get("date", "")[:10]
            finished.append({
                "date": dt_str,
                "home": h_name,
                "away": a_name,
                "score": f"{h_sc} - {a_sc}",
                "match_str": f"{h_name} {h_sc}-{a_sc} {a_name}",
            })
        finished.sort(key=lambda x: x["date"], reverse=True)
        rest_days = 5
        if finished and finished[0]["date"]:
            try:
                last_dt = datetime.strptime(finished[0]["date"], "%Y-%m-%d")
                rest_days = max(1, min(14, (datetime.now() - last_dt).days))
            except Exception:
                rest_days = 5
        return finished[:limit], rest_days
    except Exception:
        return [], 5


def fetch_venue_weather(venue_name, league_slug):
    v_low = (venue_name or "").lower()
    coords = None
    for k, val in VENUE_COORDS.items():
        if k in v_low:
            coords = val
            break
    if not coords:
        coords = LEAGUE_DEFAULT_COORDS.get(league_slug, (48.857, 2.352, "Ευρώπη"))

    lat, lon, area_lbl = coords
    url = "https://api.open-meteo.com/v1/forecast"
    try:
        r = requests.get(
            url,
            params={"latitude": lat, "longitude": lon, "current_weather": True},
            timeout=6,
        )
        if r.status_code != 200:
            return {"area": area_lbl, "temp": 14.0, "wind": 10.0, "weather_code": 0, "summary": f"{area_lbl}: 14°C, ήπιος καιρός"}
        cw = r.json().get("current_weather", {})
        temp = float(cw.get("temperature", 14.0))
        wind = float(cw.get("windspeed", 10.0))
        wcode = int(cw.get("weathercode", 0))
        cond = "Καθαρός/Ήπιος"
        if wcode in (51, 53, 55, 61, 63, 65, 80, 81, 82):
            cond = "Βροχή (βρεγμένο τερέν)"
        elif wcode in (71, 73, 75, 85, 86):
            cond = "Χιόνι/Ψύχος"
        elif wcode >= 95:
            cond = "Καταιγίδα"
        elif wind >= 28:
            cond = "Δυνατός Άνεμος"
        return {
            "area": area_lbl,
            "temp": temp,
            "wind": wind,
            "weather_code": wcode,
            "summary": f"{area_lbl}: {temp:.0f}°C, άνεμος {wind:.0f} km/h ({cond})",
        }
    except Exception:
        return {"area": area_lbl, "temp": 14.0, "wind": 10.0, "weather_code": 0, "summary": f"{area_lbl}: 14°C, ήπιες συνθήκες"}


def load_fd_csv(season_code, league_code):
    url = f"https://www.football-data.co.uk/mmz4281/{season_code}/{league_code}.csv"
    try:
        df = pd.read_csv(url)
        if df.empty or "HomeTeam" not in df.columns:
            return None
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR"]).copy()
        df["DateParsed"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
        df = df.dropna(subset=["DateParsed"]).sort_values("DateParsed").reset_index(drop=True)
        return df
    except Exception:
        return None


def fetch_google_news(query, lang="en", max_items=12):
    q_enc = urllib.parse.quote(query)
    if lang == "el":
        url = f"https://news.google.com/rss/search?q={q_enc}&hl=el&gl=GR&ceid=GR:el"
    else:
        url = f"https://news.google.com/rss/search?q={q_enc}&hl=en-US&gl=US&ceid=US:en"
    try:
        r = requests.get(url, timeout=6)
        if r.status_code != 200:
            return []
        root = ET.fromstring(r.content)
        items = []
        for item in root.findall(".//item")[:max_items]:
            title = item.findtext("title", "")
            link = item.findtext("link", "")
            pub = item.findtext("pubDate", "")
            title_low = title.lower()
            neg_hits = [kw for kw in NEGATIVE_NEWS_KEYWORDS if kw in title_low]
            pos_hits = [kw for kw in POSITIVE_NEWS_KEYWORDS if kw in title_low]
            items.append(
                {
                    "title": title,
                    "link": link,
                    "pubDate": pub,
                    "flags": neg_hits,
                    "pos_flags": pos_hits,
                }
            )
        return items
    except Exception:
        return []


def quick_team_news_signal(team_name, league_slug=""):
    lang = "el" if league_slug == "gre.1" else "en"
    q = f'"{team_name}" football OR injury OR lineup' if lang == "en" else f'"{team_name}" ποδόσφαιρο OR τραυματισμός OR αποστολή'
    items = fetch_google_news(q, lang=lang, max_items=6)
    neg_flags, pos_flags = [], []
    flagged_headline = ""
    for it in items:
        if it["flags"]:
            neg_flags.extend(it["flags"])
            if not flagged_headline:
                flagged_headline = it["title"]
        if it["pos_flags"]:
            pos_flags.extend(it["pos_flags"])

    unique_neg = list(dict.fromkeys(neg_flags))[:4]
    unique_pos = list(dict.fromkeys(pos_flags))[:3]
    impact = max(-0.14, -0.045 * len(unique_neg)) + min(0.06, 0.025 * len(unique_pos))
    return {
        "neg_count": len(unique_neg),
        "pos_count": len(unique_pos),
        "neg_flags": unique_neg,
        "pos_flags": unique_pos,
        "headline": flagged_headline or (items[0]["title"] if items else ""),
        "net_impact": round(impact, 3),
    }


def fetch_odds_api(api_key, sport_key, markets="h2h,totals", regions="eu,uk"):
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
    params = {
        "apiKey": api_key.strip(),
        "regions": regions,
        "markets": markets,
        "oddsFormat": "decimal",
    }
    try:
        r = requests.get(url, params=params, timeout=12)
        remaining = r.headers.get("x-requests-remaining", "?")
        if r.status_code != 200:
            return None, f"API Error {r.status_code}: {r.text[:180]}", remaining
        return r.json(), None, remaining
    except Exception as e:
        return None, str(e), "?"



def haversine_km(lat1, lon1, lat2, lon2):
    r_earth = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * (math.sin(dl / 2.0) ** 2)
    return 2.0 * r_earth * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def resolve_coords(name_or_slug):
    low = str(name_or_slug or "").lower()
    for k, val in VENUE_COORDS.items():
        if k in low:
            return val[0], val[1], val[2]
    if low in LEAGUE_DEFAULT_COORDS:
        v = LEAGUE_DEFAULT_COORDS[low]
        return v[0], v[1], v[2]
    return 48.857, 2.352, "Ευρώπη"


def fetch_espn_team_schedule_context(team_id, league_slug, limit=6):
    if not team_id:
        return [], 5, False, "Δεν υπάρχουν πρόσφατα στοιχεία"
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_slug}/teams/{team_id}/schedule"
    try:
        r = requests.get(url, timeout=8)
        if r.status_code != 200:
            return [], 5, False, "Δεν υπάρχουν πρόσφατα στοιχεία"
        data = r.json()
        events = data.get("events", [])
        finished = []
        for ev in events:
            comp = ev.get("competitions", [{}])[0]
            st = comp.get("status", {}).get("type", {})
            if st.get("state") != "post":
                continue
            competitors = comp.get("competitors", [])
            home = next((c for c in competitors if c.get("homeAway") == "home"), None)
            away = next((c for c in competitors if c.get("homeAway") == "away"), None)
            if not home or not away:
                continue
            h_name = home.get("team", {}).get("displayName", "Home")
            a_name = away.get("team", {}).get("displayName", "Away")
            h_sc = str(home.get("score", {}).get("displayValue", home.get("score", "0")))
            a_sc = str(away.get("score", {}).get("displayValue", away.get("score", "0")))
            dt_str = ev.get("date", "")[:10]
            finished.append({
                "date": dt_str,
                "home": h_name,
                "away": a_name,
                "score": f"{h_sc} - {a_sc}",
                "match_str": f"{h_name} {h_sc}-{a_sc} {a_name}",
            })
        finished.sort(key=lambda x: x["date"], reverse=True)

        rest_days = 5
        had_midweek = False
        last_perf = "Άγνωστο"

        if finished:
            last_g = finished[0]
            last_perf = f"{last_g['match_str']} ({last_g['date']})"
            try:
                d0 = datetime.strptime(last_g["date"], "%Y-%m-%d")
                rest_days = max(1, min(21, (datetime.now() - d0).days))
                if rest_days <= 4:
                    had_midweek = True
                if len(finished) >= 2 and finished[1]["date"]:
                    d1 = datetime.strptime(finished[1]["date"], "%Y-%m-%d")
                    gap_prev = abs((d0 - d1).days)
                    if gap_prev <= 4:
                        had_midweek = True
            except Exception:
                pass

        return finished[:limit], rest_days, had_midweek, last_perf
    except Exception:
        return [], 5, False, "Δεν υπάρχουν πρόσφατα στοιχεία"


def extract_referee_from_summary(summary_json):
    if not summary_json or not isinstance(summary_json, dict):
        return "Δεν έχει ανακοινωθεί επίσημα"
    officials = summary_json.get("gameInfo", {}).get("officials", [])
    if officials and isinstance(officials, list):
        names = [o.get("displayName") or o.get("fullName") for o in officials if o.get("displayName") or o.get("fullName")]
        if names:
            return names[0]
    return "Δεν έχει ανακοινωθεί επίσημα"

# ==============================================================================
# DIXON-COLES + MONTE CARLO SIMULATION ENGINE (HT, FT, HT/FT, EXACT SCORE, COMBOS)
# ==============================================================================
def simulate_match_monte_carlo(lam_h, lam_a, n_sims=4000, rho=-0.08, seed=42):
    """
    Runs Monte Carlo match simulations split into First Half (46% of match intensity)
    and Second Half (54% of match intensity) with Dixon-Coles low-score correlation.
    Computes exact probabilities & top exact scorelines + HT/FT + Combos.
    """
    lam_h = float(np.clip(lam_h, 0.15, 4.8))
    lam_a = float(np.clip(lam_a, 0.15, 4.8))
    rng = np.random.default_rng(seed)

    # First-half & second-half goal lambdas
    ht_lh, ht_la = lam_h * 0.45, lam_a * 0.45
    sh_lh, sh_la = lam_h * 0.55, lam_a * 0.55

    h1 = rng.poisson(ht_lh, size=n_sims)
    a1 = rng.poisson(ht_la, size=n_sims)
    h2 = rng.poisson(sh_lh, size=n_sims)
    a2 = rng.poisson(sh_la, size=n_sims)

    # Dixon-Coles correlation nudge on 0-0 / 1-0 / 0-1 / 1-1 full-time outcomes
    ft_h = h1 + h2
    ft_a = a1 + a2

    # Analytical Dixon-Coles matrix for crisp exact scoreline & baseline market calibration
    max_g = 8
    h_pmf = poisson.pmf(np.arange(max_g + 1), lam_h)
    a_pmf = poisson.pmf(np.arange(max_g + 1), lam_a)
    mat = np.outer(h_pmf, a_pmf)
    mat[0, 0] *= max(0.01, 1.0 - (lam_h * lam_a * rho))
    mat[0, 1] *= max(0.01, 1.0 + (lam_h * rho))
    mat[1, 0] *= max(0.01, 1.0 + (lam_a * rho))
    mat[1, 1] *= max(0.01, 1.0 - rho)
    mat = mat / mat.sum()

    # Exact scoreline ranking (top 6 scores)
    flat_idx = np.argsort(mat.ravel())[::-1][:6]
    top_scores = []
    for idx in flat_idx:
        i, j = np.unravel_index(idx, mat.shape)
        p_sc = float(mat[i, j])
        fair_sc = round(min(95.0, 1.0 / max(p_sc, 0.005)), 2)
        stx_sc = round(max(2.50, fair_sc * 0.88), 2)
        top_scores.append({
            "score": f"{i}-{j}",
            "prob_pct": round(p_sc * 100.0, 1),
            "fair_odd": fair_sc,
            "stoiximan_est": stx_sc,
        })

    # Monte Carlo probabilities across all markets
    p_h = float(np.mean(ft_h > ft_a))
    p_d = float(np.mean(ft_h == ft_a))
    p_a = float(np.mean(ft_a > ft_h))

    p_1x = float(np.mean(ft_h >= ft_a))
    p_x2 = float(np.mean(ft_a >= ft_h))
    p_12 = float(np.mean(ft_h != ft_a))

    tot_goals = ft_h + ft_a
    p_o15 = float(np.mean(tot_goals >= 2))
    p_o25 = float(np.mean(tot_goals >= 3))
    p_u25 = float(np.mean(tot_goals <= 2))
    p_o35 = float(np.mean(tot_goals >= 4))
    p_u35 = float(np.mean(tot_goals <= 3))

    p_btts = float(np.mean((ft_h >= 1) & (ft_a >= 1)))
    p_ng = 1.0 - p_btts

    p_1_o15 = float(np.mean((ft_h > ft_a) & (tot_goals >= 2)))
    p_2_o15 = float(np.mean((ft_a > ft_h) & (tot_goals >= 2)))
    p_btts_o25 = float(np.mean((ft_h >= 1) & (ft_a >= 1) & (tot_goals >= 3)))

    # Half-Time (HT)
    p_ht1 = float(np.mean(h1 > a1))
    p_htx = float(np.mean(h1 == a1))
    p_ht2 = float(np.mean(a1 > h1))

    # Half-Time / Full-Time (HT/FT)
    ht_res = np.where(h1 > a1, "1", np.where(h1 == a1, "X", "2"))
    ft_res = np.where(ft_h > ft_a, "1", np.where(ft_h == ft_a, "X", "2"))
    htft_arr = np.char.add(np.char.add(ht_res, "/"), ft_res)

    def mc_p(mask_or_label):
        if isinstance(mask_or_label, str):
            return float(np.mean(htft_arr == mask_or_label))
        return float(np.mean(mask_or_label))

    return {
        "H": p_h, "D": p_d, "A": p_a,
        "1X": p_1x, "X2": p_x2, "12": p_12,
        "O15": p_o15, "O25": p_o25, "U25": p_u25, "O35": p_o35, "U35": p_u35,
        "BTTS": p_btts, "NG": p_ng,
        "1_O15": p_1_o15, "2_O15": p_2_o15, "BTTS_O25": p_btts_o25,
        "HT_1": p_ht1, "HT_X": p_htx, "HT_2": p_ht2,
        "HTFT_11": mc_p("1/1"), "HTFT_X1": mc_p("X/1"), "HTFT_XX": mc_p("X/X"),
        "HTFT_X2": mc_p("X/2"), "HTFT_22": mc_p("2/2"),
        "likely_score": top_scores[0]["score"] if top_scores else "1-1",
        "top_scores": top_scores,
        "exp_total_goals": round(float(np.mean(tot_goals)), 2),
        "lam_h": round(lam_h, 2),
        "lam_a": round(lam_a, 2),
        "n_sims": n_sims,
    }


def dixon_coles_matrix(lam_h, lam_a, rho=-0.08, max_goals=8):
    """Wrapper using Monte Carlo + Dixon-Coles simulation."""
    return simulate_match_monte_carlo(lam_h, lam_a, n_sims=3000, rho=rho)


def form_score(form_str):
    if not form_str or not isinstance(form_str, str):
        return 0.5
    chars = [c.upper() for c in form_str if c.upper() in ("W", "D", "L")]
    if not chars:
        return 0.5
    weights = np.linspace(0.7, 1.3, len(chars))
    pts = np.array([1.0 if c == "W" else (0.35 if c == "D" else 0.0) for c in chars])
    return float(np.sum(pts * weights) / np.sum(weights))


def _lookup_standing(standings_dict, team_id, team_name):
    if not standings_dict:
        return None
    if team_id and team_id in standings_dict:
        return standings_dict[team_id]
    low = team_name.lower()
    if low in standings_dict:
        return standings_dict[low]
    for k, v in standings_dict.items():
        if isinstance(k, str) and (low in k or k in low) and len(k) > 3:
            return v
    return None


def _motivation_note(rank, total_teams, team_name):
    if not rank or not total_teams or total_teams < 6:
        return ""
    if rank <= 3:
        return f"{team_name} σε μάχη τίτλου/Ευρώπης (#{rank})"
    if rank >= total_teams - 3:
        return f"{team_name} «καίγεται» για παραμονή (#{rank}/{total_teams})"
    return ""


def inspector_ai_verdict(
    match, h_st, a_st, h_news, a_news, probs, best_pick,
    h_rest=5, a_rest=5, weather_info=None,
    h_midweek=False, a_midweek=False, h_last_perf="", a_last_perf="",
    travel_km=0.0, referee_name="Δεν έχει ανακοινωθεί επίσημα"
):
    hn, an = match["home_name"], match["away_name"]
    lam_h, lam_a = probs["lam_h"], probs["lam_a"]
    exp_g = probs["exp_total_goals"]
    venue = match.get("venue") or match.get("location") or "Έδρα Γηπεδούχου"

    home_adv = f"Έδρα ({venue}): "
    if h_st and h_st["rank"] <= 4:
        home_adv += f"η {hn} έχει ισχυρή έδρα (#{h_st['rank']})"
    else:
        home_adv += f"η {hn} παίζει μπροστά στο κοινό της ({match.get('home_record') or 'έδρα'})"
    if match.get("away_record"):
        home_adv += f" — εκτός έδρας {an}: `{match['away_record']}`."
    else:
        home_adv += "."

    if h_rest <= 3 and a_rest >= 6:
        fatigue_note = f"Κούραση: η {hn} έχει μόνο {h_rest} ημέρες ξεκούρασης vs {a_rest} της {an} (μειονέκτημα φρεσκάδας στο β' ημίχρονο)."
    elif a_rest <= 3 and h_rest >= 6:
        fatigue_note = f"Κούραση: η {an} έρχεται από πυκνό πρόγραμμα ({a_rest} μέρες ξεκούραση vs {h_rest} της {hn})."
    else:
        fatigue_note = f"Φρεσκάδα/Κούραση: {hn} ({h_rest} μέρες από τελευταίο ματς) vs {an} ({a_rest} μέρες)."

    w_txt = weather_info["summary"] if weather_info else "Ήπιες συνθήκες"
    if weather_info and (weather_info.get("weather_code", 0) >= 51 or weather_info.get("wind", 0) >= 28):
        weather_note = f"Καιρός ({w_txt}): δυσμενείς συνθήκες που μπορούν να ρίξουν τον ρυθμό/ακρίβεια."
    else:
        weather_note = f"Καιρός ({w_txt}): δεν δείχνει ακραίο εμπόδιο στο παιχνίδι."

    hf, af = match.get("home_form", ""), match.get("away_form", "")
    form_txt = f"Φόρμα: {hn} [{hf or '-'}] | {an} [{af or '-'}]."
    if h_st and a_st:
        tactical = (
            f"{form_txt} Στατιστικά: {hn} (#{h_st['rank']}, {h_st['gf_pg']:.2f} GF / {h_st['ga_pg']:.2f} GA) "
            f"vs {an} (#{a_st['rank']}, {a_st['gf_pg']:.2f} GF / {a_st['ga_pg']:.2f} GA) → Monte Carlo xG {lam_h:.2f} - {lam_a:.2f} (σύνολο {exp_g:.2f})."
        )
    else:
        tactical = f"{form_txt} Προσομοίωση Monte Carlo ({probs.get('n_sims', 3000)} runs) δίνει {lam_h:.2f} – {lam_a:.2f} xG (σύνολο {exp_g:.2f})."

    risk_items = []
    if h_news.get("neg_count", 0) > 0:
        risk_items.append(f"{hn} red flags ({', '.join(h_news['neg_flags'])})")
    if a_news.get("neg_count", 0) > 0:
        risk_items.append(f"{an} red flags ({', '.join(a_news['neg_flags'])})")

    if risk_items:
        news_audit = "Εντοπίστηκαν σήματα/απουσίες/παράγοντες: " + " | ".join(risk_items) + "."
    else:
        news_audit = "Δεν εντοπίστηκαν σοβαρά red flags απουσιών ή κρίσης στα πρόσφατα δημοσιεύματα."

    trap_score = min(95, 16 + (len(risk_items) * 22) + (14 if min(h_rest, a_rest) <= 3 else 0) + (12 if match.get("state") == "in" else 0))
    if match.get("state") == "in":
        trap_note = f"LIVE IN-PLAY ({match.get('clock', '')}, σκορ {match.get('home_score')}-{match.get('away_score')}): υπολόγισε το τρέχον σκορ & χρόνο."
    elif probs["D"] >= 0.30:
        trap_note = f"Υψηλή πιθανότητα ισοπαλίας ({probs['D']*100:.1f}%): προσοχή σε «κλειστό» ματς."
    elif len(risk_items) >= 2:
        trap_note = "Αυξημένη μεταβλητότητα από ειδήσεις/απουσίες → προτίμησε διπλή ευκαιρία ή μικρότερο ποντάρισμα."
    else:
        trap_note = "Κανονικό προφίλ μεταβλητότητας χωρίς έντονο σημάδι παγίδας."

    verdict = (
        f"Κορυφαίο σήμα Inspector (Monte Carlo): <b>{best_pick['pick_label']}</b> @ <b>{best_pick['odd']:.2f}</b> "
        f"(Stoiximan Est. <b>{best_pick.get('stoiximan_odd', best_pick['odd'])}</b>, Fair <b>{best_pick['fair_odd']}</b>, "
        f"Edge <b>{best_pick['edge_pct']:+.1f}%</b>, Confidence <b>{best_pick['conf_score']}/100</b>)."
    )

    mw_h_txt = "ΝΑΙ (ματς εντός ≤4 ημερών)" if h_midweek else "Όχι"
    mw_a_txt = "ΝΑΙ (ματς εντός ≤4 ημερών)" if a_midweek else "Όχι"
    schedule_note = (
        f"Πρόγραμμα εβδομάδας: {hn} midweek={mw_h_txt} (τελευταίο: {h_last_perf or '-'}) | "
        f"{an} midweek={mw_a_txt} (τελευταίο: {a_last_perf or '-'})."
    )

    travel_note = (
        f"Απόσταση ταξιδιού φιλοξενούμενου ({an}): ~{travel_km:.0f} km προς {venue}. "
        f"Επίδραση έδρας: {'Υψηλή' if (h_st and h_st['rank'] <= 5) else 'Κανονική/Μέτρια'}."
    )

    st_h_txt = f"#{h_st['rank']}/{h_st['total_teams']} ({h_st['pts']}β, {h_st['ppg']:.2f} PPG)" if h_st else "N/A"
    st_a_txt = f"#{a_st['rank']}/{a_st['total_teams']} ({a_st['pts']}β, {a_st['ppg']:.2f} PPG)" if a_st else "N/A"
    mot_h = _motivation_note(h_st["rank"], h_st["total_teams"], hn) if h_st else ""
    mot_a = _motivation_note(a_st["rank"], a_st["total_teams"], an) if a_st else ""
    mot_joined = " • ".join([x for x in [mot_h, mot_a] if x]) or "Κανονικό κίνητρο πρωταθλήματος"
    motivation_note_full = f"Βαθμολογία: {hn} {st_h_txt} vs {an} {st_a_txt} | Κίνητρο: {mot_joined}."

    ref_note = f"Διαιτητής: {referee_name}."
    bad_news_items = []
    if h_news.get("neg_flags"):
        bad_news_items.append(f"{hn}: {', '.join(h_news['neg_flags'])}")
    if a_news.get("neg_flags"):
        bad_news_items.append(f"{an}: {', '.join(a_news['neg_flags'])}")
    bad_news_note = ("Κακές ειδήσεις / Red flags: " + " | ".join(bad_news_items)) if bad_news_items else "Κακές ειδήσεις: Δεν καταγράφηκαν αρνητικά σήματα."

    quant_note = (
        f"Quantitative Μοντέλο: MC xG {lam_h:.2f} - {lam_a:.2f} (σύνολο {exp_g:.2f}) | "
        f"Πιθανότητες 1/X/2: {probs['H']*100:.1f}% / {probs['D']*100:.1f}% / {probs['A']*100:.1f}% | "
        f"BTTS: {probs['BTTS']*100:.1f}% | Over 2.5: {probs['O25']*100:.1f}%."
    )

    return {
        "home_adv": home_adv,
        "fatigue_note": fatigue_note,
        "weather_note": weather_note,
        "schedule_note": schedule_note,
        "travel_note": travel_note,
        "motivation_note_full": motivation_note_full,
        "ref_note": ref_note,
        "bad_news_note": bad_news_note,
        "quant_note": quant_note,
        "tactical": tactical,
        "news_audit": news_audit,
        "trap_note": trap_note,
        "trap_score": trap_score,
        "verdict": verdict,
    }


def _build_reason_clean(
    match, pick_code, odd, fair_odd, prob, edge_pct, lam_h, lam_a,
    h_st, a_st, h_news, a_news, odds_type, h_rest=5, a_rest=5, weather_info=None,
    base_lam_h=1.42, base_lam_a=1.15
):
    parts = []
    hn, an = match["home_name"], match["away_name"]
    state_now = match.get("state", "pre")
    sc_txt = f"{match.get('home_score', '0')} - {match.get('away_score', '0')}"
    if state_now == "post":
        parts.append(f"<b>Τελικό Σκορ (FT):</b> <b>{hn} {sc_txt} {an}</b>.")
    elif state_now == "in":
        parts.append(f"<b>Τρέχον Σκορ (LIVE {match.get('clock', '')}):</b> <b>{hn} {sc_txt} {an}</b>.")
    else:
        parts.append(f"<b>Κατάσταση:</b> Προ-αγωνιστικό ({match.get('detail', 'PRE')}).")

    stx_val = round(max(1.12, (1.0 / max(0.04, min(0.92, prob))) * 0.925), 2)
    parts.append(
        f"<b>xG από πριν:</b> {base_lam_h:.2f} – {base_lam_a:.2f} | "
        f"<b>Monte Carlo xG:</b> {lam_h:.2f} – {lam_a:.2f} "
        f"(Πιθ. <b>{prob*100:.1f}%</b>, Fair <b>{fair_odd:.2f}</b> vs {odds_type} <b>{odd:.2f}</b> [Stoiximan Est. <b>{stx_val}</b>], Edge <b>{edge_pct:+.1f}%</b>)."
    )
    if h_st and a_st:
        parts.append(
            f"<b>Στατιστικά:</b> {hn} (#{h_st['rank']}, {h_st['gf_pg']:.2f} GF / {h_st['ga_pg']:.2f} GA) "
            f"vs {an} (#{a_st['rank']}, {a_st['gf_pg']:.2f} GF / {a_st['ga_pg']:.2f} GA)."
        )
    hf, af = match.get("home_form", ""), match.get("away_form", "")
    if hf or af:
        parts.append(f"<b>Φόρμα:</b> {hn} [{hf or '-'}] | {an} [{af or '-'}].")
    parts.append(f"<b>Έδρα & Ξεκούραση:</b> {match.get('venue') or 'Έδρα'} | ξεκούραση {h_rest}μ vs {a_rest}μ.")
    if weather_info:
        parts.append(f"<b>Καιρός:</b> {weather_info['summary']}.")

    m_notes = []
    if h_st:
        n1 = _motivation_note(h_st["rank"], h_st["total_teams"], hn)
        if n1:
            m_notes.append(n1)
    if a_st:
        n2 = _motivation_note(a_st["rank"], a_st["total_teams"], an)
        if n2:
            m_notes.append(n2)
    if m_notes:
        parts.append("<b>Κίνητρο:</b> " + " • ".join(m_notes) + ".")

    news_notes = []
    if h_news and h_news.get("neg_count", 0) > 0:
        news_notes.append(f"{hn} red flags: {', '.join(h_news['neg_flags'])}")
    elif h_news and h_news.get("pos_count", 0) > 0:
        news_notes.append(f"{hn} θετικά νέα: {', '.join(h_news['pos_flags'])}")
    if a_news and a_news.get("neg_count", 0) > 0:
        news_notes.append(f"{an} red flags: {', '.join(a_news['neg_flags'])}")
    elif a_news and a_news.get("pos_count", 0) > 0:
        news_notes.append(f"{an} θετικά νέα: {', '.join(a_news['pos_flags'])}")

    if news_notes:
        parts.append("<b>Ειδήσεις/Παράγοντες:</b> " + " | ".join(news_notes) + ".")
    else:
        parts.append("<b>Ειδήσεις/Παράγοντες:</b> Χωρίς έκτακτα red flags απουσιών/κρίσης.")

    return " ".join(parts)



def strip_postmatch_leakage(m, h_st, a_st):
    """
    Strictly removes this match's own result from ESPN standings & form strings
    when m["state"] == "post", preventing post-match look-ahead leakage.
    Returns (h_st_pre, a_st_pre, h_form_pre, a_form_pre, scrubbed_bool).
    """
    h_form = str(m.get("home_form", "") or "")
    a_form = str(m.get("away_form", "") or "")
    if str(m.get("state", "pre")).lower() != "post":
        return h_st, a_st, h_form, a_form, False

    try:
        hs = int(str(m.get("home_score", "0")).strip())
        as_ = int(str(m.get("away_score", "0")).strip())
    except Exception:
        return h_st, a_st, h_form, a_form, False

    def _rewind_standing(st_obj, gf_match, ga_match):
        if not st_obj or not isinstance(st_obj, dict):
            return st_obj
        cp = dict(st_obj)
        old_gp = float(cp.get("gp", 1.0))
        if old_gp > 1.0:
            new_gp = old_gp - 1.0
            tot_gf = max(0.0, float(cp.get("gf_pg", 1.35)) * old_gp - float(gf_match))
            tot_ga = max(0.0, float(cp.get("ga_pg", 1.35)) * old_gp - float(ga_match))
            pts_match = 3 if gf_match > ga_match else (1 if gf_match == ga_match else 0)
            new_pts = max(0, int(cp.get("pts", 0)) - pts_match)
            cp["gp"] = new_gp
            cp["raw_gp"] = max(0, int(cp.get("raw_gp", int(old_gp))) - 1)
            cp["gf_pg"] = tot_gf / new_gp
            cp["ga_pg"] = tot_ga / new_gp
            cp["pts"] = new_pts
            cp["ppg"] = new_pts / new_gp
        return cp

    h_st_pre = _rewind_standing(h_st, hs, as_)
    a_st_pre = _rewind_standing(a_st, as_, hs)

    # Strip the match's own W/D/L from form string (ESPN appends latest result)
    def _rewind_form(f_str, expected_char):
        clean = [c.upper() for c in f_str if c.upper() in ("W", "D", "L")]
        if not clean:
            return ""
        if clean[-1] == expected_char:
            clean = clean[:-1]
        elif clean[0] == expected_char:
            clean = clean[1:]
        else:
            clean = clean[:-1]
        return "".join(clean)

    h_exp = "W" if hs > as_ else ("D" if hs == as_ else "L")
    a_exp = "W" if as_ > hs else ("D" if hs == as_ else "L")
    h_form_pre = _rewind_form(h_form, h_exp)
    a_form_pre = _rewind_form(a_form, a_exp)

    return h_st_pre, a_st_pre, h_form_pre, a_form_pre, True

def analyze_single_match_deep(
    m, standings_map, news_cache=None, h_rest=5, a_rest=5, weather_info=None
):
    if news_cache is None:
        news_cache = {}
    slug = m["league_slug"]
    st_dict = standings_map.get(slug, {})
    h_st_raw = _lookup_standing(st_dict, m.get("home_id"), m["home_name"])
    a_st_raw = _lookup_standing(st_dict, m.get("away_id"), m["away_name"])
    # Strict Zero Look-Ahead: rewind standings & form if match is already finished (FT)
    h_st, a_st, h_form_pre, a_form_pre, is_scrubbed = strip_postmatch_leakage(m, h_st_raw, a_st_raw)

    avg_h, avg_a = 1.48, 1.18
    if h_st and a_st:
        k = 3.0
        h_gf = (h_st["gf_pg"] * h_st["gp"] + k * avg_h) / (h_st["gp"] + k)
        h_ga = (h_st["ga_pg"] * h_st["gp"] + k * avg_a) / (h_st["gp"] + k)
        a_gf = (a_st["gf_pg"] * a_st["gp"] + k * avg_a) / (a_st["gp"] + k)
        a_ga = (a_st["ga_pg"] * a_st["gp"] + k * avg_h) / (a_st["gp"] + k)
        lam_h = ((h_gf / avg_h) * (a_ga / avg_h) * avg_h) * 1.08
        lam_a = ((a_gf / avg_a) * (h_ga / avg_a) * avg_a) * 0.94
    else:
        lam_h, lam_a = avg_h, avg_a

    h_form_val = form_score(h_form_pre)
    a_form_val = form_score(a_form_pre)
    lam_h *= 1.0 + (h_form_val - 0.5) * 0.24 - (a_form_val - 0.5) * 0.10
    lam_a *= 1.0 + (a_form_val - 0.5) * 0.24 - (h_form_val - 0.5) * 0.10

    if h_rest <= 3:
        lam_h *= 0.93
    elif h_rest >= 6:
        lam_h *= 1.03
    if a_rest <= 3:
        lam_a *= 0.92
    elif a_rest >= 6:
        lam_a *= 1.03

    if weather_info and (weather_info.get("weather_code", 0) >= 51 or weather_info.get("wind", 0) >= 28):
        lam_h *= 0.92
        lam_a *= 0.92

    empty_news = {"neg_count": 0, "pos_count": 0, "neg_flags": [], "pos_flags": [], "headline": "", "net_impact": 0.0}
    # Never inject live post-match Google News into already-finished matches (zero look-ahead!)
    if is_scrubbed:
        h_news = empty_news
        a_news = empty_news
    else:
        h_news = news_cache.get(m["home_name"], empty_news)
        a_news = news_cache.get(m["away_name"], empty_news)
    lam_h *= (1.0 + h_news["net_impact"] - (a_news["net_impact"] * 0.4))
    lam_a *= (1.0 + a_news["net_impact"] - (h_news["net_impact"] * 0.4))

    ht_score_val = None
    if m.get("state") in ("in", "post") and m.get("event_id"):
        try:
            sm_obj = cached_match_summary(m.get("league_slug", ""), m.get("event_id"))
            ht_score_val = extract_ht_score_from_summary(sm_obj, m)
        except Exception:
            ht_score_val = None
    base_lam_h = round(((h_st["gf_pg"] + a_st["ga_pg"]) / 2.0) if (h_st and a_st) else 1.42, 2)
    base_lam_a = round(((a_st["gf_pg"] + h_st["ga_pg"]) / 2.0) if (h_st and a_st) else 1.15, 2)
    base_probs = simulate_match_monte_carlo(base_lam_h, base_lam_a, n_sims=2000, seed=11)
    probs = simulate_match_monte_carlo(lam_h, lam_a, n_sims=4000, seed=42)
    espn_ml = m.get("espn_ml", {})

    all_codes = [
        "H", "D", "A", "1X", "X2", "12",
        "O15", "O25", "U25", "O35", "U35",
        "BTTS", "NG", "1_O15", "2_O15", "BTTS_O25",
        "HT_1", "HT_X", "HT_2",
        "HTFT_11", "HTFT_X1", "HTFT_XX", "HTFT_X2", "HTFT_22",
    ]

    market_rows = []
    for code in all_codes:
        true_p = probs.get(code, 0.0)
        if true_p <= 0.025 or true_p >= 0.97:
            continue
        fair_odd = round(1.0 / true_p, 2)
        if code in espn_ml and espn_ml[code]:
            mkt_odd = float(espn_ml[code])
            odds_type = "Live Odd"
        else:
            base_p = max(0.03, min(0.93, base_probs.get(code, true_p)))
            vig = 0.945 if code in ("H", "D", "A", "O25", "U25") else 0.910
            mkt_odd = round(max(1.12, (1.0 / base_p) * vig), 2)
            odds_type = "Est. Odd"

        stoiximan_odd = round(max(1.10, (1.0 / max(0.03, min(0.93, base_probs.get(code, true_p)))) * 0.925), 2)
        edge_pct = ((true_p * mkt_odd) - 1.0) * 100.0
        news_bonus = 0.0
        if code in ("H", "1X", "HT_1", "HTFT_11") and (a_news["neg_count"] > 0 or h_news["pos_count"] > 0):
            news_bonus += 8.0
        elif code in ("A", "X2", "HT_2", "HTFT_22") and (h_news["neg_count"] > 0 or a_news["pos_count"] > 0):
            news_bonus += 8.0
        elif code in ("O25", "O35", "BTTS", "BTTS_O25") and (lam_h + lam_a >= 2.85):
            news_bonus += 6.0
        elif code in ("U25", "U35", "HTFT_XX") and (lam_h + lam_a <= 2.15):
            news_bonus += 6.0

        conf_score = float(np.clip(
            (true_p * 62.0) + (max(edge_pct, -5.0) * 2.2) + news_bonus + (6.0 if (h_st and a_st) else 0.0),
            20.0, 96.0,
        ))

        reason = _build_reason_clean(
            m, code, mkt_odd, fair_odd, true_p, edge_pct,
            lam_h, lam_a, h_st, a_st, h_news, a_news, odds_type,
            h_rest=h_rest, a_rest=a_rest, weather_info=weather_info,
            base_lam_h=base_lam_h, base_lam_a=base_lam_a
        )

        market_rows.append(
            {
                "event_id": m["event_id"],
                "league": m["league_label"],
                "kickoff": m["detail"],
                "state": m["state"],
                "clock": m.get("clock", ""),
                "match": f"{m['home_name']} vs {m['away_name']}",
                "home_name": m["home_name"],
                "away_name": m["away_name"],
                "pick_code": code,
                "pick_label": PICK_LABELS_GR.get(code, code),
                "odd": round(mkt_odd, 2),
                "stoiximan_odd": stoiximan_odd,
                "odds_type": odds_type,
                "fair_odd": fair_odd,
                "prob_pct": round(true_p * 100.0, 1),
                "edge_pct": round(edge_pct, 1),
                "conf_score": round(conf_score, 1),
                "ht_score": ht_score_val,
                "final_score": f"{m.get('home_score', '0')}-{m.get('away_score', '0')}" if m.get("state") in ("in", "post") else f"PRE ({m.get('detail', '')})",
                "pre_xg": f"{base_lam_h:.2f}-{base_lam_a:.2f}",
                "xg_pair": f"{probs['lam_h']:.2f}-{probs['lam_a']:.2f}",
                "exp_goals": probs["exp_total_goals"],
                "likely_score": probs["likely_score"],
                "news_flags": h_news["neg_count"] + a_news["neg_count"],
                "reason": reason,
            }
        )

    ref_name = "Δεν έχει ανακοινωθεί επίσημα"
    if m.get("event_id"):
        try:
            sm_ref = cached_match_summary(m.get("league_slug", ""), m.get("event_id"))
            ref_name = extract_referee_from_summary(sm_ref)
        except Exception:
            ref_name = "Δεν έχει ανακοινωθεί επίσημα"

    v_lat, v_lon, _ = resolve_coords(m.get("venue") or m.get("league_slug", ""))
    a_lat, a_lon, _ = resolve_coords(m.get("away_name") or m.get("league_slug", ""))
    travel_km = round(haversine_km(a_lat, a_lon, v_lat, v_lon), 0)

    h_midweek = h_rest <= 4
    a_midweek = a_rest <= 4
    h_last_perf = f"Φόρμα [{m.get('home_form') or '-'}], ρεκόρ {m.get('home_record') or '-'}"
    a_last_perf = f"Φόρμα [{m.get('away_form') or '-'}], ρεκόρ {m.get('away_record') or '-'}"

    best_pick = max(market_rows, key=lambda x: x["conf_score"] + max(x["edge_pct"], 0) * 1.3) if market_rows else None
    inspector = inspector_ai_verdict(
        m, h_st, a_st, h_news, a_news, probs, best_pick,
        h_rest=h_rest, a_rest=a_rest, weather_info=weather_info,
        h_midweek=h_midweek, a_midweek=a_midweek,
        h_last_perf=h_last_perf, a_last_perf=a_last_perf,
        travel_km=travel_km, referee_name=ref_name
    ) if best_pick else {}

    return {
        "match": m,
        "h_st": h_st,
        "a_st": a_st,
        "h_news": h_news,
        "a_news": a_news,
        "h_rest": h_rest,
        "a_rest": a_rest,
        "weather": weather_info,
        "probs": probs,
        "markets": market_rows,
        "best_pick": best_pick,
        "inspector": inspector,
    }


def analyze_daily_slate(matches, standings_map, scan_news=True, max_news_matches=14):
    pre_matches = [m for m in matches if m["state"] == "pre"]
    active_matches = pre_matches if pre_matches else [m for m in matches if m["state"] in ("pre", "in")]
    if not active_matches:
        active_matches = matches[:20]

    news_cache = {}
    if scan_news and active_matches:
        target_matches = [m for m in active_matches if m.get("state") != "post"][:max_news_matches]
        teams_to_scan = []
        for m in target_matches:
            teams_to_scan.append((m["home_name"], m["league_slug"]))
            teams_to_scan.append((m["away_name"], m["league_slug"]))
        unique_teams = list(dict.fromkeys(teams_to_scan))
        with ThreadPoolExecutor(max_workers=10) as ex:
            futs = {ex.submit(quick_team_news_signal, t_name, slug): t_name for (t_name, slug) in unique_teams}
            for f, t_name in futs.items():
                try:
                    news_cache[t_name] = f.result()
                except Exception:
                    news_cache[t_name] = {"neg_count": 0, "pos_count": 0, "neg_flags": [], "pos_flags": [], "headline": "", "net_impact": 0.0}

    analyzed_picks = []
    match_reports = []
    for m in active_matches:
        w_info = fetch_venue_weather(m.get("venue", ""), m.get("league_slug", ""))
        rep = analyze_single_match_deep(m, standings_map, news_cache=news_cache, weather_info=w_info)
        match_reports.append(rep)
        # Keep realistic playable probabilities (12% - 88%) so high-probability 70%+ legs
        # come cleanly from the match model pool
        for mk in rep["markets"]:
            if 0.12 <= (mk["prob_pct"] / 100.0) <= 0.88:
                analyzed_picks.append(mk)

    return analyzed_picks, match_reports


def _pick_unique_matches(candidates, n, min_odd=1.20, max_odd=12.0, allowed_codes=None, sort_key="conf_score", used_ids=None):
    used = set(used_ids) if used_ids else set()
    filtered = [
        c for c in candidates
        if min_odd <= c["odd"] <= max_odd
        and (allowed_codes is None or c["pick_code"] in allowed_codes)
        and c["event_id"] not in used
    ]
    filtered.sort(key=lambda x: (x[sort_key], x["edge_pct"]), reverse=True)
    selected, seen = [], set(used)
    for c in filtered:
        if c["event_id"] not in seen:
            selected.append(c)
            seen.add(c["event_id"])
        if len(selected) == n:
            break
    return selected


def build_daily_tickets(analyzed_picks):
    if not analyzed_picks:
        return {}

    # Best pick per unique match (core playable markets with >= 42% probability; longshot HT/FT go to Joker/Surprises)
    core_codes = {"H", "D", "A", "1X", "X2", "12", "O15", "O25", "U25", "O35", "U35", "BTTS", "NG", "1_O15", "2_O15", "BTTS_O25"}
    by_match = {}
    for p in analyzed_picks:
        if p["pick_code"] not in core_codes or p["prob_pct"] < 42.0:
            continue
        eid = p["event_id"]
        rank_val = p["conf_score"] + max(p["edge_pct"], 0) * 1.4 + min(p["odd"], 3.0) * 2.0
        if eid not in by_match or rank_val > by_match[eid][0]:
            by_match[eid] = (rank_val, p)
    # Fallback if a match had no core pick >= 42%
    for p in analyzed_picks:
        eid = p["event_id"]
        if eid not in by_match and p["pick_code"] in core_codes:
            by_match[eid] = (p["conf_score"], p)
    singles = [v[1] for v in sorted(by_match.values(), key=lambda x: x[0], reverse=True)]

    # Δυάδα Ασφαλείας (1.40 - 2.15)
    safe_double = _pick_unique_matches(analyzed_picks, n=2, min_odd=1.40, max_odd=2.15, sort_key="conf_score")
    safe_ids = {x["event_id"] for x in safe_double}

    # Δυάδα Αξίας (1.85 - 3.40, high edge)
    value_double = _pick_unique_matches(analyzed_picks, n=2, min_odd=1.85, max_odd=3.40, sort_key="edge_pct", used_ids=safe_ids)
    if len(value_double) < 2:
        value_double = _pick_unique_matches(analyzed_picks, n=2, min_odd=1.75, max_odd=3.60, sort_key="edge_pct")

    # Τριάδα Ημέρας (1.55 - 2.65)
    balanced_treble = _pick_unique_matches(analyzed_picks, n=3, min_odd=1.55, max_odd=2.65, sort_key="conf_score")

    # Τριάδα Γκολ & Combo (Over/Under/BTTS/Combos)
    goals_treble = _pick_unique_matches(
        analyzed_picks, n=3, min_odd=1.55, max_odd=2.90,
        allowed_codes={"O25", "U25", "BTTS", "1_O15", "2_O15", "BTTS_O25"},
        sort_key="edge_pct"
    )

    # 🔥 ΔΕΛΤΙΟ ΦΩΤΙΑ (3-4 strong picks with odds 1.80 - 3.60 & positive/strong edge)
    fire_scored = []
    for p in analyzed_picks:
        if 1.80 <= p["odd"] <= 3.60 and p["prob_pct"] >= 34.0 and p["edge_pct"] >= 3.0:
            cp = dict(p)
            cp["fire_score"] = p["conf_score"] + (p["edge_pct"] * 2.4) + (p.get("news_flags", 0) * 4.5) + ((p["odd"] - 1.80) * 7.0)
            fire_scored.append(cp)
    fire_ticket = _pick_unique_matches(fire_scored, n=4, min_odd=1.80, max_odd=3.60, sort_key="fire_score")
    if len(fire_ticket) < 3:
        fire_ticket = _pick_unique_matches(analyzed_picks, n=3, min_odd=1.70, max_odd=3.80, sort_key="edge_pct")

    # 🃏 ΔΕΛΤΙΟ ΤΖΟΚΕΡ (Odds 2.60 - 7.50, high upside / HT-FT / combo / value)
    joker_scored = []
    for p in analyzed_picks:
        if 2.60 <= p["odd"] <= 7.50:
            cp = dict(p)
            cp["joker_score"] = (p["edge_pct"] * 3.0) + (p["odd"] * 4.0) + (p["prob_pct"] * 0.55) + (p.get("news_flags", 0) * 5.0)
            joker_scored.append(cp)
    joker_ticket = _pick_unique_matches(joker_scored, n=3, min_odd=2.60, max_odd=7.50, sort_key="joker_score")
    if len(joker_ticket) < 2:
        joker_ticket = _pick_unique_matches(analyzed_picks, n=3, min_odd=2.20, max_odd=8.00, sort_key="edge_pct")

    # 💥 ΕΚΠΛΗΞΕΙΣ ΜΕΓΑΛΩΝ ΑΠΟΔΟΣΕΩΝ (2.80 - 11.00)
    surprise_scored = []
    for p in analyzed_picks:
        if 2.80 <= p["odd"] <= 11.00:
            cp = dict(p)
            cp["surprise_score"] = (p["odd"] * 5.0) + (p["edge_pct"] * 2.5) + (p["prob_pct"] * 0.5)
            surprise_scored.append(cp)
    surprise_picks = _pick_unique_matches(surprise_scored, n=5, min_odd=2.80, max_odd=11.00, sort_key="surprise_score")
    if len(surprise_picks) < 3:
        surprise_picks = _pick_unique_matches(analyzed_picks, n=4, min_odd=2.30, max_odd=11.00, sort_key="odd")

    # 70%+ High-Probability Parlay (strictly >= 70.0% match probability)
    high_prob_pool = [p for p in analyzed_picks if p["prob_pct"] >= 70.0]
    parlay_70plus = _pick_unique_matches(
        high_prob_pool, n=3, min_odd=1.15, max_odd=2.50, sort_key="prob_pct"
    )
    if len(parlay_70plus) < 2:
        parlay_70plus = _pick_unique_matches(
            high_prob_pool, n=3, min_odd=1.10, max_odd=4.00, sort_key="prob_pct"
        )

    def calc_total_odd(legs):
        if not legs:
            return 0.0
        prod = 1.0
        for l in legs:
            prod *= l["odd"]
        return round(prod, 2)

    return {
        "singles": singles,
        "parlay_70plus": {"legs": parlay_70plus, "total_odd": calc_total_odd(parlay_70plus)},
        "safe_double": {"legs": safe_double, "total_odd": calc_total_odd(safe_double)},
        "value_double": {"legs": value_double, "total_odd": calc_total_odd(value_double)},
        "balanced_treble": {"legs": balanced_treble, "total_odd": calc_total_odd(balanced_treble)},
        "goals_treble": {"legs": goals_treble, "total_odd": calc_total_odd(goals_treble)},
        "fire_ticket": {"legs": fire_ticket, "total_odd": calc_total_odd(fire_ticket)},
        "joker_ticket": {"legs": joker_ticket, "total_odd": calc_total_odd(joker_ticket)},
        "surprise_picks": {"legs": surprise_picks, "total_odd": calc_total_odd(surprise_picks[:3])},
    }


# ==============================================================================
# POINT-IN-TIME BACKTESTER, SUSPICIOUS/RIGGED RADAR & ODDS SCANNER
# ==============================================================================
def run_point_in_time_backtest(
    df, strategy_mode="Quant Value (Poisson+DC)", market="1X2",
    min_edge=0.05, min_steam_drop=0.06, min_games=5,
    initial_bankroll=1000.0, sizing_mode="Quarter Kelly",
    flat_stake_pct=0.02, max_odd=5.5, odds_source="Market Max",
):
    team_stats = {}
    league_hg_hist, league_ag_hist = [], []
    bankroll, peak, max_dd = initial_bankroll, initial_bankroll, 0.0
    trades = []
    equity_curve = [{"Date": df["DateParsed"].iloc[0], "Bankroll": bankroll}]

    def get_hist(team):
        if team not in team_stats:
            team_stats[team] = {"h_gf": [], "h_ga": [], "a_gf": [], "a_ga": [], "h_sot": [], "a_sot": [], "games": 0}
        return team_stats[team]

    for _, row in df.iterrows():
        ht, at = row["HomeTeam"], row["AwayTeam"]
        h_rec, a_rec = get_hist(ht), get_hist(at)

        if h_rec["games"] >= min_games and a_rec["games"] >= min_games and len(league_hg_hist) >= 20:
            avg_hg = float(np.mean(league_hg_hist[-120:]))
            avg_ag = float(np.mean(league_ag_hist[-120:]))

            def smooth_mean(arr, prior, k=3.0):
                recent = arr[-8:]
                return (sum(recent) + k * prior) / (len(recent) + k)

            h_att = smooth_mean(h_rec["h_gf"], avg_hg) / max(avg_hg, 0.5)
            h_def = smooth_mean(h_rec["h_ga"], avg_ag) / max(avg_ag, 0.5)
            a_att = smooth_mean(a_rec["a_gf"], avg_ag) / max(avg_ag, 0.5)
            a_def = smooth_mean(a_rec["a_ga"], avg_hg) / max(avg_hg, 0.5)

            if len(h_rec["h_sot"]) >= 3 and len(a_rec["a_sot"]) >= 3:
                h_xg_proxy = float(np.mean(h_rec["h_sot"][-6:])) * 0.32
                a_xg_proxy = float(np.mean(a_rec["a_sot"][-6:])) * 0.30
                lam_h = 0.70 * (h_att * a_def * avg_hg) + 0.30 * h_xg_proxy
                lam_a = 0.70 * (a_att * h_def * avg_ag) + 0.30 * a_xg_proxy
            else:
                lam_h = h_att * a_def * avg_hg
                lam_a = a_att * h_def * avg_ag

            probs = simulate_match_monte_carlo(lam_h, lam_a, n_sims=1500, seed=42)
            candidates = []

            if market == "1X2":
                col_map = {
                    "Market Max": ("MaxH", "MaxD", "MaxA"),
                    "Bet365": ("B365H", "B365D", "B365A"),
                    "Pinnacle Opening": ("PSH", "PSD", "PSA"),
                }[odds_source]
                open_cols = ("PSH", "PSD", "PSA")
                close_cols = ("PSCH", "PSCD", "PSCA")
                for idx, (side, res_code) in enumerate([("H", "H"), ("D", "D"), ("A", "A")]):
                    c_odd = col_map[idx]
                    if c_odd not in df.columns or pd.isna(row.get(c_odd)):
                        continue
                    odd = float(row[c_odd])
                    if odd <= 1.05 or odd > max_odd:
                        continue
                    fair_p = probs[side]
                    edge = (fair_p * odd) - 1.0
                    steam_drop = 0.0
                    if open_cols[idx] in df.columns and close_cols[idx] in df.columns:
                        o_val, cl_val = row.get(open_cols[idx]), row.get(close_cols[idx])
                        if pd.notna(o_val) and pd.notna(cl_val) and float(o_val) > 1.0:
                            steam_drop = (float(o_val) - float(cl_val)) / float(o_val)
                    won = (row["FTR"] == res_code)
                    candidates.append((side, odd, fair_p, edge, steam_drop, won))
            else:
                col_map = {
                    "Market Max": ("Max>2.5", "Max<2.5"),
                    "Bet365": ("B365>2.5", "B365<2.5"),
                    "Pinnacle Opening": ("P>2.5", "P<2.5"),
                }[odds_source]
                open_cols = ("P>2.5", "P<2.5")
                close_cols = ("PC>2.5", "PC<2.5")
                total_goals = int(row["FTHG"]) + int(row["FTAG"])
                for idx, (side, is_over) in enumerate([("O25", True), ("U25", False)]):
                    c_odd = col_map[idx]
                    if c_odd not in df.columns or pd.isna(row.get(c_odd)):
                        continue
                    odd = float(row[c_odd])
                    if odd <= 1.05 or odd > max_odd:
                        continue
                    fair_p = probs[side]
                    edge = (fair_p * odd) - 1.0
                    steam_drop = 0.0
                    if open_cols[idx] in df.columns and close_cols[idx] in df.columns:
                        o_val, cl_val = row.get(open_cols[idx]), row.get(close_cols[idx])
                        if pd.notna(o_val) and pd.notna(cl_val) and float(o_val) > 1.0:
                            steam_drop = (float(o_val) - float(cl_val)) / float(o_val)
                    won = (total_goals > 2) if is_over else (total_goals <= 2)
                    candidates.append((side, odd, fair_p, edge, steam_drop, won))

            qualified = []
            for cand in candidates:
                side, odd, fair_p, edge, steam_drop, won = cand
                if strategy_mode == "Quant Value (Poisson+DC)" and edge >= min_edge:
                    qualified.append(cand)
                elif strategy_mode == "Smart Money Steam (Dropping Odds)" and steam_drop >= min_steam_drop:
                    qualified.append(cand)
                elif strategy_mode == "Hybrid: Quant + Smart Money" and edge >= (min_edge * 0.5) and steam_drop >= min_steam_drop:
                    qualified.append(cand)

            if qualified and bankroll > 5:
                qualified.sort(key=lambda x: x[3] + x[4], reverse=True)
                side, odd, fair_p, edge, steam_drop, won = qualified[0]
                if sizing_mode == "Quarter Kelly":
                    eff_p = max(fair_p, (1.0 / odd) + 0.02) if strategy_mode == "Smart Money Steam (Dropping Odds)" else fair_p
                    kelly_f = max(0.0, ((eff_p * odd) - 1.0) / (odd - 1.0))
                    stake = max(bankroll * min(0.05, kelly_f * 0.25), bankroll * 0.005)
                else:
                    stake = bankroll * flat_stake_pct

                pnl = stake * (odd - 1.0) if won else -stake
                bankroll += pnl
                peak = max(peak, bankroll)
                max_dd = max(max_dd, (peak - bankroll) / peak if peak > 0 else 0.0)

                trades.append(
                    {
                        "Date": row["DateParsed"].strftime("%Y-%m-%d"),
                        "Match": f"{ht} vs {at}",
                        "Score": f"{int(row['FTHG'])}-{int(row['FTAG'])}",
                        "Pick": side,
                        "Odd": round(odd, 2),
                        "Fair Odd": round(1.0 / max(fair_p, 0.01), 2),
                        "Edge %": round(edge * 100, 1),
                        "Steam Drop %": round(steam_drop * 100, 1),
                        "Stake €": round(stake, 2),
                        "Result": "✅ WIN" if won else "❌ LOSS",
                        "PnL €": round(pnl, 2),
                        "Bankroll €": round(bankroll, 2),
                    }
                )
                equity_curve.append({"Date": row["DateParsed"], "Bankroll": round(bankroll, 2)})

        hg, ag = float(row["FTHG"]), float(row["FTAG"])
        h_rec["h_gf"].append(hg); h_rec["h_ga"].append(ag); h_rec["games"] += 1
        a_rec["a_gf"].append(ag); a_rec["a_ga"].append(hg); a_rec["games"] += 1
        if "HST" in df.columns and pd.notna(row.get("HST")):
            h_rec["h_sot"].append(float(row["HST"]))
        if "AST" in df.columns and pd.notna(row.get("AST")):
            a_rec["a_sot"].append(float(row["AST"]))
        league_hg_hist.append(hg); league_ag_hist.append(ag)

    return pd.DataFrame(trades), pd.DataFrame(equity_curve), max_dd


def backtest_suspicious_anomalies(df, min_steam_pct=8.0, min_odd_upset=3.2):
    rows = []
    if not all(c in df.columns for c in ["PSH", "PSD", "PSA", "PSCH", "PSCD", "PSCA", "FTR"]):
        return pd.DataFrame(), 0.0

    bankroll = 1000.0
    for _, r in df.iterrows():
        for side, o_col, c_col, res_code in [
            ("1 (Home)", "PSH", "PSCH", "H"),
            ("X (Draw)", "PSD", "PSCD", "D"),
            ("2 (Away)", "PSA", "PSCA", "A"),
        ]:
            o_val, cl_val = r.get(o_col), r.get(c_col)
            if pd.isna(o_val) or pd.isna(cl_val) or float(o_val) <= 1.05:
                continue
            o_f, cl_f = float(o_val), float(cl_val)
            drop_pct = ((o_f - cl_f) / o_f) * 100.0
            if drop_pct >= min_steam_pct or (cl_f >= min_odd_upset and drop_pct >= 5.0):
                won = (r["FTR"] == res_code)
                stake = 20.0
                pnl = stake * (cl_f - 1.0) if won else -stake
                bankroll += pnl
                rows.append({
                    "Date": r["DateParsed"].strftime("%Y-%m-%d"),
                    "Match": f"{r['HomeTeam']} vs {r['AwayTeam']}",
                    "Score": f"{int(r['FTHG'])}-{int(r['FTAG'])}",
                    "Anomaly Side": side,
                    "Open Odd": round(o_f, 2),
                    "Close Odd": round(cl_f, 2),
                    "Steam Drop %": round(drop_pct, 1),
                    "Result": "✅ HIT" if won else "❌ MISS",
                    "PnL (€20 flat)": round(pnl, 2),
                })

    out_df = pd.DataFrame(rows)
    roi = ((bankroll - 1000.0) / (len(out_df) * 20.0) * 100.0) if len(out_df) > 0 else 0.0
    return out_df, round(roi, 2)


def scan_historical_surebets(df):
    arbs = []
    if all(c in df.columns for c in ["MaxH", "MaxD", "MaxA"]):
        for _, r in df.iterrows():
            oh, od, oa = r["MaxH"], r["MaxD"], r["MaxA"]
            if pd.notna(oh) and pd.notna(od) and pd.notna(oa) and min(oh, od, oa) > 1.0:
                inv_sum = (1.0 / oh) + (1.0 / od) + (1.0 / oa)
                if inv_sum < 1.0:
                    arbs.append({
                        "Date": r["DateParsed"].strftime("%Y-%m-%d"),
                        "Match": f"{r['HomeTeam']} vs {r['AwayTeam']}",
                        "Market": "1X2",
                        "Max Odds": f"{oh:.2f} / {od:.2f} / {oa:.2f}",
                        "Margin %": round(inv_sum * 100, 2),
                        "Guaranteed Profit %": round(((1.0 / inv_sum) - 1.0) * 100.0, 2),
                    })
    if all(c in df.columns for c in ["Max>2.5", "Max<2.5"]):
        for _, r in df.iterrows():
            oo, ou = r["Max>2.5"], r["Max<2.5"]
            if pd.notna(oo) and pd.notna(ou) and min(oo, ou) > 1.0:
                inv_sum = (1.0 / oo) + (1.0 / ou)
                if inv_sum < 1.0:
                    arbs.append({
                        "Date": r["DateParsed"].strftime("%Y-%m-%d"),
                        "Match": f"{r['HomeTeam']} vs {r['AwayTeam']}",
                        "Market": "Over/Under 2.5",
                        "Max Odds": f"O:{oo:.2f} / U:{ou:.2f}",
                        "Margin %": round(inv_sum * 100, 2),
                        "Guaranteed Profit %": round(((1.0 / inv_sum) - 1.0) * 100.0, 2),
                    })
    return pd.DataFrame(arbs)


def analyze_odds_events(events, stake_total=100.0):
    if "odds_snapshots" not in st.session_state:
        st.session_state["odds_snapshots"] = {}
    surebets, ev_spots, steam_alerts, suspicious_radar = [], [], [], []

    for ev in events:
        ev_id = ev.get("id")
        match_title = f"{ev.get('home_team')} vs {ev.get('away_team')}"
        commence = ev.get("commence_time", "")[:16].replace("T", " ")
        bookmakers = ev.get("bookmakers", [])
        if not bookmakers:
            continue

        for mkt_key in ["h2h", "totals"]:
            outcome_books, pinnacle_prices = {}, {}
            for bm in bookmakers:
                bm_key = bm.get("key", "")
                bm_title = bm.get("title", bm_key)
                mkt = next((m for m in bm.get("markets", []) if m.get("key") == mkt_key), None)
                if not mkt:
                    continue
                for oc in mkt.get("outcomes", []):
                    name = oc.get("name", "")
                    point = oc.get("point", None)
                    label = f"{name} ({point})" if point is not None else name
                    price = float(oc.get("price", 0.0))
                    if price <= 1.01:
                        continue
                    outcome_books.setdefault(label, []).append((bm_title, price))
                    if bm_key == "pinnacle":
                        pinnacle_prices[label] = price

            groups_to_check = []
            if mkt_key == "h2h" and len(outcome_books) in (2, 3):
                groups_to_check.append(("1X2", outcome_books))
            elif mkt_key == "totals":
                by_point = {}
                for lbl, lst in outcome_books.items():
                    if "(" in lbl and ")" in lbl:
                        pt = lbl.split("(")[1].split(")")[0]
                        by_point.setdefault(pt, {})[lbl] = lst
                for pt, sub in by_point.items():
                    if len(sub) == 2:
                        groups_to_check.append((f"Totals {pt}", sub))

            for grp_name, sub_dict in groups_to_check:
                best = {lbl: max(lst, key=lambda x: x[1]) for lbl, lst in sub_dict.items()}
                inv_sum = sum(1.0 / v[1] for v in best.values())
                if inv_sum < 1.0:
                    profit_pct = ((1.0 / inv_sum) - 1.0) * 100.0
                    guaranteed_eur = stake_total * ((1.0 / inv_sum) - 1.0)
                    legs = [
                        f"{lbl}: <b>{pr:.2f}</b> ({bm_name}) → Βάλε <b>€{(stake_total / pr) / inv_sum:.2f}</b>"
                        for lbl, (bm_name, pr) in best.items()
                    ]
                    surebets.append({
                        "Match": match_title, "Kickoff (UTC)": commence, "Market": grp_name,
                        "Profit %": round(profit_pct, 2), "Guaranteed €": round(guaranteed_eur, 2),
                        "Execution Plan": " | ".join(legs),
                    })

            if len(pinnacle_prices) >= 2:
                pin_groups = [pinnacle_prices] if mkt_key == "h2h" else []
                if mkt_key != "h2h":
                    pt_map = {}
                    for lbl, pr in pinnacle_prices.items():
                        if "(" in lbl:
                            pt = lbl.split("(")[1].split(")")[0]
                            pt_map.setdefault(pt, {})[lbl] = pr
                    pin_groups = [sub for sub in pt_map.values() if len(sub) == 2]

                for pg in pin_groups:
                    overround = sum(1.0 / p for p in pg.values())
                    for lbl, pin_odd in pg.items():
                        true_prob = (1.0 / pin_odd) / overround
                        fair_odd = 1.0 / true_prob
                        for bm_title, soft_odd in outcome_books.get(lbl, []):
                            if "pinnacle" in bm_title.lower():
                                continue
                            ev_pct = ((true_prob * soft_odd) - 1.0) * 100.0
                            if ev_pct >= 2.0:
                                ev_spots.append({
                                    "Match": match_title, "Kickoff (UTC)": commence, "Market": mkt_key.upper(),
                                    "Selection": lbl, "Soft Book": bm_title, "Soft Odd": round(soft_odd, 2),
                                    "Pinnacle Odd": round(pin_odd, 2), "Fair Odd": round(fair_odd, 2),
                                    "+EV %": round(ev_pct, 2),
                                })

            for lbl, lst in outcome_books.items():
                prices_only = [x[1] for x in lst]
                avg_odd = float(np.mean(prices_only))
                spread_pct = ((max(prices_only) - min(prices_only)) / max(max(prices_only), 1.01)) * 100.0
                if spread_pct >= 12.0:
                    suspicious_radar.append({
                        "Match": match_title,
                        "Market": mkt_key.upper(),
                        "Selection": lbl,
                        "Min Odd": round(min(prices_only), 2),
                        "Max Odd": round(max(prices_only), 2),
                        "Book Spread %": round(spread_pct, 1),
                        "Flag": "🚨 Μεγάλη απόκλιση αποδόσεων μεταξύ books",
                    })

                snap_key = f"{ev_id}|{mkt_key}|{lbl}"
                if snap_key not in st.session_state["odds_snapshots"]:
                    st.session_state["odds_snapshots"][snap_key] = {"first_odd": avg_odd, "first_time": datetime.now().strftime("%H:%M:%S")}
                else:
                    first_odd = st.session_state["odds_snapshots"][snap_key]["first_odd"]
                    drop_pct = ((first_odd - avg_odd) / first_odd) * 100.0
                    if abs(drop_pct) >= 3.0:
                        steam_alerts.append({
                            "Match": match_title, "Market": mkt_key.upper(), "Selection": lbl,
                            "First Seen": round(first_odd, 2), "Current Avg": round(avg_odd, 2),
                            "Drop %": round(drop_pct, 2),
                            "Signal": "🔥 SHARP STEAM (DROP)" if drop_pct > 0 else "❄️ DRIFTING UP",
                        })

    return (
        pd.DataFrame(surebets).sort_values("Profit %", ascending=False) if surebets else pd.DataFrame(),
        pd.DataFrame(ev_spots).sort_values("+EV %", ascending=False) if ev_spots else pd.DataFrame(),
        pd.DataFrame(steam_alerts).sort_values("Drop %", ascending=False) if steam_alerts else pd.DataFrame(),
        pd.DataFrame(suspicious_radar).sort_values("Book Spread %", ascending=False) if suspicious_radar else pd.DataFrame(),
    )



def extract_ht_score_from_summary(summary_json, match_obj):
    """Extract Half-Time score (e.g. '1 - 0') from ESPN summary/header/linescores if available."""
    if not summary_json or not isinstance(summary_json, dict):
        return None
    header = summary_json.get("header", {})
    comps = header.get("competitions", [])
    if comps:
        competitors = comps[0].get("competitors", [])
        h_lines, a_lines = [], []
        for c in competitors:
            ha = c.get("homeAway", "")
            lscores = c.get("linescores", [])
            if lscores:
                first_val = str(lscores[0].get("displayValue", "")).strip()
                if first_val.isdigit():
                    if ha == "home":
                        h_lines.append(int(first_val))
                    elif ha == "away":
                        a_lines.append(int(first_val))
        if h_lines and a_lines:
            return f"{h_lines[0]} - {a_lines[0]}"

    for ev in summary_json.get("keyEvents", []):
        txt = str(ev.get("text", "") + " " + ev.get("shortText", "")).lower()
        if "half" in txt or "ημίχρονο" in txt:
            m_sc = re.search(r"\b(\d+)\s*[-–]\s*(\d+)\b", txt)
            if m_sc:
                return f"{m_sc.group(1)} - {m_sc.group(2)}"
    return None

# ==============================================================================
# CACHED WRAPPERS & UI RENDERERS
# ==============================================================================
@st.cache_data(ttl=45, show_spinner=False)
def cached_espn_matches(selected_labels_tuple, date_str):
    return fetch_all_espn_matches(list(selected_labels_tuple), date_str=date_str)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_standings(slugs_tuple):
    return fetch_multiple_standings(list(slugs_tuple))


@st.cache_data(ttl=30, show_spinner=False)
def cached_match_summary(league_slug, event_id):
    return fetch_espn_match_summary(league_slug, event_id)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_fd_csv(season_code, league_code):
    return load_fd_csv(season_code, league_code)


@st.cache_data(ttl=300, show_spinner=False)
def cached_google_news(query, lang):
    return fetch_google_news(query, lang=lang)


@st.cache_data(ttl=900, show_spinner=False)
def cached_team_schedule_ctx(team_id, league_slug, limit=6):
    return fetch_espn_team_schedule_context(team_id, league_slug, limit=limit)


@st.cache_data(ttl=900, show_spinner=False)
def cached_team_recent_results(team_id, league_slug, limit=6):
    res, rest_d, _, _ = fetch_espn_team_schedule_context(team_id, league_slug, limit=limit)
    return res, rest_d


@st.cache_data(ttl=900, show_spinner=False)
def cached_venue_weather(venue_name, league_slug):
    return fetch_venue_weather(venue_name, league_slug)




def smart_round_stake(raw_amount):
    """
    Round stake to clean, natural human betting amounts (no bot-like 21.23€!).
    """
    val = float(raw_amount)
    if val <= 1.0:
        return 1.0
    if val < 20.0:
        return float(max(1, round(val)))
    if val < 100.0:
        return float(max(5, round(val / 5.0) * 5))
    if val < 500.0:
        return float(max(10, round(val / 10.0) * 10))
    return float(max(25, round(val / 25.0) * 25))


def build_compounding_plan(current_bankroll, matches_per_day=20, daily_risk_pct=10.0):
    n_m = max(1, int(matches_per_day))
    risk_frac = max(0.02, min(0.30, float(daily_risk_pct) / 100.0))
    daily_budget = current_bankroll * risk_frac
    stake_per_match = smart_round_stake(daily_budget / n_m)
    actual_daily_cost = stake_per_match * n_m

    multipliers = [0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 5.0]
    rows = []
    for mult in multipliers:
        b = round(current_bankroll * mult, 0)
        if b < 20:
            continue
        db = b * risk_frac
        sp = smart_round_stake(db / n_m)
        rows.append({
            "Επίπεδο Κεφαλαίου (€)": f"€{b:,.0f}",
            "Ημερήσιο Μπάτζετ (~)": f"€{sp * n_m:,.0f}",
            f"Καθαρό Ποντάρισμα / Μονό ({n_m} ματς)": f"€{sp:,.0f}",
            "Πραγματικό % Κεφαλαίου / Μέρα": f"{(sp * n_m / b) * 100:.1f}%",
        })

    return {
        "stake_per_match": stake_per_match,
        "actual_daily_cost": actual_daily_cost,
        "actual_daily_pct": round((actual_daily_cost / max(current_bankroll, 1.0)) * 100.0, 1),
        "plan_df": pd.DataFrame(rows),
    }


def build_20_match_system_analysis(singles, system_budget=50.0, block_size=4):
    legs = singles[:20]
    n = len(legs)
    if n < 2:
        return {"blocks_summary": {}, "sys46": {}}

    b_size = max(2, min(block_size, n))
    blocks = []
    for i in range(0, n, b_size):
        chunk = legs[i : i + b_size]
        if len(chunk) < 2 and blocks:
            blocks[-1].extend(chunk)
        else:
            blocks.append(chunk)

    n_blocks = len(blocks)
    stake_per_block = smart_round_stake(system_budget / max(n_blocks, 1))
    total_block_cost = stake_per_block * n_blocks

    block_rows = []
    total_block_return = 0.0
    max_block_return = 0.0
    won_blocks = 0
    lost_blocks = 0

    for b_idx, blk in enumerate(blocks, start=1):
        b_odd = 1.0
        statuses = []
        for l in blk:
            b_odd *= float(l.get("odd", 1.0))
            statuses.append(evaluate_leg_outcome(l, stake_for_leg=stake_per_block)["status"])
        b_odd = round(b_odd, 2)
        pot_ret = round(stake_per_block * b_odd, 2)
        max_block_return += pot_ret

        if any(s == "lost" for s in statuses):
            b_status = "❌ ΧΑΜΕΝΟ"
            actual_ret = 0.0
            lost_blocks += 1
        elif statuses and all(s == "won" for s in statuses):
            b_status = "✅ ΚΕΡΔΙΣΜΕΝΟ"
            actual_ret = pot_ret
            won_blocks += 1
        else:
            b_status = "⏳ ΑΝΟΙΚΤΟ"
            actual_ret = 0.0

        total_block_return += actual_ret
        block_rows.append({
            "Μπλοκ": f"Μπλοκ #{b_idx} ({len(blk)} ματς)",
            "Αγώνες": " | ".join([f"{x['home_name'][:10]}-{x['away_name'][:10]} ({x['pick_code']})" for x in blk]),
            "Απόδοση Μπλοκ": b_odd,
            "Ποντάρισμα €": f"€{stake_per_block:.0f}",
            "Πιθανή Πληρωμή €": f"€{pot_ret:.2f}",
            "Κατάσταση": b_status,
            "Επιστροφή €": f"€{actual_ret:.2f}",
        })

    avg_b_odd = float(np.mean([r["Απόδοση Μπλοκ"] for r in block_rows])) if block_rows else 1.0
    blocks_needed_breakeven = max(1, math.ceil(total_block_cost / max(stake_per_block * avg_b_odd, 1.0)))

    blocks_summary = {
        "n_blocks": n_blocks,
        "stake_per_block": stake_per_block,
        "total_cost": round(total_block_cost, 2),
        "total_return": round(total_block_return, 2),
        "net_pnl": round(total_block_return - total_block_cost, 2),
        "max_return": round(max_block_return, 2),
        "won_blocks": won_blocks,
        "lost_blocks": lost_blocks,
        "breakeven_blocks": blocks_needed_breakeven,
        "df": pd.DataFrame(block_rows),
    }

    from itertools import combinations
    top6 = legs[:6]
    sys46 = {}
    if len(top6) >= 4:
        k_req = 4 if len(top6) >= 5 else 3
        combos = list(combinations(top6, k_req))
        n_cols = len(combos)
        col_stake = max(1.0, round(system_budget / n_cols, 1))
        if col_stake >= 2.0:
            col_stake = float(round(col_stake))
        tot_sys_cost = round(col_stake * n_cols, 2)
        sys_ret = 0.0
        sys_max_ret = 0.0
        won_cols = 0
        for cmb in combos:
            c_odd = 1.0
            c_sts = []
            for l in cmb:
                c_odd *= float(l.get("odd", 1.0))
                c_sts.append(evaluate_leg_outcome(l, stake_for_leg=col_stake)["status"])
            sys_max_ret += col_stake * c_odd
            if all(s == "won" for s in c_sts):
                sys_ret += col_stake * c_odd
                won_cols += 1
        sys46 = {
            "label": f"Ζητούμενα {k_req}/{len(top6)} ({n_cols} στήλες)",
            "n_cols": n_cols,
            "col_stake": col_stake,
            "total_cost": tot_sys_cost,
            "actual_return": round(sys_ret, 2),
            "net_pnl": round(sys_ret - tot_sys_cost, 2),
            "max_return": round(sys_max_ret, 2),
            "won_cols": won_cols,
        }

    return {"blocks_summary": blocks_summary, "sys46": sys46}


def run_period_daily_backtest(
    df, start_date, end_date, stake_per_match=5.0, min_edge=0.05, odds_source="Bet365", market="1X2"
):
    trades_df, eq_df, max_dd = run_point_in_time_backtest(
        df,
        strategy_mode="Quant Value (Poisson+DC)",
        market=market,
        min_edge=min_edge,
        min_games=5,
        initial_bankroll=1000.0,
        sizing_mode="Flat 2%",
        flat_stake_pct=0.02,
        max_odd=5.5,
        odds_source=odds_source,
    )
    if trades_df.empty:
        return pd.DataFrame(), pd.DataFrame(), {}

    trades_df = trades_df.copy()
    trades_df["DateDT"] = pd.to_datetime(trades_df["Date"])
    s_dt = pd.to_datetime(start_date)
    e_dt = pd.to_datetime(end_date)
    sub = trades_df[(trades_df["DateDT"] >= s_dt) & (trades_df["DateDT"] <= e_dt)].copy()
    if sub.empty:
        return pd.DataFrame(), pd.DataFrame(), {}

    sub["Ποντάρισμα €"] = float(stake_per_match)
    sub["Επιστροφή €"] = np.where(sub["Result"] == "✅ WIN", sub["Odd"] * float(stake_per_match), 0.0)
    sub["Καθαρό €"] = sub["Επιστροφή €"] - sub["Ποντάρισμα €"]

    daily_agg = (
        sub.groupby("Date", as_index=False)
        .agg(
            matches_cnt=("Match", "count"),
            won_cnt=("Result", lambda x: (x == "✅ WIN").sum()),
            cost_eur=("Ποντάρισμα €", "sum"),
            ret_eur=("Επιστροφή €", "sum"),
            net_eur=("Καθαρό €", "sum"),
        )
    )
    daily_agg["ROI %"] = np.where(daily_agg["cost_eur"] > 0, (daily_agg["net_eur"] / daily_agg["cost_eur"]) * 100.0, 0.0).round(1)
    daily_agg["Σωρευτικό Κέρδος €"] = daily_agg["net_eur"].cumsum().round(2)
    daily_agg = daily_agg.rename(columns={
        "Date": "Ημερομηνία",
        "matches_cnt": "Ματς",
        "won_cnt": "Κερδισμένα",
        "cost_eur": "Κόστος €",
        "ret_eur": "Επιστροφή €",
        "net_eur": "Καθαρό €",
    })

    tot_cost = float(sub["Ποντάρισμα €"].sum())
    tot_ret = float(sub["Επιστροφή €"].sum())
    tot_net = tot_ret - tot_cost
    wins = int((sub["Result"] == "✅ WIN").sum())
    losses = len(sub) - wins
    roi = (tot_net / tot_cost * 100.0) if tot_cost > 0 else 0.0

    summary = {
        "bets": len(sub),
        "wins": wins,
        "losses": losses,
        "win_rate": round((wins / len(sub)) * 100.0, 1),
        "total_cost": round(tot_cost, 2),
        "total_return": round(tot_ret, 2),
        "net_pnl": round(tot_net, 2),
        "roi_pct": round(roi, 2),
    }
    return sub.drop(columns=["DateDT"]), daily_agg, summary

def evaluate_all_singles_flat(singles, flat_stake_eur=20.0):
    """
    Simulates placing `flat_stake_eur` on EVERY single pick in `singles`.
    Returns summary dict + detailed DataFrame.
    """
    if not singles:
        return {
            "total_picks": 0,
            "settled_picks": 0,
            "won_cnt": 0,
            "lost_cnt": 0,
            "pending_cnt": 0,
            "total_staked": 0.0,
            "settled_staked": 0.0,
            "gross_return": 0.0,
            "net_pnl": 0.0,
            "roi_pct": 0.0,
            "df": pd.DataFrame(),
        }

    rows = []
    won_cnt = 0
    lost_cnt = 0
    pending_cnt = 0
    gross_return = 0.0
    net_pnl = 0.0
    settled_staked = 0.0

    for idx, s in enumerate(singles, start=1):
        ev_out = evaluate_leg_outcome(s, stake_for_leg=flat_stake_eur)
        st_code = ev_out["status"]
        odd_val = float(s.get("odd", 1.0))

        if st_code == "won":
            won_cnt += 1
            ret_eur = flat_stake_eur * odd_val
            pnl_eur = ret_eur - flat_stake_eur
            gross_return += ret_eur
            net_pnl += pnl_eur
            settled_staked += flat_stake_eur
            res_lbl = "✅ ΚΕΡΔΙΣΜΕΝΟ"
        elif st_code == "lost":
            lost_cnt += 1
            ret_eur = 0.0
            pnl_eur = -flat_stake_eur
            net_pnl += pnl_eur
            settled_staked += flat_stake_eur
            res_lbl = "❌ ΧΑΜΕΝΟ"
        else:
            pending_cnt += 1
            ret_eur = 0.0
            pnl_eur = 0.0
            res_lbl = "⏳ ΑΝΟΙΚΤΟ"

        rows.append({
            "#": idx,
            "Αγώνας": s["match"],
            "Λίγκα": s["league"],
            "Σκορ / Ώρα": s.get("final_score", s["kickoff"]),
            "Πρόταση": s["pick_label"],
            "Απόδοση": round(odd_val, 2),
            "Πιθανότητα %": s["prob_pct"],
            "Ποντάρισμα €": round(flat_stake_eur, 2),
            "Επιστροφή €": round(ret_eur, 2),
            "Καθαρό Κέρδος/Ζημιά €": round(pnl_eur, 2),
            "Κατάσταση": res_lbl,
        })

    total_staked = len(singles) * flat_stake_eur
    roi_pct = (net_pnl / settled_staked * 100.0) if settled_staked > 0 else 0.0

    return {
        "total_picks": len(singles),
        "settled_picks": won_cnt + lost_cnt,
        "won_cnt": won_cnt,
        "lost_cnt": lost_cnt,
        "pending_cnt": pending_cnt,
        "total_staked": round(total_staked, 2),
        "settled_staked": round(settled_staked, 2),
        "gross_return": round(gross_return, 2),
        "net_pnl": round(net_pnl, 2),
        "roi_pct": round(roi_pct, 2),
        "df": pd.DataFrame(rows),
    }


def evaluate_all_in_one_parlay(singles, parlay_stake_eur=20.0, max_legs=10):
    """
    Combines top unique match picks into a single grand parlay ("όλα σε παρολί")
    and checks its combined odd, payout, and status.
    """
    if not singles:
        return {"legs": [], "total_odd": 1.0, "payout": 0.0, "net_profit": 0.0, "status": "pending"}

    seen_events = set()
    legs = []
    tot_odd = 1.0
    for s in singles:
        eid = s.get("event_id")
        if eid in seen_events:
            continue
        seen_events.add(eid)
        legs.append(s)
        tot_odd *= float(s.get("odd", 1.0))
        if len(legs) >= max_legs:
            break

    tot_odd = round(tot_odd, 2)
    payout = round(parlay_stake_eur * tot_odd, 2)

    statuses = [evaluate_leg_outcome(l, stake_for_leg=parlay_stake_eur)["status"] for l in legs]
    if any(st == "lost" for st in statuses):
        parlay_status = "lost"
    elif statuses and all(st == "won" for st in statuses):
        parlay_status = "won"
    else:
        parlay_status = "pending"

    return {
        "legs": legs,
        "total_odd": tot_odd,
        "payout": payout,
        "net_profit": round(payout - parlay_stake_eur, 2),
        "status": parlay_status,
    }

def evaluate_leg_outcome(leg, stake_for_leg=20.0):
    """
    Strictly and accurately evaluates match outcome for ALL markets including
    1X2, Double Chance, Goals, BTTS, Combos, Half-Time (HT_*), and HT/FT (HTFT_*).
    NEVER defaults unknown or unverified markets to 'won'.
    """
    state = str(leg.get("state", "pre")).lower()
    raw_sc = str(leg.get("final_score", "")).strip()
    m_sc = re.match(r"^\s*(\d+)\s*[-–]\s*(\d+)\s*$", raw_sc)
    raw_ht = str(leg.get("ht_score", "") or "").strip()
    m_ht = re.match(r"^\s*(\d+)\s*[-–]\s*(\d+)\s*$", raw_ht)

    if not m_sc or state not in ("post", "in"):
        return {
            "status": "pending",
            "ft_badge_html": "",
            "ht_ft_side_html": "",
            "odd_class": "odd-pill",
            "pick_class": "pick-title-pending",
            "status_html": "",
        }

    hs, as_ = int(m_sc.group(1)), int(m_sc.group(2))
    ft_str = f"{hs}-{as_}"
    ht_part = f"Ημίχρονο: <span style='color:#00D9F5; font-size:1.18rem;'>{raw_ht}</span> • " if m_ht else ""
    tag = "FT" if state == "post" else f"LIVE {leg.get('clock', '')}".strip()
    ft_html = f'<span class="ft-score-pill">{tag} Σκορ: {ft_str}</span>'
    ht_ft_side_html = (
        f'<span style="margin-left:8px; font-size:1.12rem; font-weight:900; color:#F8FAFC;">'
        f'{ht_part}Τελικό ({tag}): <span style="color:#00F5A0; font-size:1.18rem;">{ft_str}</span></span>'
    )

    odd_val = float(leg.get("odd", 1.0))
    net_win_eur = stake_for_leg * max(0.0, odd_val - 1.0)
    gross_ret_eur = stake_for_leg * odd_val
    code = str(leg.get("pick_code", "")).strip()

    def make_result(status_str, custom_msg=None):
        if status_str == "won":
            st_html = f'<div class="outcome-sub-won">✅ ΚΕΡΔΙΣΜΕΝΟ +€{net_win_eur:.2f} (Επιστροφή €{gross_ret_eur:.2f} / ποντάρισμα €{stake_for_leg:.0f})</div>'
            return {
                "status": "won",
                "ft_badge_html": ft_html,
                "ht_ft_side_html": ht_ft_side_html,
                "odd_class": "odd-pill",
                "pick_class": "pick-title-won",
                "status_html": st_html,
            }
        elif status_str == "lost":
            st_html = '<div class="outcome-sub-lost">❌ ΧΑΜΕΝΟ</div>'
            return {
                "status": "lost",
                "ft_badge_html": ft_html,
                "ht_ft_side_html": ht_ft_side_html,
                "odd_class": "odd-pill-lost",
                "pick_class": "pick-title-lost",
                "status_html": st_html,
            }
        else:
            st_html = f'<div style="color:#94AAC6; font-size:0.85rem; margin-top:4px;">{custom_msg}</div>' if custom_msg else ""
            return {
                "status": "pending",
                "ft_badge_html": ft_html,
                "ht_ft_side_html": ht_ft_side_html,
                "odd_class": "odd-pill",
                "pick_class": "pick-title-pending",
                "status_html": st_html,
            }

    if state == "post":
        act_ft = "1" if hs > as_ else ("X" if hs == as_ else "2")
        act_ht = None
        if m_ht:
            h_ht, a_ht = int(m_ht.group(1)), int(m_ht.group(2))
            act_ht = "1" if h_ht > a_ht else ("X" if h_ht == a_ht else "2")

        if code == "H":
            return make_result("won" if hs > as_ else "lost")
        elif code == "D":
            return make_result("won" if hs == as_ else "lost")
        elif code == "A":
            return make_result("won" if as_ > hs else "lost")
        elif code == "1X":
            return make_result("won" if hs >= as_ else "lost")
        elif code == "X2":
            return make_result("won" if as_ >= hs else "lost")
        elif code == "12":
            return make_result("won" if hs != as_ else "lost")
        elif code == "O15":
            return make_result("won" if (hs + as_) > 1 else "lost")
        elif code == "O25":
            return make_result("won" if (hs + as_) > 2 else "lost")
        elif code == "U25":
            return make_result("won" if (hs + as_) <= 2 else "lost")
        elif code == "O35":
            return make_result("won" if (hs + as_) > 3 else "lost")
        elif code == "U35":
            return make_result("won" if (hs + as_) <= 3 else "lost")
        elif code == "BTTS":
            return make_result("won" if (hs >= 1 and as_ >= 1) else "lost")
        elif code == "NG":
            return make_result("won" if (hs == 0 or as_ == 0) else "lost")
        elif code == "1_O15":
            return make_result("won" if (hs > as_ and (hs + as_) > 1) else "lost")
        elif code == "2_O15":
            return make_result("won" if (as_ > hs and (hs + as_) > 1) else "lost")
        elif code == "BTTS_O25":
            return make_result("won" if (hs >= 1 and as_ >= 1 and (hs + as_) > 2) else "lost")
        elif code in ("HT_1", "HT_X", "HT_2"):
            exp_ht = code.split("_")[1]
            if act_ht is None:
                return make_result("pending", "⏳ Δεν υπάρχει επίσημο σκορ ημιχρόνου για έλεγχο")
            return make_result("won" if act_ht == exp_ht else "lost")
        elif code.startswith("HTFT_") and len(code) == 7:
            exp_ht = code[5]
            exp_ft = code[6]
            # If the Full-Time part does not match, it is 100% LOST even if HT score is missing!
            if act_ft != exp_ft:
                return make_result("lost")
            # Full-Time matched; check Half-Time if available
            if act_ht is None:
                return make_result("pending", "⏳ Το τελικό πέρασε, αλλά λείπει το σκορ ημιχρόνου για επιβεβαίωση Η/Τ")
            return make_result("won" if act_ht == exp_ht else "lost")
        else:
            # Never default unknown market codes to won!
            return make_result("pending", "⏳ Μη επιβεβαιωμένη αγορά")
    else:
        # In-play definitive loss checks
        def_lost = False
        if code == "U25" and (hs + as_) > 2:
            def_lost = True
        elif code == "U35" and (hs + as_) > 3:
            def_lost = True
        elif code == "NG" and (hs >= 1 and as_ >= 1):
            def_lost = True
        return make_result("lost" if def_lost else "pending")


def render_match_inspector_panel(rep, prefix="insp"):
    m = rep["match"]
    probs = rep["probs"]
    insp = rep["inspector"]
    h_st, a_st = rep["h_st"], rep["a_st"]

    st.markdown(
        f"""
        <div class="inspector-box">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                <div>
                    <span style="color:#00D9F5; font-size:0.82rem; font-weight:700;">🧠 INSPECTOR AI BRAIN • MONTE CARLO ({probs.get('n_sims', 4000)} RUNS) • {m['league_label']}</span><br>
                    <span style="font-size:1.3rem; font-weight:800; color:#FFFFFF;">{m['home_name']} vs {m['away_name']}</span>
                </div>
                <div style="text-align:right;">
                    <span class="pre-badge">{m['detail']}</span> &nbsp;
                    <span class="fair-pill">Πιθανό Σκορ: {probs['likely_score']}</span> &nbsp;
                    <span class="odd-pill">xG: {probs['lam_h']:.2f} - {probs['lam_a']:.2f}</span>
                </div>
            </div>
            <hr style="border-color:#1D354C; margin:12px 0;">
            <div style="font-size:0.9rem; color:#E2EFFA; line-height:1.58;">
                <b>🎯 Συμπέρασμα Inspector:</b> {md_bold_to_html(insp.get('verdict', ''))}<br>
                <b>📊 Βαθμολογία & Κίνητρο:</b> {insp.get('motivation_note_full', '')}<br>
                <b>🗓️ Πρόγραμμα & Προηγούμενο Ματς:</b> {insp.get('schedule_note', '')}<br>
                <b>✈️ Ταξίδι & Έδρα:</b> {insp.get('travel_note', '')} | {insp.get('home_adv', '')}<br>
                <b>🔋 Κούραση & Φρεσκάδα:</b> {insp.get('fatigue_note', '')}<br>
                <b>🌤️ Καιρός Γηπέδου:</b> {insp.get('weather_note', '')}<br>
                <b>🧑‍⚖️ Διαιτητής:</b> {insp.get('ref_note', '')}<br>
                <b>📰 Κακές Ειδήσεις & Παράγοντες:</b> {insp.get('bad_news_note', '')} | {insp.get('news_audit', '')}<br>
                <b>📐 Quantitative Ανάλυση:</b> {insp.get('quant_note', '')}<br>
                <b>⚔️ Φόρμα, Τακτική & Στατιστικά:</b> {insp.get('tactical', '')}<br>
                <b>⚠️ Έλεγχος Παγίδας / Ίντριγκας:</b> {insp.get('trap_note', '')}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    bcol1, bcol2, bcol3, bcol4 = st.columns(4)
    with bcol1:
        render_bar(f"1 ({m['home_name'][:14]})", probs["H"] * 100, "bar-fill-green")
    with bcol2:
        render_bar("X (Ισοπαλία)", probs["D"] * 100, "bar-fill-amber")
    with bcol3:
        render_bar(f"2 ({m['away_name'][:14]})", probs["A"] * 100, "bar-fill-cyan")
    with bcol4:
        render_bar("Trap / Volatility Index", insp.get("trap_score", 25), "bar-fill-red", f"{insp.get('trap_score', 25)}/100")

    if m.get("state") in ("in", "post"):
        st_lbl = "ΤΕΛΙΚΟ ΑΠΟΤΕΛΕΣΜΑ (FT)" if m.get("state") == "post" else f"LIVE {m.get('clock', '')}"
        try:
            sm_p = cached_match_summary(m.get("league_slug", ""), m.get("event_id"))
            ht_found = extract_ht_score_from_summary(sm_p, m)
        except Exception:
            ht_found = None
        ht_txt = f"Ημίχρονο: <span style='color:#00D9F5;'>{ht_found}</span> &nbsp;|&nbsp; " if ht_found else ""
        st.markdown(
            f"""
            <div class="big-score-box">
                <span class="big-score-item" style="color:#E2EFFA;">⚽ {st_lbl}: {m['home_name']} vs {m['away_name']}</span>
                <span class="big-score-item">{ht_txt}Τελικό: <span style="color:#00F5A0;">{m.get('home_score', '0')} - {m.get('away_score', '0')}</span></span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Full Markets Table (1X2, HT, HT/FT, Goals, BTTS, Combos)
    if rep["markets"]:
        st.markdown("##### 📋 Πλήρης Πίνακας Αγορών (1X2, Ημίχρονο, Η/Τ, Γκολ, BTTS & Combos)")
        df_mk = pd.DataFrame(
            [
                {
                    "Αγορά": mk["pick_label"],
                    "Απόδοση": mk["odd"],
                    "Stoiximan Est.": mk.get("stoiximan_odd", mk["odd"]),
                    "Τύπος": mk["odds_type"],
                    "Fair Odd": mk["fair_odd"],
                    "Πιθανότητα %": mk["prob_pct"],
                    "Edge %": mk["edge_pct"],
                    "Confidence": mk["conf_score"],
                }
                for mk in rep["markets"]
            ]
        )
        st.dataframe(df_mk, use_container_width=True, hide_index=True)

    # Top Exact Scores (Ακριβές Σκορ) from Monte Carlo + Poisson
    top_sc = probs.get("top_scores", [])
    if top_sc:
        st.markdown("##### 🎯 Ακριβές Σκορ (Top 6 Monte Carlo Προσομοίωσης)")
        df_sc = pd.DataFrame(
            [
                {
                    "Ακριβές Σκορ": s["score"],
                    "Πιθανότητα %": f"{s['prob_pct']}%",
                    "Fair Odd": s["fair_odd"],
                    "Stoiximan Est.": s["stoiximan_est"],
                }
                for s in top_sc
            ]
        )
        st.dataframe(df_sc, use_container_width=True, hide_index=True)

    if h_st or a_st:
        st.markdown("##### 📊 Σύγκριση Βαθμολογίας & Γκολ Σεζόν")
        sc1, sc2 = st.columns(2)
        if h_st:
            sc1.info(f"**{m['home_name']}:** Θέση `#{h_st['rank']}/{h_st['total_teams']}` | Πόντοι `{h_st['pts']}` (`{h_st['ppg']:.2f}` PPG) | Γκολ `{h_st['gf_pg']:.2f}` υπέρ / `{h_st['ga_pg']:.2f}` κατά | Φόρμα `{m.get('home_form') or '-'}`")
        if a_st:
            sc2.info(f"**{m['away_name']}:** Θέση `#{a_st['rank']}/{a_st['total_teams']}` | Πόντοι `{a_st['pts']}` (`{a_st['ppg']:.2f}` PPG) | Γκολ `{a_st['gf_pg']:.2f}` υπέρ / `{a_st['ga_pg']:.2f}` κατά | Φόρμα `{m.get('away_form') or '-'}`")

    h_hist, _ = cached_team_recent_results(m.get("home_id", ""), m.get("league_slug", ""), limit=6)
    a_hist, _ = cached_team_recent_results(m.get("away_id", ""), m.get("league_slug", ""), limit=6)
    if h_hist or a_hist:
        st.markdown("##### 🕒 Πρόσφατα Αποτελέσματα (Τελευταία Ματς) & Μεταξύ τους (H2H)")
        hc1, hc2 = st.columns(2)
        with hc1:
            st.markdown(f"**{m['home_name']} — Τελευταία Ματς:**")
            if h_hist:
                for g in h_hist:
                    st.caption(f"• `{g['date']}`: {g['match_str']}")
            else:
                st.caption("Δεν βρέθηκαν πρόσφατα αποτελέσματα.")
        with hc2:
            st.markdown(f"**{m['away_name']} — Τελευταία Ματς:**")
            if a_hist:
                for g in a_hist:
                    st.caption(f"• `{g['date']}`: {g['match_str']}")
            else:
                st.caption("Δεν βρέθηκαν πρόσφατα αποτελέσματα.")

        h2h_games = []
        hn_low, an_low = m["home_name"].lower(), m["away_name"].lower()
        for g in (h_hist + a_hist):
            pair = f"{g['home'].lower()} {g['away'].lower()}"
            if (hn_low in pair or any(tok in pair for tok in hn_low.split() if len(tok) > 4)) and (
                an_low in pair or any(tok in pair for tok in an_low.split() if len(tok) > 4)
            ):
                key_g = f"{g['date']}|{g['match_str']}"
                if key_g not in [x["_k"] for x in h2h_games]:
                    h2h_games.append({"_k": key_g, "text": f"`{g['date']}`: **{g['home']} {g['score']} {g['away']}**"})
        if h2h_games:
            st.markdown("**⚔️ Πρόσφατα Μεταξύ τους (H2H):**")
            for hg_item in h2h_games:
                st.markdown(f"- {hg_item['text']}")


def render_ticket_card(title, subtitle, ticket_dict, css_class="ticket-box", suggested_stake=20.0):
    legs = ticket_dict.get("legs", [])
    tot_odd = ticket_dict.get("total_odd", 0.0)
    if not legs:
        st.info(f"Δεν βρέθηκαν αρκετοί διαθέσιμοι αγώνες σήμερα για το **{title}**. Δοκίμασε να επιλέξεις περισσότερες λίγκες από το αριστερό μενού ή άλλη ημερομηνία.")
        return

    pot_return = suggested_stake * tot_odd
    st.markdown(
        f"""
        <div class="{css_class}">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                <div>
                    <span style="font-size:1.22rem; font-weight:800; color:#FFFFFF;">{title}</span><br>
                    <span style="font-size:0.85rem; color:#A5B8D0;">{subtitle}</span>
                </div>
                <div style="text-align:right;">
                    <span class="odd-pill">Συνολική Απόδοση: {tot_odd:.2f}</span><br>
                    <small style="color:#9CB0C9;">Με €{suggested_stake:.0f} → Επιστροφή <b>€{pot_return:.2f}</b></small>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for idx, leg in enumerate(legs, start=1):
        edge_color = "#00F5A0" if leg["edge_pct"] >= 0 else "#FBBF24"
        bar_cls = "bar-fill-green" if leg["edge_pct"] >= 0 else "bar-fill-amber"
        clean_reason = md_bold_to_html(leg["reason"])
        ev_out = evaluate_leg_outcome(leg, stake_for_leg=suggested_stake)
        odd_cls = ev_out["odd_class"]
        pick_cls = ev_out["pick_class"]
        ft_side_html = f" {ev_out['ft_badge_html']}" if ev_out["ft_badge_html"] else ""
        ht_ft_big = f"<div style='margin-top:6px;'>{ev_out['ht_ft_side_html']}</div>" if ev_out["ht_ft_side_html"] else ""

        st.markdown(
            f"""
            <div class="leg-card">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                    <span><b>#{idx} • {leg['match']}</b> <small style="color:#8EA4C0;">({leg['league']} • {leg['kickoff']})</small></span>
                    <span>
                        <span class="{pick_cls}">{leg['pick_label']}</span> &nbsp;
                        <span class="{odd_cls}">@ {leg['odd']:.2f}</span>{ft_side_html}
                        <span class="fair-pill">Stoiximan Est. {leg.get('stoiximan_odd', leg['odd'])}</span>
                        <span class="fair-pill">Fair {leg['fair_odd']}</span>
                        <small style="color:#8EA4C0;">({leg['odds_type']})</small>
                    </span>
                </div>
                {ht_ft_big}
                {ev_out['status_html']}
                <div style="margin-top:8px; font-size:0.84rem; color:#C4D4E4;">
                    🎯 Πιθανότητα Μοντέλου: <b style="color:#00F5A0;">{leg['prob_pct']}%</b> |
                    Σκορ: <b>{leg.get('final_score', leg['kickoff'])}</b> |
                    xG Πριν: <b>{leg.get('pre_xg', '-')}</b> |
                    MC xG: <b>{leg.get('xg_pair', '-')}</b> |
                    Edge: <b style="color:{edge_color};">{leg['edge_pct']:+.1f}%</b> |
                    Confidence: <b>{leg['conf_score']}/100</b> |
                    Πιθανό Σκορ: <b>{leg['likely_score']}</b>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        c_b1, c_b2 = st.columns(2)
        with c_b1:
            render_bar("Confidence Score", leg["conf_score"], "bar-fill-cyan", f"{leg['conf_score']}/100")
        with c_b2:
            render_bar("Monte Carlo Win Prob", leg["prob_pct"], bar_cls, f"{leg['prob_pct']}%")

        st.markdown(
            f'<div style="background:#0C1626; border-left:3px solid #00F5A0; padding:8px 12px; border-radius:6px; margin-bottom:12px; font-size:0.86rem; color:#DCE7F2;">💡 <b>ΓΙΑΤΙ:</b> {clean_reason}</div>',
            unsafe_allow_html=True,
        )


# ==============================================================================
# SIDEBAR CONTROLS
# ==============================================================================
with st.sidebar:
    st.markdown("## ⚡ QUANT PITCH")
    st.caption("Monte Carlo 4,000 Runs • HT/FT & Exact Score • Suspicious Radar • Backtest")
    st.divider()

    st.markdown("### 📅 Ημερομηνία & Λίγκες")
    global_date = st.date_input("Ημερομηνία Κουπονιού", value=datetime.now())
    selected_espn_leagues = st.multiselect(
        "Ενεργά Πρωταθλήματα (100% Free):",
        options=list(ESPN_LEAGUES.keys()),
        default=[
            "🇬🇷 Super League Greece",
            "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League",
            "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Championship",
            "🇪🇸 La Liga",
            "🇮🇹 Serie A",
            "🇩🇪 Bundesliga",
            "🇫🇷 Ligue 1",
            "🏆 Champions League",
            "🏆 Europa League",
            "🏆 Conference League",
            "🇳🇱 Eredivisie",
            "🇵🇹 Liga Portugal",
            "🇹🇷 Super Lig",
        ],
    )

    st.divider()
    st.markdown("### 💼 Κεφάλαιο & API Key")
    daily_unit = st.number_input("Βασική Μονάδα / Ποντάρισμα Δελτίου (€)", min_value=5.0, max_value=5000.0, value=20.0, step=5.0)
    surebet_stake = st.number_input("Κεφάλαιο Surebet (€)", min_value=10.0, max_value=50000.0, value=100.0, step=10.0)
    odds_api_key = st.text_input(
        "The Odds API Key (Προαιρετικό • 0€)",
        type="password",
        help="Δωρεάν εγγραφή χωρίς κάρτα στο the-odds-api.com (500 requests/μήνα) για το Live Surebet, Suspicious/Steam Radar & Pinnacle Smart Money.",
    )

    st.divider()
    st.info("💡 **100% Free Stack:** ESPN Live/Standings/Schedule + Open-Meteo Καιρός + Google News RSS + Football-Data.co.uk + Monte Carlo Engine.")

# ==============================================================================
# MAIN HEADER & TABS
# ==============================================================================
st.markdown(
    """
<div class="terminal-header">
    <p class="terminal-title">⚡ QUANT PITCH // MONTE CARLO, HT/FT, EXACT SCORE & SPORTS TERMINAL</p>
    <p class="terminal-sub">🏆 Τι να Παίξεις Σήμερα • 🔥 Φωτιά • 🃏 Τζόκερ • 💥 Εκπλήξεις • 🔎 Match Inspector (1X2, Η/Τ, Ακριβές Σκορ, BTTS, Combo) • 🔴 Live • 🚨 Ύποπτα & Surebets • 📊 Backtest</p>
</div>
""",
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
    [
        "🏆 Τι να Παίξεις Σήμερα",
        "🔎 Αναζήτηση Ομάδας & Αγώνα",
        "🔴 Live Radar & Stats",
        "🚨 Ύποπτα / Στημένα & Surebets",
        "📊 Point-in-Time Backtest",
        "📰 Ειδήσεις & Παράγοντες",
    ]
)

date_str = global_date.strftime("%Y%m%d")

with st.spinner("Φόρτωση προγράμματος & στατιστικών..."):
    day_matches = cached_espn_matches(tuple(selected_espn_leagues), date_str)
    slugs = tuple(set(m["league_slug"] for m in day_matches)) if day_matches else ()
    standings_map = cached_standings(slugs) if slugs else {}

# ==============================================================================
# TAB 1: ΤΙ ΝΑ ΠΑΙΞΕΙΣ ΣΗΜΕΡΑ (BEST PICKS, FIRE, JOKER, SURPRISES, DOUBLES, TREBLES)
# ==============================================================================
with tab1:
    st.subheader(f"🏆 Τι να Παίξεις Σήμερα — Δελτία, Αποδόσεις & Εκπλήξεις ({global_date.strftime('%d/%m/%Y')})")
    st.caption(
        "Τρέχει **Monte Carlo προσομοίωση χιλιάδων αγώνων**, συνδυάζει **Βαθμολογίες, Φόρμα, Κούραση, Καιρό & Ειδήσεις/Απουσίες** και ξεχωρίζει τις καλύτερες επιλογές σε αποδόσεις, Δελτίο Φωτιά, Τζόκερ, Εκπλήξεις, Δυάδες και Τριάδες."
    )

    ctl1, ctl2, ctl3 = st.columns([2, 1, 1])
    scan_news_toggle = ctl1.checkbox("📰 Συμπερίληψη Live Σκαναρίσματος Ειδήσεων & Απουσιών", value=True)
    max_news_cnt = ctl2.slider("Μέγιστα Ματς για News Scan", 4, 25, 12)
    gen_btn = ctl3.button("⚡ Υπολόγισε Σημερινές Επιλογές", type="primary", use_container_width=True)

    cache_key = f"{date_str}|{','.join(sorted(selected_espn_leagues))}|{scan_news_toggle}|{max_news_cnt}"
    if gen_btn or st.session_state.get("daily_cache_key") != cache_key:
        with st.spinner("Τρέχω Monte Carlo προσομοίωση, έδρα, καιρό, φόρμα & ειδήσεις..."):
            analyzed, match_reports = analyze_daily_slate(
                day_matches, standings_map, scan_news=scan_news_toggle, max_news_matches=max_news_cnt
            )
            tickets = build_daily_tickets(analyzed)
            st.session_state["daily_tickets"] = tickets
            st.session_state["daily_match_reports"] = match_reports
            st.session_state["daily_cache_key"] = cache_key

    tickets = st.session_state.get("daily_tickets", {})
    match_reports = st.session_state.get("daily_match_reports", [])

    if not tickets or not tickets.get("singles"):
        st.warning(
            f"Δεν βρέθηκαν αγώνες στις επιλεγμένες λίγκες για τις **{global_date.strftime('%d/%m/%Y')}**. "
            "Διάλεξε άλλη ημερομηνία ή πρόσθεσε περισσότερα πρωταθλήματα από το αριστερό sidebar."
        )
    else:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("🎯 Απόδοση Παρολί 70%+", f"{tickets.get('parlay_70plus', {}).get('total_odd', 0.0):.2f}")
        k2.metric("🔥 Απόδοση Δελτίου Φωτιά", f"{tickets['fire_ticket']['total_odd']:.2f}")
        k3.metric("🃏 Απόδοση Δελτίου Τζόκερ", f"{tickets['joker_ticket']['total_odd']:.2f}")
        k4.metric("💥 Εκπλήξεις Ημέρας", len(tickets.get("surprise_picks", {}).get("legs", [])))

        sub_t0, sub_t1, sub_t2, sub_t3, sub_t4, sub_t5, sub_t6 = st.tabs(
            ["🎯 Παρολί 70%+", "🔥 Δελτίο Φωτιά", "🃏 Δελτίο Τζόκερ", "💥 Εκπλήξεις (Μεγάλες Αποδόσεις)", "✌️ Δυάδες Ημέρας", "🤟 Τριάδες Ημέρας", "🎯 Τα Καλύτερα Μεμονωμένα"]
        )

        with sub_t0:
            render_ticket_card(
                "🎯 ΠΑΡΟΛΙ ΥΨΗΛΗΣ ΠΙΘΑΝΟΤΗΤΑΣ (70%+)",
                "Επιλογές που προκύπτουν απευθείας από την κατανομή πιθανοτήτων των αγώνων με πιθανότητα >= 70%.",
                tickets.get("parlay_70plus", {"legs": [], "total_odd": 0.0}),
                css_class="ticket-box",
                suggested_stake=daily_unit,
            )

        with sub_t1:
            render_ticket_card(
                "🔥 ΤΟ ΔΕΛΤΙΟ «ΦΩΤΙΑ» ΤΗΣ ΗΜΕΡΑΣ",
                "Τα 3–4 κορυφαία σημεία με δυνατές αποδόσεις (1.80–3.60), θετικό Edge, έδρα/φόρμα/καιρό & στήριξη από ειδήσεις.",
                tickets["fire_ticket"], css_class="fire-box", suggested_stake=daily_unit,
            )

        with sub_t2:
            render_ticket_card(
                "🃏 ΤΟ ΔΕΛΤΙΟ «ΤΖΟΚΕΡ» (HIGH-ODDS BOMBA)",
                "Επιλογές υψηλών αποδόσεων (2.60–7.50) με value/edge προφίλ ή σήματα από απουσίες/κούραση/παράγοντες.",
                tickets["joker_ticket"], css_class="joker-box", suggested_stake=max(5.0, round(daily_unit * 0.25, 0)),
            )

        with sub_t3:
            render_ticket_card(
                "💥 ΚΑΘΗΜΕΡΙΝΕΣ ΕΚΠΛΗΞΕΙΣ ΜΕΓΑΛΩΝ ΑΠΟΔΟΣΕΩΝ (2.80 – 11.00)",
                "Αουτσάιντερ & μεγάλες αποδόσεις όπου η Monte Carlo προσομοίωση, η κούραση/έδρα ή τα red flags δίνουν αξία.",
                tickets["surprise_picks"], css_class="surprise-box", suggested_stake=max(5.0, round(daily_unit * 0.25, 0)),
            )

        with sub_t4:
            c_d1, c_d2 = st.columns(2)
            with c_d1:
                render_ticket_card(
                    "✌️ ΔΥΑΔΑ ΑΣΦΑΛΕΙΑΣ (CORE DOUBLE)",
                    "Τα 2 πιο σταθερά σημεία με υψηλή πιθανότητα επιβεβαίωσης.",
                    tickets["safe_double"], css_class="panel-card", suggested_stake=daily_unit * 1.5,
                )
            with c_d2:
                render_ticket_card(
                    "💎 ΔΥΑΔΑ ΑΞΙΑΣ (VALUE DOUBLE)",
                    "2 επιλογές με υψηλότερο Edge και δυνατή συνδυαστική απόδοση.",
                    tickets["value_double"], css_class="panel-card", suggested_stake=daily_unit,
                )

        with sub_t5:
            c_tr1, c_tr2 = st.columns(2)
            with c_tr1:
                render_ticket_card(
                    "🤟 ΤΡΙΑΔΑ ΗΜΕΡΑΣ (BALANCED TREBLE)",
                    "3 διαφορετικοί αγώνες με ισορροπία πιθανότητας, φόρμας & απόδοσης.",
                    tickets["balanced_treble"], css_class="panel-card", suggested_stake=daily_unit,
                )
            with c_tr2:
                render_ticket_card(
                    "⚽ ΤΡΙΑΔΑ ΓΚΟΛ & COMBO (OVER / UNDER / BTTS)",
                    "3 αγώνες βάσει Monte Carlo xG, καιρού & επιθετικής/αμυντικής δυναμικής.",
                    tickets["goals_treble"], css_class="panel-card", suggested_stake=daily_unit,
                )

        with sub_t6:
            st.markdown("### 🎯 Τα Καλύτερα Μεμονωμένα Ματς Σήμερα, Όλα σε Παρολί & Σύστημα Πονταρίσματος")
            singles = tickets["singles"]

            st.markdown("#### 💼 Προσομοίωση Πονταρίσματος (Μονά σε Όλα vs Παρολί)")
            sim_c1, sim_c2, sim_c3 = st.columns(3)
            flat_all_stake = sim_c1.number_input("Ποσό σε ΚΑΘΕΝΑ από τα Μονά (€)", min_value=1.0, max_value=5000.0, value=float(daily_unit), step=5.0, key="flat_all_stake_inp")
            mega_parlay_stake = sim_c2.number_input("Ποσό στο Μεγάλο Παρολί (€)", min_value=1.0, max_value=5000.0, value=max(5.0, round(float(daily_unit) * 0.25, 0)), step=2.0, key="mega_parlay_stake_inp")
            _cap_legs = min(10, len(singles))
            if _cap_legs >= 2:
                max_mega_legs = sim_c3.slider("Μέγιστα Ματς στο Παρολί Όλων", min_value=2, max_value=_cap_legs, value=min(6, _cap_legs), key="mega_parlay_legs_sl")
            else:
                max_mega_legs = max(1, len(singles))
                sim_c3.caption(f"Διαθέσιμα ματς στο παρολί: {len(singles)}")

            flat_summary = evaluate_all_singles_flat(singles, flat_stake_eur=flat_all_stake)
            mega_parlay = evaluate_all_in_one_parlay(singles, parlay_stake_eur=mega_parlay_stake, max_legs=max_mega_legs)

            fm1, fm2, fm3, fm4 = st.columns(4)
            fm1.metric("Σύνολο Μονών (Κόστος)", f"€{flat_summary['total_staked']:.2f}", f"{flat_summary['total_picks']} ματς")
            fm2.metric("Επιστροφές Μονών", f"€{flat_summary['gross_return']:.2f}", f"{flat_summary['won_cnt']}W / {flat_summary['lost_cnt']}L / {flat_summary['pending_cnt']}P")
            fm3.metric("Καθαρό Κέρδος / Ζημιά Μονών", f"€{flat_summary['net_pnl']:+.2f}", f"ROI: {flat_summary['roi_pct']:+.1f}%")
            fm4.metric("Απόδοση Παρολί Όλων", f"{mega_parlay['total_odd']:.2f}", f"Πληρωμή €{mega_parlay['payout']:.2f}")

            df_singles = pd.DataFrame(
                [
                    {
                        "Λίγκα": s["league"], "Αγώνας": s["match"], "Σκορ / Ώρα": s.get("final_score", s["kickoff"]),
                        "xG Πριν": s.get("pre_xg", "-"), "MC xG": s.get("xg_pair", "-"),
                        "Πρόταση": s["pick_label"],
                        "Αποτέλεσμα": (
                            f"❌ ΧΑΜΕΝΟ (-€{flat_all_stake:.2f})"
                            if evaluate_leg_outcome(s, flat_all_stake)["status"] == "lost"
                            else (f"✅ ΚΕΡΔΙΣΜΕΝΟ (+€{flat_all_stake * max(0.0, s['odd']-1.0):.2f})" if evaluate_leg_outcome(s, flat_all_stake)["status"] == "won" else "⏳ ΑΝΟΙΚΤΟ")
                        ),
                        "Απόδοση": f"❌ {s['odd']:.2f}" if evaluate_leg_outcome(s, flat_all_stake)["status"] == "lost" else (f"✅ {s['odd']:.2f}" if evaluate_leg_outcome(s, flat_all_stake)["status"] == "won" else f"{s['odd']:.2f}"),
                        "FT / Live Σκορ": s.get("final_score", s["kickoff"]),
                        "Stoiximan Est.": s.get("stoiximan_odd", s["odd"]), "Τύπος": s["odds_type"],
                        "Fair Odd": s["fair_odd"], "Πιθανότητα %": s["prob_pct"], "Edge %": s["edge_pct"],
                        "Confidence": s["conf_score"], "Πιθανό Σκορ": s["likely_score"],
                    }
                    for s in singles
                ]
            )
            st.dataframe(df_singles, use_container_width=True, hide_index=True)

            st.divider()
            st.markdown("### 🔗 Όλα τα Καλύτερα Μαζί σε Ένα Παρολί")
            mega_ticket_dict = {
                "legs": mega_parlay["legs"],
                "total_odd": mega_parlay["total_odd"],
            }
            render_ticket_card(
                f"🔗 ΣΥΝΔΥΑΣΤΙΚΟ ΠΑΡΟΛΙ ({len(mega_parlay['legs'])} ΕΠΙΛΟΓΕΣ)",
                "Όλες οι επιλεγμένες αναμετρήσεις ενωμένες σε ένα παρολί με έλεγχο κατάστασης (κερδισμένο / χαμένο / ανοικτό).",
                mega_ticket_dict,
                css_class="ticket-box",
                suggested_stake=mega_parlay_stake,
            )

            if any(s.get("state") == "post" for s in singles):
                st.info(
                    "🛡️ **Strict Pre-Match Mode (0% Look-Ahead):** Για τους ληγμένους αγώνες (`FT`), το μοντέλο αφαίρεσε αυτόματα τα γκολ, τους βαθμούς, τη φόρμα και τα μετα-αγωνιστικά νέα του ίδιου του αγώνα πριν βγάλει την πρόβλεψη. Για απόλυτη επαλήθευση με πραγματικές αποδόσεις πριν τη σέντρα, κλείδωσε τις προβλέψεις πριν ξεκινήσουν τα ματς (παρακάτω) ή τρέξε το Backtest Περιόδου/Ημέρας."
                )

            st.divider()
            st.markdown("### 🔒 Κλείδωμα Προβλέψεων Πριν τη Σέντρα (Pre-Match Snapshot Vault)")
            st.caption("Πάτα **Κλείδωμα** πριν αρχίσουν τα ματς για να αποθηκεύσεις τις ακριβείς προ-αγωνιστικές προβλέψεις σε αρχείο `.json` και να τις ελέγξεις μετά τη λήξη χωρίς καμία αλλαγή.")
            lk1, lk2 = st.columns(2)
            with lk1:
                snapshot_payload = {
                    "locked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "coupon_date": date_str,
                    "singles": [
                        {
                            "event_id": s.get("event_id"),
                            "match": s.get("match"),
                            "league": s.get("league"),
                            "pick_code": s.get("pick_code"),
                            "pick_label": s.get("pick_label"),
                            "odd": s.get("odd"),
                            "prob_pct": s.get("prob_pct"),
                            "edge_pct": s.get("edge_pct"),
                            "pre_xg": s.get("pre_xg"),
                            "xg_pair": s.get("xg_pair"),
                        }
                        for s in singles
                    ],
                }
                st.download_button(
                    "🔒 Κλείδωσε & Κατέβασε Προβλέψεις Πριν τη Σέντρα (.json)",
                    data=json.dumps(snapshot_payload, ensure_ascii=False, indent=2).encode("utf-8"),
                    file_name=f"quant_pitch_locked_{date_str}.json",
                    mime="application/json",
                    use_container_width=True,
                )
            with lk2:
                uploaded_lock = st.file_uploader("📂 Φόρτωσε Κλειδωμένο Αρχείο (.json) για Έλεγχο Αποτελεσμάτων", type=["json"], key="upload_locked_json")
                if uploaded_lock is not None:
                    try:
                        locked_data = json.load(uploaded_lock)
                        locked_picks = locked_data.get("singles", [])
                        score_lookup = {str(m["event_id"]): m for m in day_matches}
                        graded_rows = []
                        w_cnt, l_cnt, p_cnt, tot_ret_l, tot_cost_l = 0, 0, 0, 0.0, 0.0
                        for lp in locked_picks:
                            m_live = score_lookup.get(str(lp.get("event_id")))
                            eval_leg = dict(lp)
                            if m_live:
                                eval_leg["state"] = m_live.get("state", "pre")
                                eval_leg["clock"] = m_live.get("clock", "")
                                eval_leg["final_score"] = f"{m_live.get('home_score', '0')}-{m_live.get('away_score', '0')}" if m_live.get("state") in ("in", "post") else m_live.get("detail", "PRE")
                                if m_live.get("state") in ("in", "post"):
                                    try:
                                        sm_l = cached_match_summary(m_live.get("league_slug", ""), m_live.get("event_id"))
                                        eval_leg["ht_score"] = extract_ht_score_from_summary(sm_l, m_live)
                                    except Exception:
                                        eval_leg["ht_score"] = None
                            else:
                                eval_leg["state"] = "pre"
                                eval_leg["final_score"] = "Εκτός τρέχουσας ημέρας"

                            ev_l = evaluate_leg_outcome(eval_leg, stake_for_leg=flat_all_stake)
                            if ev_l["status"] == "won":
                                w_cnt += 1
                                tot_cost_l += flat_all_stake
                                tot_ret_l += flat_all_stake * float(lp.get("odd", 1.0))
                                st_txt = f"✅ ΚΕΡΔΙΣΜΕΝΟ (+€{flat_all_stake * max(0.0, float(lp.get('odd', 1.0))-1.0):.2f})"
                            elif ev_l["status"] == "lost":
                                l_cnt += 1
                                tot_cost_l += flat_all_stake
                                st_txt = f"❌ ΧΑΜΕΝΟ (-€{flat_all_stake:.2f})"
                            else:
                                p_cnt += 1
                                st_txt = "⏳ ΑΝΟΙΚΤΟ"

                            graded_rows.append({
                                "Αγώνας": lp.get("match"),
                                "Κλειδωμένη Πρόταση": lp.get("pick_label"),
                                "Κλειδωμένη Απόδοση": lp.get("odd"),
                                "Τελικό Σκορ": eval_leg.get("final_score"),
                                "Αποτέλεσμα": st_txt,
                            })
                        net_l = tot_ret_l - tot_cost_l
                        roi_l = (net_l / tot_cost_l * 100.0) if tot_cost_l > 0 else 0.0
                        st.success(f"🔒 Έλεγχος Κλειδωμένων ({locked_data.get('locked_at', '')}): **{w_cnt}W - {l_cnt}L - {p_cnt}P** | Καθαρό: **€{net_l:+.2f}** (ROI: **{roi_l:+.1f}%**)")
                        st.dataframe(pd.DataFrame(graded_rows), use_container_width=True, hide_index=True)
                    except Exception as e:
                        st.error(f"Σφάλμα ανάγνωσης αρχείου κλειδώματος: {e}")

            st.divider()
            st.markdown("### 📈 Κομπιουτεράκι Κεφαλαίου & Προσεκτικού Compounding (Καθαρά Στρογγυλεμένα Ποσά)")
            st.caption("Βάζεις το τρέχον κεφάλαιό σου (π.χ. όσο ανεβαίνει ο λογαριασμός) και σου βγάζει **καθαρά ανθρώπινα ποσά** (π.χ. €5, €10, €15, €25 — ποτέ ύποπτα δεκαδικά τύπου €21.23) για να προστατεύεις τον λογαριασμό σου.")

            cp1, cp2, cp3 = st.columns(3)
            user_bankroll = cp1.number_input("Τρέχον Κεφάλαιο Λογαριασμού (€)", min_value=20.0, max_value=100000.0, value=500.0, step=50.0, key="comp_bankroll_inp")
            comp_n_matches = cp2.number_input("Αριθμός Μονών Ματς Ημέρας", min_value=1, max_value=30, value=min(20, max(1, len(singles))), step=1, key="comp_matches_inp")
            comp_risk_pct = cp3.slider("Ημερήσιο Ρίσκο (% Κεφαλαίου)", min_value=4, max_value=25, value=10, key="comp_risk_sl")

            comp_res = build_compounding_plan(user_bankroll, matches_per_day=comp_n_matches, daily_risk_pct=comp_risk_pct)
            cm1, cm2, cm3 = st.columns(3)
            cm1.metric("🎯 Καθαρό Ποντάρισμα / Μονό", f"€{comp_res['stake_per_match']:.0f}")
            cm2.metric("Συνολικό Ποντάρισμα Ημέρας", f"€{comp_res['actual_daily_cost']:.0f}")
            cm3.metric("Πραγματικό Ρίσκο Ημέρας", f"{comp_res['actual_daily_pct']}% κεφαλαίου")

            with st.expander("📊 Πίνακας Κλιμάκωσης (Compounding) — Πόσο να ποντάρεις καθώς ανεβαίνει ο λογαριασμός", expanded=True):
                st.dataframe(comp_res["plan_df"], use_container_width=True, hide_index=True)

            st.divider()
            st.markdown("### 🧩 Σύστημα Παρολί για 10–20 Αγώνες (Στόχος: Επιστροφή Κεφαλαίου + Μεγάλο Κέρδος)")
            st.caption("Ένα σκέτο 20άρι παρολί σπάει εύκολα. Σπάζοντας τους αγώνες σε **Μπλοκ των 4** (π.χ. 5 τετράδες) ή παίζοντας **Ζητούμενα 4/6 (15 στήλες)** στα 6 καλύτερα, αρκεί να περάσει 1 μπλοκ για να πάρεις πίσω τα λεφτά σου, ενώ με 2–3 μπλοκ γράφεις μεγάλο ταμείο!")

            sy1, sy2 = st.columns(2)
            sys_budget = sy1.number_input("Συνολικό Μπάτζετ για Σύστημα (€)", min_value=10.0, max_value=5000.0, value=50.0, step=10.0, key="sys20_budget_inp")
            sys_blk_size = sy2.selectbox("Μέγεθος Μπλοκ (Ομάδες Αγώνων)", [3, 4, 5], index=1, key="sys20_blk_sel")

            sys_out = build_20_match_system_analysis(singles, system_budget=sys_budget, block_size=sys_blk_size)
            bs = sys_out.get("blocks_summary", {})
            s46 = sys_out.get("sys46", {})

            if bs and not bs["df"].empty:
                st.markdown(f"#### 🔹 Επιλογή Α: {bs['n_blocks']} Ανεξάρτητα Μπλοκ των {sys_blk_size} Αγώνων")
                bm1, bm2, bm3, bm4 = st.columns(4)
                bm1.metric("Κόστος Συστήματος", f"€{bs['total_cost']:.0f}", f"€{bs['stake_per_block']:.0f} / μπλοκ")
                bm2.metric("Μπλοκ για Επιστροφή (Breakeven)", f"{bs['breakeven_blocks']} από {bs['n_blocks']}")
                bm3.metric("Μέγιστη Πληρωμή (αν περάσουν όλα)", f"€{bs['max_return']:,.2f}")
                bm4.metric("Τρέχον Αποτέλεσμα Μπλοκ", f"€{bs['net_pnl']:+.2f}", f"Επιστροφή €{bs['total_return']:.2f}")
                st.dataframe(bs["df"], use_container_width=True, hide_index=True)

            if s46:
                st.markdown(f"#### 🔹 Επιλογή Β: {s46['label']} στα Top 6 Ματς (Κλασικό Σύστημα Ζητουμένων)")
                sm1, sm2, sm3, sm4 = st.columns(4)
                sm1.metric("Κόστος Συστήματος", f"€{s46['total_cost']:.2f}", f"€{s46['col_stake']:.2f} / στήλη")
                sm2.metric("Κερδισμένες Στήλες", f"{s46['won_cols']} / {s46['n_cols']}")
                sm3.metric("Μέγιστη Πληρωμή (6/6)", f"€{s46['max_return']:,.2f}")
                sm4.metric("Τρέχον Καθαρό Αποτέλεσμα", f"€{s46['net_pnl']:+.2f}", f"Επιστροφή €{s46['actual_return']:.2f}")

            st.divider()
            st.markdown("### 🧪 Πραγματικό Backtest Περιόδου & Ημέρας (Αληθινές Αποδόσεις Bet365 / Pinnacle — 0% Κλεψιά)")
            st.caption("Έλεγξε αν η στρατηγική των μονών βγάζει **πραγματικά κέρδος** σε συγκεκριμένη μέρα ή περίοδο (π.χ. 1 μήνα ή 1 σεζόν) χρησιμοποιώντας αυστηρά τα τότε δεδομένα και τις τότε πραγματικές αποδόσεις.")

            pb1, pb2, pb3, pb4 = st.columns(4)
            pb_league = pb1.selectbox("Πρωτάθλημα", list(FD_LEAGUES.keys()), key="pb_league_sel")
            pb_season = pb2.selectbox("Σεζόν", ["2627", "2526", "2425", "2324"], index=1, key="pb_season_sel")
            pb_odds = pb3.selectbox("Bookmaker", ["Bet365", "Market Max", "Pinnacle Opening"], key="pb_odds_sel")
            pb_stake = pb4.number_input("Ποσό ανά Μονό (€)", min_value=1.0, max_value=1000.0, value=5.0, step=1.0, key="pb_stake_inp")

            pb5, pb6, pb7 = st.columns(3)
            pb_start = pb5.date_input("Από Ημερομηνία", value=datetime(2025, 8, 1), key="pb_start_dt")
            pb_end = pb6.date_input("Έως Ημερομηνία", value=datetime.now(), key="pb_end_dt")
            pb_min_edge = pb7.slider("Ελάχιστο Edge (%)", 1, 15, 5, key="pb_edge_sl")

            if st.button("🚀 Τρέξε Αληθινό Backtest Περιόδου / Ημέρας", type="primary", use_container_width=True, key="pb_run_btn"):
                with st.spinner("Τρέχω χρονολογικό Point-in-Time backtest με πραγματικές αποδόσεις..."):
                    df_pb = cached_fd_csv(pb_season, FD_LEAGUES[pb_league])
                    if df_pb is None or df_pb.empty:
                        st.error(f"Δεν βρέθηκε dataset για {pb_league} σεζόν {pb_season}. Δοκίμασε σεζόν 2526 ή 2425.")
                    else:
                        sub_tr, daily_df, p_sum = run_period_daily_backtest(
                            df_pb, pb_start, pb_end,
                            stake_per_match=pb_stake, min_edge=pb_min_edge / 100.0,
                            odds_source=pb_odds, market="1X2"
                        )
                        if sub_tr.empty:
                            st.warning("Δεν βρέθηκαν αγώνες με αυτά τα φίλτρα στις επιλεγμένες ημερομηνίες. Διεύρυνε το εύρος ημερομηνιών ή άλλαξε σεζόν.")
                        else:
                            pm1, pm2, pm3, pm4 = st.columns(4)
                            pm1.metric("Σύνολο Μονών", f"{p_sum['bets']} ({p_sum['wins']}W-{p_sum['losses']}L)", f"WR {p_sum['win_rate']}%")
                            pm2.metric("Συνολικό Κόστος", f"€{p_sum['total_cost']:,.2f}")
                            pm3.metric("Συνολικές Επιστροφές", f"€{p_sum['total_return']:,.2f}")
                            pm4.metric("Πραγματικό Καθαρό Κέρδος", f"€{p_sum['net_pnl']:+,.2f}", f"ROI: {p_sum['roi_pct']:+.2f}%")

                            st.markdown("##### 📅 Ανάλυση ανά Ημέρα (Πραγματικό Ταμείο Ημέρας)")
                            st.dataframe(daily_df, use_container_width=True, hide_index=True)

                            with st.expander("📋 Αναλυτικά Όλα τα Μονά της Περιόδου"):
                                st.dataframe(sub_tr, use_container_width=True, hide_index=True)

            st.markdown("#### 📖 Αναλυτική Αιτιολόγηση («ΓΙΑΤΙ») ανά Αγώνα")
            for idx, s in enumerate(singles[:15], start=1):
                with st.expander(f"#{idx} • {s['match']} → {s['pick_label']} @ {s['odd']:.2f} (Conf {s['conf_score']}/100 | Edge {s['edge_pct']:+.1f}%)"):
                    st.markdown(f"**Διοργάνωση:** {s['league']} | **Σκορ / Ώρα:** `{s.get('final_score', s['kickoff'])}` | **Πιθανό Σκορ:** `{s['likely_score']}` | **MC xG Σύνολο:** `{s['exp_goals']}`")
                    st.markdown(f"💡 **ΓΙΑΤΙ:** {md_bold_to_html(s['reason'])}", unsafe_allow_html=True)


# ==============================================================================
# TAB 2: TEAM SEARCH & MATCH SEARCH WITH MONTE CARLO + ALL MARKETS (HT, FT, SCORE)
# ==============================================================================
with tab2:
    st.subheader("🔎 Αναζήτηση Ομάδας & Αναζήτηση Αγώνα — Monte Carlo + Όλες οι Αγορές")
    st.caption("Κάθε αγώνας προσομοιώνεται με Monte Carlo και σου δίνει **1X2, Ημίχρονο, Η/Τ (HT/FT), Over/Under, Goal/Goal (BTTS), Combo bets και Ακριβές Σκορ** με αποδόσεις & πιθανότητες.")

    search_mode = st.radio(
        "Τύπος Αναζήτησης:",
        ["⚽ Αναζήτηση Αγώνα (Full Markets: 1X2, Η/Τ, Ακριβές Σκορ, BTTS)", "🛡️ Αναζήτηση Ομάδας (Team Deep Dive)"],
        horizontal=True,
    )

    if search_mode.startswith("⚽"):
        if not day_matches:
            st.info("Δεν υπάρχουν αγώνες για τη συγκεκριμένη ημερομηνία/λίγκες. Άλλαξε ημερομηνία ή λίγες από το sidebar.")
        else:
            match_labels = [
                f"{m['home_name']} vs {m['away_name']} ({m['league_label']} • {m['detail']})"
                for m in day_matches
            ]
            query_match = st.text_input("Φίλτρο αναζήτησης αγώνα (πληκτρολόγησε μέρος ονόματος ομάδας):", "")
            filtered_indices = [
                i for i, lbl in enumerate(match_labels)
                if not query_match.strip() or query_match.strip().lower() in lbl.lower()
            ]
            if not filtered_indices:
                st.warning("Δεν βρέθηκε αγώνας με αυτό το φίλτρο.")
            else:
                sel_idx = st.selectbox(
                    "Επίλεξε Αγώνα:",
                    options=filtered_indices,
                    format_func=lambda i: match_labels[i],
                )
                chosen_m = day_matches[sel_idx]
                with st.spinner("Τρέχω Monte Carlo προσομοίωση & αναλύω όλες τις αγορές..."):
                    _, h_rest = cached_team_recent_results(chosen_m.get("home_id", ""), chosen_m.get("league_slug", ""), limit=6)
                    _, a_rest = cached_team_recent_results(chosen_m.get("away_id", ""), chosen_m.get("league_slug", ""), limit=6)
                    w_info = cached_venue_weather(chosen_m.get("venue", ""), chosen_m.get("league_slug", ""))
                    n_map = {
                        chosen_m["home_name"]: quick_team_news_signal(chosen_m["home_name"], chosen_m["league_slug"]),
                        chosen_m["away_name"]: quick_team_news_signal(chosen_m["away_name"], chosen_m["league_slug"]),
                    }
                    rep = analyze_single_match_deep(
                        chosen_m, standings_map, news_cache=n_map,
                        h_rest=h_rest, a_rest=a_rest, weather_info=w_info
                    )
                render_match_inspector_panel(rep, prefix="match_search")

    else:
        all_teams_today = []
        for m in day_matches:
            all_teams_today.append((m["home_name"], m["league_slug"], m["league_label"], m))
            all_teams_today.append((m["away_name"], m["league_slug"], m["league_label"], m))

        unique_team_names = sorted(list(dict.fromkeys([t[0] for t in all_teams_today])))
        team_input = st.text_input("Αναζήτηση Ομάδας (π.χ. Arsenal, Olympiacos, Real Madrid):", value=unique_team_names[0] if unique_team_names else "Arsenal")

        matching_today = [
            item for item in all_teams_today
            if team_input.strip().lower() in item[0].lower()
        ] if team_input.strip() else []

        target_team = matching_today[0][0] if matching_today else team_input.strip()
        target_slug = matching_today[0][1] if matching_today else "eng.1"
        target_league_lbl = matching_today[0][2] if matching_today else "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League"

        if target_team:
            with st.spinner(f"Αναλύω {target_team} (βαθμολογία, κούραση, έδρα, καιρός & ειδήσεις)..."):
                st_dict = standings_map.get(target_slug, {})
                t_st = _lookup_standing(st_dict, "", target_team)
                t_news = quick_team_news_signal(target_team, target_slug)
                lang_code = "el" if target_slug == "gre.1" else "en"
                articles = cached_google_news(f'"{target_team}" football OR match OR injury', lang_code)

            st.markdown(
                f"""
                <div class="inspector-box">
                    <span style="color:#00F5A0; font-size:0.82rem; font-weight:700;">🛡️ TEAM INSPECTOR DOSSIER</span><br>
                    <span style="font-size:1.35rem; font-weight:800; color:#FFFFFF;">{target_team}</span>
                    <span style="color:#8EA4C0; margin-left:10px;">({target_league_lbl})</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if t_st:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Θέση Βαθμολογίας", f"#{t_st['rank']} / {t_st['total_teams']}")
                c2.metric("Πόντοι (PPG)", f"{t_st['pts']} ({t_st['ppg']:.2f})")
                c3.metric("Γκολ Υπέρ / Αγώνα", f"{t_st['gf_pg']:.2f}")
                c4.metric("Γκολ Κατά / Αγώνα", f"{t_st['ga_pg']:.2f}")

                render_bar("Επιθετικός Δείκτης (GF/Game vs 2.5)", (t_st["gf_pg"] / 2.5) * 100, "bar-fill-green", f"{t_st['gf_pg']:.2f} GF")
                render_bar("Αμυντική Ευπάθεια (GA/Game vs 2.5)", (t_st["ga_pg"] / 2.5) * 100, "bar-fill-red", f"{t_st['ga_pg']:.2f} GA")

            risk_val = min(100, t_news["neg_count"] * 25)
            render_bar("News / Red-Flag Risk Score", risk_val, "bar-fill-amber", f"{risk_val}/100")

            if matching_today:
                st.markdown("#### 📅 Αγώνας Ομάδας στο Κουπόνι")
                for _, _, _, m_obj in matching_today:
                    _, hr = cached_team_recent_results(m_obj.get("home_id", ""), m_obj.get("league_slug", ""), limit=6)
                    _, ar = cached_team_recent_results(m_obj.get("away_id", ""), m_obj.get("league_slug", ""), limit=6)
                    wi = cached_venue_weather(m_obj.get("venue", ""), m_obj.get("league_slug", ""))
                    rep = analyze_single_match_deep(
                        m_obj,
                        standings_map,
                        news_cache={
                            m_obj["home_name"]: quick_team_news_signal(m_obj["home_name"], m_obj["league_slug"]),
                            m_obj["away_name"]: quick_team_news_signal(m_obj["away_name"], m_obj["league_slug"]),
                        },
                        h_rest=hr, a_rest=ar, weather_info=wi
                    )
                    render_match_inspector_panel(rep, prefix="team_match")

            if articles:
                st.markdown("#### 📰 Πρόσφατα Ρεπορτάζ Ομάδας")
                for a in articles[:6]:
                    flag_html = f'<div class="danger-box">🚨 <b>RED FLAGS:</b> {", ".join(a["flags"])}</div>' if a["flags"] else ""
                    st.markdown(
                        f"""
                        <div class="panel-card">
                            <a href="{a['link']}" target="_blank" style="color:#00D9F5; font-weight:700; text-decoration:none;">{a['title']}</a><br>
                            <small style="color:#6E85A3;">🕒 {a['pubDate']}</small>
                            {flag_html}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )


# ==============================================================================
# TAB 3: LIVE RADAR & MATCH TRACKER
# ==============================================================================
with tab3:
    c_top1, c_top2 = st.columns([2, 1])
    with c_top1:
        state_filter = st.selectbox("Φίλτρο Κατάστασης Live:", ["Όλα", "🔴 Μόνο LIVE", "🕒 Επερχόμενα", "✅ Ληγμένα"])
    with c_top2:
        st.write("")
        st.write("")
        if st.button("🔄 Ανανέωση Live Δεδομένων", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    matches = day_matches
    if state_filter == "🔴 Μόνο LIVE":
        matches = [m for m in matches if m["state"] == "in"]
    elif state_filter == "🕒 Επερχόμενα":
        matches = [m for m in matches if m["state"] == "pre"]
    elif state_filter == "✅ Ληγμένα":
        matches = [m for m in matches if m["state"] == "post"]

    live_cnt = sum(1 for m in matches if m["state"] == "in")
    pre_cnt = sum(1 for m in matches if m["state"] == "pre")
    k1, k2, k3 = st.columns(3)
    k1.metric("Σύνολο Αγώνων", len(matches))
    k2.metric("🔴 Αγώνες LIVE", live_cnt)
    k3.metric("🕒 Επερχόμενοι", pre_cnt)

    if not matches:
        st.warning("Δεν βρέθηκαν αγώνες για τις επιλεγμένες λίγκες/ημερομηνία.")
    else:
        for m in matches:
            badge = (
                f'<span class="live-badge">● LIVE {m["clock"]} ({m["detail"]})</span>'
                if m["state"] == "in"
                else (f'<span class="pre-badge">🕒 {m["detail"]}</span>' if m["state"] == "pre" else f'<span class="ft-badge">FT • {m["detail"]}</span>')
            )
            odds_txt = f" | 📊 Line: {m['odds_summary']}" if m["odds_summary"] else ""
            ou_txt = f" | O/U: {m['over_under']}" if m["over_under"] else ""

            st.markdown(
                f"""
                <div class="panel-card">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <span style="color:#8EA4C0; font-size:0.85rem; font-weight:600;">{m['league_label']}{odds_txt}{ou_txt}</span>
                        {badge}
                    </div>
                    <div style="display:flex; justify-content:space-between; align-items:center; font-size:1.15rem; font-weight:700;">
                        <span style="width:42%; text-align:right;">{m['home_name']} <small style="color:#6E85A3;">({m['home_form'] or '-'})</small></span>
                        <span style="width:16%; text-align:center; color:#00F5A0; font-size:1.35rem;">{m['home_score']} - {m['away_score']}</span>
                        <span style="width:42%; text-align:left;"><small style="color:#6E85A3;">({m['away_form'] or '-'})</small> {m['away_name']}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.expander(f"🔎 Deep Live Stats & Pressure Bars: {m['home_name']} vs {m['away_name']}"):
                summary = cached_match_summary(m["league_slug"], m["event_id"])
                h_st, a_st = parse_espn_stats(summary)
                if h_st and a_st:
                    h_press, a_press = calc_live_pressure(h_st), calc_live_pressure(a_st)
                    sc1, sc2 = st.columns(2)
                    with sc1:
                        render_bar(f"🔥 Pressure — {m['home_name']}", h_press, "bar-fill-green", f"{h_press:.0f}/100")
                    with sc2:
                        render_bar(f"🔥 Pressure — {m['away_name']}", a_press, "bar-fill-cyan", f"{a_press:.0f}/100")

                    stats_df = pd.DataFrame(
                        {
                            m["home_name"]: [
                                f"{h_st.get('possessionPct', 0):.0f}%", int(h_st.get("totalShots", 0)),
                                int(h_st.get("shotsOnTarget", 0)), int(h_st.get("wonCorners", 0)),
                                int(h_st.get("foulsCommitted", 0)), int(h_st.get("yellowCards", 0)), int(h_st.get("redCards", 0)),
                            ],
                            "Στατιστικό": ["Κατοχή %", "Σύνολο Σουτ", "Σουτ εντός Εστίας", "Κόρνερ", "Φάουλ", "Κίτρινες Κάρτες", "Κόκκινες Κάρτες"],
                            m["away_name"]: [
                                f"{a_st.get('possessionPct', 0):.0f}%", int(a_st.get("totalShots", 0)),
                                int(a_st.get("shotsOnTarget", 0)), int(a_st.get("wonCorners", 0)),
                                int(a_st.get("foulsCommitted", 0)), int(a_st.get("yellowCards", 0)), int(a_st.get("redCards", 0)),
                            ],
                        }
                    )
                    st.dataframe(stats_df, use_container_width=True, hide_index=True)

                    total_goals_now = int(m["home_score"]) + int(m["away_score"])
                    total_sot = h_st.get("shotsOnTarget", 0) + a_st.get("shotsOnTarget", 0)
                    if m["state"] == "in":
                        if total_goals_now == 0 and total_sot >= 7:
                            st.markdown('<div class="alert-box">⚡ <b>LIVE GOAL PRESSURE ALERT:</b> Σκορ 0-0 με 7+ σουτ εντός εστίας! Ισχυρό momentum για Over 0.5 / Late Goal.</div>', unsafe_allow_html=True)
                        if max(h_press, a_press) >= 65 and abs(h_press - a_press) >= 30:
                            dom = m["home_name"] if h_press > a_press else m["away_name"]
                            st.markdown(f'<div class="alert-box">🔥 <b>DOMINANCE ALERT:</b> Η <b>{dom}</b> πιέζει ασφυκτικά ({max(h_press, a_press):.0f} vs {min(h_press, a_press):.0f}). Έλεγξε Next Goal / Κόρνερ!</div>', unsafe_allow_html=True)
                        if h_st.get("redCards", 0) > 0 or a_st.get("redCards", 0) > 0:
                            st.markdown('<div class="danger-box">🟥 <b>RED CARD ALERT:</b> Υπάρχει αποβολή στον αγώνα! Μεγάλη μετατόπιση πιθανοτήτων.</div>', unsafe_allow_html=True)
                else:
                    st.info("Τα αναλυτικά live στατιστικά ενεργοποιούνται μόλις ξεκινήσει ο αγώνας (όπου υπάρχει ESPN live feed).")


# ==============================================================================
# TAB 4: SUSPICIOUS / RIGGED ANOMALIES, SUREBETS & SMART MONEY
# ==============================================================================
with tab4:
    st.subheader("🚨 Ύποπτες Μεταβολές / Ανωμαλίες Αγοράς, Surebets & Pinnacle Smart Money")
    st.caption("Εντοπίζει έντονες αποκλίσεις αποδόσεων μεταξύ books, πτώσεις αποδόσεων (steam), +EV έναντι Pinnacle και καθαρά Surebets (<100% γκανιότα).")

    col_s1, col_s2 = st.columns([2, 1])
    with col_s1:
        odds_sport_label = st.selectbox("Πρωτάθλημα για Live Odds Scan:", list(ODDS_API_SPORTS.keys()))
    with col_s2:
        st.write("")
        st.write("")
        run_scan = st.button("🚀 Σκάναρε Αγορά Τώρα", use_container_width=True, type="primary")

    if run_scan:
        if not odds_api_key:
            st.warning("Βάλε το δωρεάν **The Odds API Key** στο αριστερό sidebar (0€, εγγραφή σε 10'' στο `the-odds-api.com` χωρίς κάρτα) για να συγκρίνει δεκάδες bookmakers!")
        else:
            with st.spinner("Σκανάρω bookmakers για ύποπτες αποκλίσεις, Surebets, Pinnacle +EV & Steam..."):
                events, err, rem = fetch_odds_api(odds_api_key, ODDS_API_SPORTS[odds_sport_label])
                if err:
                    st.error(err)
                else:
                    st.success(f"✅ Σκαναρίστηκαν **{len(events)}** αγώνες! (Υπόλοιπο δωρεάν requests μήνα: `{rem}`)")
                    df_arb, df_ev, df_steam, df_susp = analyze_odds_events(events, stake_total=surebet_stake)

                    st.markdown("### 🚨 1. RADAR ΎΠΟΠΤΩΝ ΑΠΟΚΛΙΣΕΩΝ & ΜΕΓΑΛΩΝ SPREADS")
                    if not df_susp.empty:
                        st.dataframe(df_susp, use_container_width=True, hide_index=True)
                    else:
                        st.info("Δεν εντοπίστηκαν μεγάλες αποκλίσεις (>=12%) μεταξύ bookmakers αυτή τη στιγμή.")

                    st.markdown("### 💎 2. SUREBETS (Arbitrage — Μαθηματικά Σίγουρο Κέρδος)")
                    if not df_arb.empty:
                        for _, r in df_arb.iterrows():
                            st.markdown(
                                f"""
                                <div class="arb-card">
                                    <b>💎 {r['Match']}</b> ({r['Market']}) — <span style="color:#00F5A0; font-size:1.1rem;"><b>+{r['Profit %']}% (+€{r['Guaranteed €']} ΣΙΓΟΥΡΑ)</b></span><br>
                                    <span style="color:#CFE6F5;">{r['Execution Plan']}</span>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                    else:
                        st.info("Δεν βρέθηκε καθαρό Surebet (<100% γκανιότα) αυτή τη στιγμή στη συγκεκριμένη λίγκα.")

                    st.markdown("### 🦈 3. SMART MONEY: Pinnacle (Sharp) vs Soft Bookmakers (+EV)")
                    if not df_ev.empty:
                        st.dataframe(df_ev, use_container_width=True, hide_index=True)
                    else:
                        st.info("Δεν εντοπίστηκαν +EV αποκλίσεις >= 2% έναντι της Pinnacle αυτή τη στιγμή.")

                    st.markdown("### 📉 4. DROPPING ODDS / STEAM RADAR (ΑΠΟ SNAPSHOTS)")
                    if not df_steam.empty:
                        st.dataframe(df_steam, use_container_width=True, hide_index=True)
                    else:
                        st.caption("ℹ️ Αποθηκεύτηκε το 1ο snapshot αποδόσεων! Πάτα ξανά «Σκάναρε Αγορά Τώρα» σε 5–15 λεπτά για να δεις ποιες αποδόσεις πέφτουν.")

    st.divider()
    st.subheader("🧮 Universal Surebet & Live Cash-Out / Hedge Calculator (Πάντα 100% Δωρεάν)")
    calc_mode = st.radio(
        "Επίλεξε Εργαλείο:",
        ["2-Way Surebet (π.χ. Over / Under)", "3-Way Surebet (1 / X / 2)", "🔒 Live Hedge / Lock Guaranteed Profit"],
        horizontal=True,
    )

    if calc_mode == "2-Way Surebet (π.χ. Over / Under)":
        c1, c2, c3 = st.columns(3)
        o1 = c1.number_input("Απόδοση Σημείου Α (Book 1)", min_value=1.01, value=2.12, step=0.01)
        o2 = c2.number_input("Απόδοση Σημείου Β (Book 2)", min_value=1.01, value=2.08, step=0.01)
        tot = c3.number_input("Συνολικό Ποντάρισμα (€)", min_value=10.0, value=100.0, step=10.0)
        inv = (1.0 / o1) + (1.0 / o2)
        s1, s2 = (tot / o1) / inv, (tot / o2) / inv
        ret = s1 * o1
        profit = ret - tot
        roi = (profit / tot) * 100.0
        if inv < 1.0:
            st.success(f"💎 **SUREBET! Σίγουρο Κέρδος: +€{profit:.2f} (+{roi:.2f}%)** — Βάλε **€{s1:.2f}** στο {o1:.2f} & **€{s2:.2f}** στο {o2:.2f}. Επιστροφή ό,τι κι αν γίνει: **€{ret:.2f}**.")
        else:
            st.error(f"❌ Όχι Surebet (Γκανιότα: {(inv-1)*100:.2f}%). Αποτέλεσμα: €{profit:.2f} ({roi:.2f}%).")

    elif calc_mode == "3-Way Surebet (1 / X / 2)":
        c1, c2, c3, c4 = st.columns(4)
        o1 = c1.number_input("Άσος (1)", min_value=1.01, value=2.45, step=0.01)
        ox = c2.number_input("Ισοπαλία (X)", min_value=1.01, value=3.80, step=0.01)
        o2 = c3.number_input("Διπλό (2)", min_value=1.01, value=3.40, step=0.01)
        tot = c4.number_input("Συνολικό Κεφάλαιο (€)", min_value=10.0, value=100.0, step=10.0)
        inv = (1.0 / o1) + (1.0 / ox) + (1.0 / o2)
        s1, sx, s2 = (tot / o1) / inv, (tot / ox) / inv, (tot / o2) / inv
        ret = s1 * o1
        profit = ret - tot
        roi = (profit / tot) * 100.0
        if inv < 1.0:
            st.success(f"💎 **3-WAY SUREBET! Σίγουρο Κέρδος: +€{profit:.2f} (+{roi:.2f}%)** — **1:** €{s1:.2f} | **X:** €{sx:.2f} | **2:** €{s2:.2f} → Επιστροφή: **€{ret:.2f}**.")
        else:
            st.error(f"❌ Όχι Surebet (Σύνολο αγοράς: {inv*100:.2f}%). Θέλει < 100% για σίγουρο κέρδος.")

    else:
        c1, c2, c3 = st.columns(3)
        orig_stake = c1.number_input("Αρχικό σου Ποντάρισμα (€)", min_value=1.0, value=50.0, step=5.0)
        orig_odd = c2.number_input("Αρχική σου Απόδοση", min_value=1.05, value=2.80, step=0.05)
        hedge_odd = c3.number_input("Τωρινή Live Απόδοση Αντίθετου", min_value=1.05, value=2.30, step=0.05)
        potential_win = orig_stake * orig_odd
        hedge_stake = potential_win / hedge_odd
        locked_profit = potential_win - orig_stake - hedge_stake
        if locked_profit > 0:
            st.success(f"🔒 **LOCKED PROFIT!** Πόνταρε **€{hedge_stake:.2f}** στο αντίθετο (@ {hedge_odd:.2f}) → Κλειδώνεις **+€{locked_profit:.2f} ΚΑΘΑΡΟ ΣΙΓΟΥΡΟ ΚΕΡΔΟΣ** ανεξαρτήτως τελικού σκορ!")
        else:
            st.warning(f"Με αυτές τις αποδόσεις το hedge βγάζει €{locked_profit:.2f}. Περίμενε να ανέβει η απόδοση του αντίθετου.")


# ==============================================================================
# TAB 5: POINT-IN-TIME BACKTESTER (MONTE CARLO + SUSPICIOUS/STEAM + SUREBETS)
# ==============================================================================
with tab5:
    st.subheader("📊 Point-in-Time Monte Carlo & Suspicious/Steam Backtester")
    st.caption("Κάθε πρόβλεψη στον αγώνα `t` τρέχει Monte Carlo **αυστηρά** με δεδομένα πριν την ημερομηνία `t` (zero look-ahead bias) και συγκρίνεται με τις πραγματικές τότε αποδόσεις.")

    b1, b2, b3, b4 = st.columns(4)
    bt_league_lbl = b1.selectbox("Πρωτάθλημα Backtest", list(FD_LEAGUES.keys()))
    bt_season = b2.selectbox("Σεζόν", ["2627", "2526", "2425", "2324", "2223"], index=1)
    bt_strategy = b3.selectbox("Στρατηγική", ["Quant Value (Poisson+DC)", "Smart Money Steam (Dropping Odds)", "Hybrid: Quant + Smart Money"])
    bt_market = b4.selectbox("Αγορά", ["1X2", "Over/Under 2.5"])

    p1, p2, p3, p4, p5 = st.columns(5)
    min_edge_pct = p1.slider("Ελάχιστο Edge (%)", 1, 20, 5)
    min_steam_pct = p2.slider("Ελάχιστη Πτώση Pinnacle (%)", 2, 20, 6)
    bt_odds_src = p3.selectbox("Πηγή Αποδόσεων", ["Market Max", "Bet365", "Pinnacle Opening"])
    bt_sizing = p4.selectbox("Διαχείριση Κεφαλαίου", ["Quarter Kelly", "Flat 2%"])
    bt_bankroll = p5.number_input("Αρχικό Κεφάλαιο (€)", min_value=100.0, value=1000.0, step=100.0)

    if st.button("⚡ Τρέξε Point-in-Time Backtest", type="primary", use_container_width=True):
        with st.spinner("Κατεβάζω ιστορικές αποδόσεις & τρέχω χρονολογική προσομοίωση..."):
            df_hist = cached_fd_csv(bt_season, FD_LEAGUES[bt_league_lbl])
            if df_hist is None or df_hist.empty:
                st.error(f"Δεν υπάρχει διαθέσιμο dataset ακόμα για {bt_league_lbl} σεζόν {bt_season}. Δοκίμασε την προηγούμενη σεζόν (π.χ. 2526 ή 2425).")
            else:
                trades_df, eq_df, max_dd = run_point_in_time_backtest(
                    df_hist,
                    strategy_mode=bt_strategy, market=bt_market,
                    min_edge=min_edge_pct / 100.0, min_steam_drop=min_steam_pct / 100.0,
                    initial_bankroll=bt_bankroll, sizing_mode=bt_sizing, odds_source=bt_odds_src,
                )
                if trades_df.empty:
                    st.warning("Δεν βρέθηκαν στοιχήματα με αυτά τα φίλτρα. Χαμήλωσε λίγο το Min Edge ή το Min Steam Drop.")
                else:
                    total_bets = len(trades_df)
                    wins = (trades_df["Result"] == "✅ WIN").sum()
                    win_rate = (wins / total_bets) * 100.0
                    total_staked = trades_df["Stake €"].sum()
                    net_pnl = trades_df["PnL €"].sum()
                    roi = (net_pnl / total_staked) * 100.0 if total_staked > 0 else 0.0
                    final_bank = trades_df["Bankroll €"].iloc[-1]

                    m1, m2, m3, m4, m5 = st.columns(5)
                    m1.metric("Σύνολο Bets", total_bets)
                    m2.metric("Win Rate", f"{win_rate:.1f}%")
                    m3.metric("Καθαρό Κέρδος", f"€{net_pnl:+.2f}")
                    m4.metric("Yield / ROI", f"{roi:+.2f}%")
                    m5.metric("Max Drawdown", f"-{max_dd*100:.1f}%")

                    fig = go.Figure()
                    fig.add_trace(
                        go.Scatter(
                            x=eq_df["Date"], y=eq_df["Bankroll"], mode="lines", name="Bankroll €",
                            line=dict(color="#00F5A0" if net_pnl >= 0 else "#FF4D6D", width=2.5),
                            fill="tozeroy",
                            fillcolor="rgba(0,245,160,0.08)" if net_pnl >= 0 else "rgba(255,77,109,0.08)",
                        )
                    )
                    fig.add_hline(y=bt_bankroll, line_dash="dash", line_color="#6E85A3")
                    fig.update_layout(
                        template="plotly_dark", paper_bgcolor="#070B12", plot_bgcolor="#0D1522",
                        title=f"Equity Curve — {bt_league_lbl} ({bt_season}) | Final: €{final_bank:.2f}",
                        height=380, margin=dict(l=20, r=20, t=45, b=20),
                    )
                    st.plotly_chart(fig, use_container_width=True)

                    with st.expander("📋 Αναλυτικό Trade Log (Κάθε Αγώνας με τις Τότε Αποδόσεις)", expanded=True):
                        st.dataframe(trades_df, use_container_width=True, hide_index=True)

                st.divider()
                st.markdown(f"### 🚨 Ιστορικό Backtest Ύποπτων Κινήσεων / Steam — {bt_league_lbl} ({bt_season})")
                susp_df, susp_roi = backtest_suspicious_anomalies(df_hist, min_steam_pct=float(min_steam_pct))
                if not susp_df.empty:
                    hit_cnt = (susp_df["Result"] == "✅ HIT").sum()
                    st.info(f"Βρέθηκαν **{len(susp_df)}** έντονες μεταβολές/ανωμαλίες αποδόσεων | Hit Rate: **{(hit_cnt/len(susp_df))*100:.1f}%** | ROI: **{susp_roi:+.2f}%**")
                    st.dataframe(susp_df, use_container_width=True, hide_index=True)
                else:
                    st.info("Δεν καταγράφηκαν ιστορικές μεταβολές Pinnacle Open->Close πάνω από το όριο σε αυτό το CSV.")

                st.divider()
                st.markdown(f"### 💎 Ιστορικό Audit Surebets — {bt_league_lbl} ({bt_season})")
                arbs_hist = scan_historical_surebets(df_hist)
                if not arbs_hist.empty:
                    st.success(f"Βρέθηκαν **{len(arbs_hist)}** πραγματικά Surebets στις μέγιστες αποδόσεις της αγοράς σε αυτή τη σεζόν!")
                    st.dataframe(arbs_hist, use_container_width=True, hide_index=True)
                else:
                    st.info("Δεν καταγράφηκαν Surebets στις τελικές Market Max αποδόσεις αυτού του CSV.")


# ==============================================================================
# TAB 6: LATEST NEWS & EXOGENOUS RISK SCANNER
# ==============================================================================
with tab6:
    st.subheader("📰 Ειδήσεις Τελευταίας Στιγμής, Απουσίες & Εξωαγωνιστικοί Παράγοντες")
    st.caption("Σκανάρει Google News RSS σε πραγματικό χρόνο για τραυματισμούς, αποστολές, αλλαγές προπονητών, απλήρωτους παίκτες, διοικητικές εντάσεις & ύποπτα ρεπορτάζ.")

    n1, n2, n3 = st.columns([2, 1, 1])
    team_query = n1.text_input("Ομάδα ή Αγώνας (π.χ. Olympiacos, PAOK, Arsenal, Real Madrid)", value="Olympiacos")
    news_lang = n2.selectbox("Γλώσσα Ειδήσεων", ["Ελληνικά (GR)", "English (Global)"])
    focus_mode = n3.selectbox("Φίλτρο", ["Όλα + Red Flags", "Τραυματισμοί / Ενδεκάδες", "Διοίκηση / Κρίση / Παράγοντες"])

    if st.button("🔎 Σκάναρε Ειδήσεις & Παράγοντες", type="primary"):
        lang_code = "el" if "Ελληνικά" in news_lang else "en"
        if focus_mode == "Τραυματισμοί / Ενδεκάδες":
            extra = " τραυματισμός OR απουσίες OR αποστολή" if lang_code == "el" else " injury OR lineup OR suspended"
        elif focus_mode == "Διοίκηση / Κρίση / Παράγοντες":
            extra = " πρόεδρος OR κρίση OR απλήρωτοι OR παραίτηση OR διαιτησία" if lang_code == "el" else " crisis OR sacked OR president OR unpaid OR investigation"
        else:
            extra = ""

        with st.spinner("Σκανάρω τα τελευταία ρεπορτάζ..."):
            articles = cached_google_news(team_query + extra, lang=lang_code)

        if not articles:
            st.warning("Δεν βρέθηκαν πρόσφατα άρθρα. Δοκίμασε άλλο όνομα ομάδας.")
        else:
            flagged_count = sum(1 for a in articles if a["flags"])
            risk_score = min(100, flagged_count * 18)
            r1, r2 = st.columns(2)
            r1.metric("Άρθρα που Ελέγχθηκαν", len(articles))
            r2.metric("⚠️ Exogenous Risk / Red-Flag Score", f"{risk_score} / 100")
            render_bar("Risk / Red-Flag Meter", risk_score, "bar-fill-red" if risk_score >= 50 else "bar-fill-amber", f"{risk_score}/100")

            for a in articles:
                flag_html = (
                    f'<div class="danger-box">🚨 <b>RED FLAGS:</b> {", ".join(a["flags"])}</div>'
                    if a["flags"] else ""
                )
                st.markdown(
                    f"""
                    <div class="panel-card">
                        <a href="{a['link']}" target="_blank" style="color:#00D9F5; font-size:1rem; font-weight:700; text-decoration:none;">{a['title']}</a><br>
                        <small style="color:#6E85A3;">🕒 {a['pubDate']}</small>
                        {flag_html}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
