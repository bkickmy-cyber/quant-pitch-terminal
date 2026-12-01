import streamlit as st
import pandas as pd
import numpy as np
import requests
import re
import math
import json
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from scipy.stats import poisson
import plotly.graph_objects as go

# ==============================================================================
# PAGE CONFIG & CLEAN DARK TRADING TERMINAL STYLING
# ==============================================================================
st.set_page_config(
    page_title="QUANT PITCH SNIPER // 1.40–1.95 Doubles Trading • Exponential Compounding • Backtest",
    page_icon="🎯",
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
    .terminal-title { font-size: 1.65rem; font-weight: 800; letter-spacing: 0.4px; color: #FFFFFF; margin: 0; }
    .terminal-sub { color: #94AAC6; font-size: 0.9rem; margin-top: 4px; }

    .double-box {
        background: linear-gradient(135deg, #091E26 0%, #0A1525 100%);
        border: 1.5px solid #00D9F5;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 16px;
    }
    .double-box-won {
        background: linear-gradient(135deg, #07261C 0%, #0A1525 100%);
        border: 1.5px solid #00F5A0;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 16px;
    }
    .double-box-lost {
        background: linear-gradient(135deg, #260B14 0%, #140C18 100%);
        border: 1.5px solid #FF4D6D;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 16px;
    }
    .odd-pill {
        display: inline-block; background: rgba(0, 245, 160, 0.14); color: #00F5A0;
        border: 1px solid #00F5A0; border-radius: 8px; padding: 3px 10px; font-weight: 800; font-size: 0.92rem;
    }
    .odd-pill-lost {
        display: inline-block; background: rgba(255, 77, 109, 0.18); color: #FF4D6D;
        border: 1px solid #FF4D6D; border-radius: 8px; padding: 3px 10px; font-weight: 800; font-size: 0.92rem;
    }
    .fair-pill {
        display: inline-block; background: rgba(0, 217, 245, 0.12); color: #67E8F9;
        border: 1px solid #0891B2; border-radius: 8px; padding: 3px 10px; font-weight: 700; font-size: 0.85rem;
    }
    .pick-won { color: #00F5A0; font-weight: 800; font-size: 1.02rem; }
    .pick-lost { color: #FF4D6D; font-weight: 800; font-size: 1.02rem; }
    .pick-pending { color: #00D9F5; font-weight: 800; font-size: 1.02rem; }
    div[data-testid="metric-container"] {
        background-color: #0D1522; border: 1px solid #1B2A41; border-radius: 10px; padding: 12px 16px;
    }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; flex-wrap: wrap; }
    .stTabs [data-baseweb="tab"] {
        background-color: #0D1522; border: 1px solid #1C2940; border-radius: 8px;
        padding: 8px 18px; color: #9CB0C9; font-weight: 700;
    }
    .stTabs [aria-selected="true"] {
        background-color: #112A33 !important; border-color: #00F5A0 !important; color: #00F5A0 !important;
    }
</style>
""",
    unsafe_allow_html=True,
)

# ==============================================================================
# LEAGUES & CONSTANTS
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

FD_SEASONS = ["2627", "2526", "2425", "2324", "2223", "2122", "2021"]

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
    "🇳🇱 Eredivisie": "soccer_netherlands_eredivisie",
    "🇵🇹 Primeira Liga": "soccer_portugal_primeira_liga",
    "🇹🇷 Super Lig": "soccer_turkey_super_league",
}

PICK_LABELS_GR = {
    "H": "1 (Νίκη Γηπεδούχου)",
    "D": "X (Ισοπαλία)",
    "A": "2 (Νίκη Φιλοξενούμενου)",
    "1X": "1X (Διπλή Ευκαιρία)",
    "X2": "X2 (Διπλή Ευκαιρία)",
    "O15": "Over 1.5 Γκολ",
    "O25": "Over 2.5 Γκολ",
    "U25": "Under 2.5 Γκολ",
    "U35": "Under 3.5 Γκολ",
}


def smart_round_stake(raw_amount):
    """Clean, natural human stakes (no bot-like decimals like 21.23€)."""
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


# ==============================================================================
# DATA FEEDS: ESPN SCOREBOARD & STANDINGS, FOOTBALL-DATA CSV, THE ODDS API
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
            espn_ml = _parse_espn_moneyline(odds_obj)

            matches.append(
                {
                    "event_id": str(ev.get("id", "")),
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
    order = {"pre": 0, "in": 1, "post": 2}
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
            rec = {
                "team": t_name,
                "rank": rank,
                "total_teams": total_teams,
                "gp": max(gp, 1.0),
                "gf_pg": gf / gp if gp > 0 else 1.35,
                "ga_pg": ga / gp if gp > 0 else 1.35,
                "pts": int(pts),
                "ppg": pts / gp if gp > 0 else 1.35,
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


def load_fd_csv(season_code, league_code):
    url = f"https://www.football-data.co.uk/mmz4281/{season_code}/{league_code}.csv"
    try:
        df = pd.read_csv(url)
        if df.empty or "HomeTeam" not in df.columns:
            return None
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR"]).copy()
        df["DateParsed"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
        df = df.dropna(subset=["DateParsed"]).sort_values("DateParsed").reset_index(drop=True)
        df["SeasonCode"] = season_code
        df["LeagueCode"] = league_code
        return df
    except Exception:
        return None


def load_fd_multi_season(seasons_tuple, league_code):
    frames = []
    # Sort chronologically oldest -> newest
    for sc in sorted(list(seasons_tuple)):
        d = cached_fd_csv(sc, league_code)
        if d is not None and not d.empty:
            frames.append(d)
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True)
    out = out.sort_values("DateParsed").reset_index(drop=True)
    return out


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
            return None, f"API Error {r.status_code}: {r.text[:160]}", remaining
        return r.json(), None, remaining
    except Exception as e:
        return None, str(e), "?"


@st.cache_data(ttl=60, show_spinner=False)
def cached_espn_matches(selected_labels_tuple, date_str):
    return fetch_all_espn_matches(list(selected_labels_tuple), date_str=date_str)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_standings(slugs_tuple):
    return fetch_multiple_standings(list(slugs_tuple))


@st.cache_data(ttl=3600, show_spinner=False)
def cached_fd_csv(season_code, league_code):
    return load_fd_csv(season_code, league_code)


# ==============================================================================
# CORE QUANT ENGINE: DIXON-COLES + ELO + ZERO LOOK-AHEAD SCRUBBER
# ==============================================================================
def dixon_coles_probs(lam_h, lam_a, rho=-0.08, max_g=8):
    lam_h = float(np.clip(lam_h, 0.20, 4.50))
    lam_a = float(np.clip(lam_a, 0.20, 4.50))
    h_pmf = poisson.pmf(np.arange(max_g + 1), lam_h)
    a_pmf = poisson.pmf(np.arange(max_g + 1), lam_a)
    mat = np.outer(h_pmf, a_pmf)
    mat[0, 0] *= max(0.01, 1.0 - (lam_h * lam_a * rho))
    mat[0, 1] *= max(0.01, 1.0 + (lam_h * rho))
    mat[1, 0] *= max(0.01, 1.0 + (lam_a * rho))
    mat[1, 1] *= max(0.01, 1.0 - rho)
    mat = mat / mat.sum()

    p_h = float(np.tril(mat, -1).sum())
    p_d = float(np.trace(mat))
    p_a = float(np.triu(mat, 1).sum())

    idx_h, idx_a = np.indices(mat.shape)
    tot = idx_h + idx_a
    p_o15 = float(mat[tot >= 2].sum())
    p_o25 = float(mat[tot >= 3].sum())
    p_u25 = float(mat[tot <= 2].sum())
    p_u35 = float(mat[tot <= 3].sum())

    return {
        "H": p_h, "D": p_d, "A": p_a,
        "1X": p_h + p_d, "X2": p_a + p_d,
        "O15": p_o15, "O25": p_o25, "U25": p_u25, "U35": p_u35,
        "lam_h": round(lam_h, 2), "lam_a": round(lam_a, 2),
    }


def form_score(form_str):
    if not form_str or not isinstance(form_str, str):
        return 0.5
    chars = [c.upper() for c in form_str if c.upper() in ("W", "D", "L")]
    if not chars:
        return 0.5
    w = np.linspace(0.7, 1.3, len(chars))
    pts = np.array([1.0 if c == "W" else (0.35 if c == "D" else 0.0) for c in chars])
    return float(np.sum(pts * w) / np.sum(w))


def strip_postmatch_leakage(m, h_st, a_st):
    """Strict 0% look-ahead scrubber for already finished ESPN matches."""
    hf = str(m.get("home_form", "") or "")
    af = str(m.get("away_form", "") or "")
    if str(m.get("state", "pre")).lower() != "post":
        return h_st, a_st, hf, af, False

    try:
        hs = int(str(m.get("home_score", "0")).strip())
        as_ = int(str(m.get("away_score", "0")).strip())
    except Exception:
        return h_st, a_st, hf, af, False

    def _rewind_st(st_obj, gf_m, ga_m):
        if not st_obj or not isinstance(st_obj, dict):
            return st_obj
        cp = dict(st_obj)
        old_gp = float(cp.get("gp", 1.0))
        if old_gp > 1.0:
            new_gp = old_gp - 1.0
            tot_gf = max(0.0, float(cp.get("gf_pg", 1.35)) * old_gp - float(gf_m))
            tot_ga = max(0.0, float(cp.get("ga_pg", 1.35)) * old_gp - float(ga_m))
            pts_m = 3 if gf_m > ga_m else (1 if gf_m == ga_m else 0)
            new_pts = max(0, int(cp.get("pts", 0)) - pts_m)
            cp["gp"] = new_gp
            cp["gf_pg"] = tot_gf / new_gp
            cp["ga_pg"] = tot_ga / new_gp
            cp["pts"] = new_pts
            cp["ppg"] = new_pts / new_gp
        return cp

    def _rewind_form(f_str, exp_char):
        clean = [c.upper() for c in f_str if c.upper() in ("W", "D", "L")]
        if not clean:
            return ""
        if clean[-1] == exp_char:
            clean = clean[:-1]
        elif clean[0] == exp_char:
            clean = clean[1:]
        else:
            clean = clean[:-1]
        return "".join(clean)

    h_exp = "W" if hs > as_ else ("D" if hs == as_ else "L")
    a_exp = "W" if as_ > hs else ("D" if hs == as_ else "L")
    return _rewind_st(h_st, hs, as_), _rewind_st(a_st, as_, hs), _rewind_form(hf, h_exp), _rewind_form(af, a_exp), True


def _lookup_standing(st_dict, team_id, team_name):
    if not st_dict:
        return None
    if team_id and team_id in st_dict:
        return st_dict[team_id]
    low = team_name.lower()
    if low in st_dict:
        return st_dict[low]
    for k, v in st_dict.items():
        if isinstance(k, str) and (low in k or k in low) and len(k) > 3:
            return v
    return None


def evaluate_pick_outcome(pick_code, state, score_str):
    """Strict outcome grader — never defaults unknown markets to won."""
    st_low = str(state or "pre").lower()
    m_sc = re.match(r"^\s*(\d+)\s*[-–]\s*(\d+)\s*$", str(score_str or "").strip())
    if not m_sc or st_low != "post":
        return "pending"
    hs, as_ = int(m_sc.group(1)), int(m_sc.group(2))
    tot = hs + as_
    if pick_code == "H":
        return "won" if hs > as_ else "lost"
    if pick_code == "D":
        return "won" if hs == as_ else "lost"
    if pick_code == "A":
        return "won" if as_ > hs else "lost"
    if pick_code == "1X":
        return "won" if hs >= as_ else "lost"
    if pick_code == "X2":
        return "won" if as_ >= hs else "lost"
    if pick_code == "O15":
        return "won" if tot >= 2 else "lost"
    if pick_code == "O25":
        return "won" if tot >= 3 else "lost"
    if pick_code == "U25":
        return "won" if tot <= 2 else "lost"
    if pick_code == "U35":
        return "won" if tot <= 3 else "lost"
    return "pending"


def derive_double_chance_odd(odd_a, odd_b, vig=0.95):
    if not odd_a or not odd_b or odd_a <= 1.01 or odd_b <= 1.01:
        return None
    imp = (1.0 / odd_a) + (1.0 / odd_b)
    if imp >= 0.99:
        return 1.05
    return round(max(1.06, (1.0 / imp) * vig), 2)


# ==============================================================================
# 1. TRADING DOUBLES (1.40 - 1.95) & EXPONENTIAL COMPOUNDING ENGINE
# ==============================================================================
def build_trading_doubles_slate(matches, standings_map, min_leg_prob=74.0, min_dbl_odd=1.40, max_dbl_odd=1.95, max_doubles=2):
    legs = []
    for m in matches:
        st_dict = standings_map.get(m["league_slug"], {})
        h_raw = _lookup_standing(st_dict, m.get("home_id"), m["home_name"])
        a_raw = _lookup_standing(st_dict, m.get("away_id"), m["away_name"])
        h_st, a_st, hf_pre, af_pre, scrubbed = strip_postmatch_leakage(m, h_raw, a_raw)

        if not h_st or not a_st or h_st["gp"] < 5 or a_st["gp"] < 5:
            continue

        avg_h, avg_a = 1.48, 1.18
        k = 3.0
        h_gf = (h_st["gf_pg"] * h_st["gp"] + k * avg_h) / (h_st["gp"] + k)
        h_ga = (h_st["ga_pg"] * h_st["gp"] + k * avg_a) / (h_st["gp"] + k)
        a_gf = (a_st["gf_pg"] * a_st["gp"] + k * avg_a) / (a_st["gp"] + k)
        a_ga = (a_st["ga_pg"] * a_st["gp"] + k * avg_h) / (a_st["gp"] + k)

        ppg_gap = h_st["ppg"] - a_st["ppg"]
        elo_adj_h = 1.0 + np.clip(ppg_gap * 0.10, -0.18, 0.22)
        elo_adj_a = 1.0 - np.clip(ppg_gap * 0.10, -0.18, 0.22)

        lam_h = ((h_gf / avg_h) * (a_ga / avg_h) * avg_h) * 1.07 * elo_adj_h
        lam_a = ((a_gf / avg_a) * (h_ga / avg_a) * avg_a) * 0.94 * elo_adj_a

        hf_s, af_s = form_score(hf_pre), form_score(af_pre)
        lam_h *= 1.0 + (hf_s - 0.5) * 0.16
        lam_a *= 1.0 + (af_s - 0.5) * 0.16

        probs = dixon_coles_probs(lam_h, lam_a)
        espn_ml = m.get("espn_ml", {})

        best_leg = None
        for code in ["1X", "X2", "O15", "U35"]:
            p = probs[code]
            p_pct = round(p * 100.0, 1)
            if p_pct < min_leg_prob:
                continue

            if code == "1X" and "H" in espn_ml and "D" in espn_ml:
                odd = derive_double_chance_odd(espn_ml["H"], espn_ml["D"], vig=0.95)
                odd_src = "Live Derived"
            elif code == "X2" and "A" in espn_ml and "D" in espn_ml:
                odd = derive_double_chance_odd(espn_ml["A"], espn_ml["D"], vig=0.95)
                odd_src = "Live Derived"
            else:
                odd = round(max(1.12, (1.0 / min(0.92, p)) * 0.94), 2)
                odd_src = "Model Est."

            if not odd or odd < 1.12 or odd > 1.55:
                continue
            if code == "1X" and "H" in espn_ml and espn_ml["H"] > 2.35:
                continue
            if code == "X2" and "A" in espn_ml and espn_ml["A"] > 2.35:
                continue

            score_str = f"{m['home_score']}-{m['away_score']}" if m["state"] in ("in", "post") else m["detail"]
            status = evaluate_pick_outcome(code, m["state"], score_str)

            row = {
                "event_id": m["event_id"],
                "league": m["league_label"],
                "match": f"{m['home_name']} vs {m['away_name']}",
                "state": m["state"],
                "score": score_str,
                "pick_code": code,
                "pick_label": PICK_LABELS_GR[code],
                "odd": odd,
                "odd_src": odd_src,
                "prob_pct": p_pct,
                "xg": f"{probs['lam_h']:.2f} - {probs['lam_a']:.2f}",
                "ppg_diff": f"{h_st['ppg']:.2f} vs {a_st['ppg']:.2f}",
                "rank_pair": f"#{h_st['rank']} vs #{a_st['rank']}",
                "status": status,
                "scrubbed": scrubbed,
            }
            if best_leg is None or row["prob_pct"] > best_leg["prob_pct"]:
                best_leg = row

        if best_leg:
            legs.append(best_leg)

    legs.sort(key=lambda x: (x["prob_pct"], x["odd"]), reverse=True)

    doubles = []
    used_ids = set()
    for i in range(len(legs)):
        if legs[i]["event_id"] in used_ids:
            continue
        best_partner_j = None
        best_pair_score = -1.0
        for j in range(i + 1, len(legs)):
            if legs[j]["event_id"] in used_ids:
                continue
            comb_odd = round(legs[i]["odd"] * legs[j]["odd"], 2)
            if min_dbl_odd <= comb_odd <= max_dbl_odd:
                comb_prob = (legs[i]["prob_pct"] / 100.0) * (legs[j]["prob_pct"] / 100.0)
                if comb_prob > best_pair_score:
                    best_pair_score = comb_prob
                    best_partner_j = j
        if best_partner_j is not None:
            l1, l2 = legs[i], legs[best_partner_j]
            used_ids.add(l1["event_id"])
            used_ids.add(l2["event_id"])
            comb_odd = round(l1["odd"] * l2["odd"], 2)
            comb_prob = round((l1["prob_pct"] / 100.0) * (l2["prob_pct"] / 100.0) * 100.0, 1)
            if l1["status"] == "lost" or l2["status"] == "lost":
                dbl_status = "lost"
            elif l1["status"] == "won" and l2["status"] == "won":
                dbl_status = "won"
            else:
                dbl_status = "pending"

            doubles.append({
                "legs": [l1, l2],
                "total_odd": comb_odd,
                "combined_prob_pct": comb_prob,
                "status": dbl_status,
            })
            if len(doubles) >= max_doubles:
                break

    return doubles, legs


def build_exponential_compounding_roadmap(start_bankroll, risk_pct=4.0, avg_double_odd=1.65, win_rate_pct=66.0):
    w = float(win_rate_pct) / 100.0
    o = float(avg_double_odd)
    f = float(risk_pct) / 100.0
    breakeven_wr = (1.0 / o) * 100.0
    ev_per_trade_pct = ((w * o) - 1.0) * 100.0
    g_factor = ((1.0 + f * (o - 1.0)) ** w) * ((1.0 - f) ** (1.0 - w))

    milestones = [10, 25, 50, 100, 150, 200]
    rows = []
    for n_tr in milestones:
        proj_bank = start_bankroll * (g_factor ** n_tr)
        next_stake = smart_round_stake(proj_bank * f)
        rows.append({
            "Αριθμός Δυάδων (Trades)": n_tr,
            "Προβλεπόμενο Κεφάλαιο (€)": f"€{proj_bank:,.0f}",
            "Καθαρή Μεταβολή %": f"{((proj_bank / start_bankroll) - 1.0) * 100:+.1f}%",
            f"Καθαρό Ποντάρισμα ({risk_pct:.1f}%)": f"€{next_stake:,.0f}",
        })

    return {
        "breakeven_wr": round(breakeven_wr, 1),
        "ev_per_trade_pct": round(ev_per_trade_pct, 2),
        "g_factor": g_factor,
        "roadmap_df": pd.DataFrame(rows),
    }


# ==============================================================================
# 2. SHARP PINNACLE +EV SCANNER (LIVE ODDS API)
# ==============================================================================
def scan_pinnacle_sharp_value(events, min_ev_pct=2.0, max_picks=5):
    spots = []
    for ev in events:
        match_title = f"{ev.get('home_team')} vs {ev.get('away_team')}"
        commence = ev.get("commence_time", "")[:16].replace("T", " ")
        bookmakers = ev.get("bookmakers", [])
        if not bookmakers:
            continue

        for mkt_key in ["h2h", "totals"]:
            outcome_books, pin_prices = {}, {}
            for bm in bookmakers:
                bm_key = bm.get("key", "")
                bm_title = bm.get("title", bm_key)
                mkt = next((m for m in bm.get("markets", []) if m.get("key") == mkt_key), None)
                if not mkt:
                    continue
                for oc in mkt.get("outcomes", []):
                    name = oc.get("name", "")
                    pt = oc.get("point", None)
                    lbl = f"{name} ({pt})" if pt is not None else name
                    pr = float(oc.get("price", 0.0))
                    if pr <= 1.05:
                        continue
                    outcome_books.setdefault(lbl, []).append((bm_title, pr))
                    if bm_key == "pinnacle":
                        pin_prices[lbl] = pr

            if len(pin_prices) < 2:
                continue

            pin_groups = [pin_prices] if mkt_key == "h2h" else []
            if mkt_key != "h2h":
                pt_map = {}
                for lbl, pr in pin_prices.items():
                    if "(" in lbl:
                        pt = lbl.split("(")[1].split(")")[0]
                        pt_map.setdefault(pt, {})[lbl] = pr
                pin_groups = [sub for sub in pt_map.values() if len(sub) == 2]

            for pg in pin_groups:
                overround = sum(1.0 / p for p in pg.values())
                for lbl, pin_odd in pg.items():
                    true_p = (1.0 / pin_odd) / overround
                    fair_odd = 1.0 / true_p
                    for bm_title, soft_odd in outcome_books.get(lbl, []):
                        if "pinnacle" in bm_title.lower():
                            continue
                        ev_pct = ((true_p * soft_odd) - 1.0) * 100.0
                        if ev_pct >= min_ev_pct and 1.25 <= soft_odd <= 4.20:
                            spots.append({
                                "Αγώνας": match_title,
                                "Ώρα (UTC)": commence,
                                "Αγορά": mkt_key.upper(),
                                "Επιλογή": lbl,
                                "Soft Book": bm_title,
                                "Soft Odd": round(soft_odd, 2),
                                "Pinnacle Odd": round(pin_odd, 2),
                                "True Fair": round(fair_odd, 2),
                                "True Prob %": round(true_p * 100.0, 1),
                                "+EV %": round(ev_pct, 2),
                            })

    if not spots:
        return pd.DataFrame()
    df = pd.DataFrame(spots).sort_values("+EV %", ascending=False)
    df = df.drop_duplicates(subset=["Αγώνας"]).head(max_picks).reset_index(drop=True)
    return df


# ==============================================================================
# 3. STRICT POINT-IN-TIME MULTI-SEASON / MULTI-LEAGUE BACKTESTER (0% LOOK-AHEAD)
# ==============================================================================
def run_strict_pit_backtest(
    df,
    strategy_mode="📈 Trading Doubles (1.40–1.95) — Exponential Compounding",
    min_prob_leg=0.74,
    min_dbl_odd=1.40,
    max_dbl_odd=1.95,
    min_edge=0.05,
    min_steam_drop=0.05,
    odds_source="Bet365",
    initial_bankroll=500.0,
    risk_pct=3.5,
    drawdown_brake=True,
    start_date=None,
    end_date=None,
):
    """
    100% Zero Look-Ahead Point-in-Time Backtester supporting single-league OR
    multi-league / multi-season chronological DataFrames:
    - Maintains separate Elo & Home/Away splits per (LeagueCode, Team) so multi-league
      portfolios never mix league baselines, with gentle mean-reversion between seasons.
    - Predicts STRICTLY before each match; updates stats & Elo ONLY after match is graded.
    """
    df = df.sort_values("DateParsed").reset_index(drop=True)
    elo = {}
    team_hist = {}
    league_goals = {}
    last_season_seen = {}

    bankroll = float(initial_bankroll)
    peak = bankroll
    max_dd = 0.0
    trades = []
    eq_curve = [{"Date": df["DateParsed"].iloc[0], "Bankroll": bankroll}]
    pending_leg = None

    s_dt = pd.to_datetime(start_date) if start_date is not None else df["DateParsed"].min()
    e_dt = pd.to_datetime(end_date) if end_date is not None else df["DateParsed"].max()

    def get_rec(lg, t):
        key = (lg, t)
        if key not in team_hist:
            team_hist[key] = {
                "h_gf": [], "h_ga": [], "h_sot": [], "h_games": 0,
                "a_gf": [], "a_ga": [], "a_sot": [], "a_games": 0,
            }
        return team_hist[key]

    col_map = {
        "Bet365": ("B365H", "B365D", "B365A"),
        "Market Max": ("MaxH", "MaxD", "MaxA"),
        "Pinnacle Opening": ("PSH", "PSD", "PSA"),
    }[odds_source]

    for _, row in df.iterrows():
        lg = str(row.get("LeagueCode", "L1"))
        sc = str(row.get("SeasonCode", "S1"))

        # Gentle Elo mean-reversion at new season boundary (keeps continuity without overfitting)
        if lg in last_season_seen and last_season_seen[lg] != sc:
            for (k_lg, k_t), val in list(elo.items()):
                if k_lg == lg:
                    elo[(k_lg, k_t)] = 1500.0 + (val - 1500.0) * 0.75
        last_season_seen[lg] = sc

        ht, at = row["HomeTeam"], row["AwayTeam"]
        h_rec, a_rec = get_rec(lg, ht), get_rec(lg, at)
        elo_h = elo.get((lg, ht), 1500.0)
        elo_a = elo.get((lg, at), 1500.0)
        dt_cur = row["DateParsed"]
        lg_hist = league_goals.setdefault(lg, {"hg": [], "ag": []})

        if (
            h_rec["h_games"] >= 4
            and a_rec["a_games"] >= 4
            and len(lg_hist["hg"]) >= 25
            and s_dt <= dt_cur <= e_dt
            and bankroll >= 5.0
        ):
            avg_hg = float(np.mean(lg_hist["hg"][-120:]))
            avg_ag = float(np.mean(lg_hist["ag"][-120:]))

            def sm(arr, prior, k=3.0):
                rec = arr[-8:]
                return (sum(rec) + k * prior) / (len(rec) + k)

            h_att = sm(h_rec["h_gf"], avg_hg) / max(avg_hg, 0.5)
            h_def = sm(h_rec["h_ga"], avg_ag) / max(avg_ag, 0.5)
            a_att = sm(a_rec["a_gf"], avg_ag) / max(avg_ag, 0.5)
            a_def = sm(a_rec["a_ga"], avg_hg) / max(avg_hg, 0.5)

            if len(h_rec["h_sot"]) >= 3 and len(a_rec["a_sot"]) >= 3:
                h_shot_xg = float(np.mean(h_rec["h_sot"][-6:])) * 0.31
                a_shot_xg = float(np.mean(a_rec["a_sot"][-6:])) * 0.29
                raw_lh = 0.65 * (h_att * a_def * avg_hg) + 0.35 * h_shot_xg
                raw_la = 0.65 * (a_att * h_def * avg_ag) + 0.35 * a_shot_xg
            else:
                raw_lh = h_att * a_def * avg_hg
                raw_la = a_att * h_def * avg_ag

            elo_diff = (elo_h + 65.0) - elo_a
            elo_mult_h = 1.0 + np.clip(elo_diff / 1200.0, -0.22, 0.25)
            elo_mult_a = 1.0 - np.clip(elo_diff / 1200.0, -0.22, 0.25)
            lam_h = raw_lh * elo_mult_h
            lam_a = raw_la * elo_mult_a

            probs = dixon_coles_probs(lam_h, lam_a)

            oh = row.get(col_map[0])
            od = row.get(col_map[1])
            oa = row.get(col_map[2])

            if pd.notna(oh) and pd.notna(od) and pd.notna(oa) and min(float(oh), float(od), float(oa)) > 1.03:
                oh, od, oa = float(oh), float(od), float(oa)
                dc_1x = derive_double_chance_odd(oh, od, vig=0.95)
                dc_x2 = derive_double_chance_odd(oa, od, vig=0.95)
                ftr = row["FTR"]

                steam = {"H": 0.0, "D": 0.0, "A": 0.0}
                for side_k, o_c, cl_c in [("H", "PSH", "PSCH"), ("D", "PSD", "PSCD"), ("A", "PSA", "PSCA")]:
                    if o_c in df.columns and cl_c in df.columns and pd.notna(row.get(o_c)) and pd.notna(row.get(cl_c)):
                        ov, cv = float(row[o_c]), float(row[cl_c])
                        if ov > 1.03:
                            steam[side_k] = (ov - cv) / ov

                cur_dd = (peak - bankroll) / peak if peak > 0 else 0.0
                eff_risk = (risk_pct * 0.5) if (drawdown_brake and cur_dd >= 0.10) else risk_pct
                bet_stake = min(smart_round_stake(bankroll * (eff_risk / 100.0)), bankroll)

                if strategy_mode.startswith("📈"):
                    leg_cand = None
                    if probs["1X"] >= min_prob_leg and dc_1x and 1.12 <= dc_1x <= 1.55 and oh <= 2.55 and elo_diff >= 30:
                        leg_cand = {
                            "match": f"{ht}-{at}", "score": f"{int(row['FTHG'])}-{int(row['FTAG'])}",
                            "pick": "1X", "odd": dc_1x, "prob": probs["1X"], "won": ftr in ("H", "D"),
                        }
                    elif probs["X2"] >= min_prob_leg and dc_x2 and 1.12 <= dc_x2 <= 1.55 and oa <= 2.55 and elo_diff <= -30:
                        leg_cand = {
                            "match": f"{ht}-{at}", "score": f"{int(row['FTHG'])}-{int(row['FTAG'])}",
                            "pick": "X2", "odd": dc_x2, "prob": probs["X2"], "won": ftr in ("A", "D"),
                        }

                    if leg_cand:
                        if pending_leg is None:
                            pending_leg = leg_cand
                        else:
                            dbl_odd = round(pending_leg["odd"] * leg_cand["odd"], 2)
                            if min_dbl_odd <= dbl_odd <= max_dbl_odd:
                                won_dbl = pending_leg["won"] and leg_cand["won"]
                                pnl = bet_stake * (dbl_odd - 1.0) if won_dbl else -bet_stake
                                bankroll += pnl
                                peak = max(peak, bankroll)
                                max_dd = max(max_dd, (peak - bankroll) / peak if peak > 0 else 0.0)

                                trades.append({
                                    "Ημερομηνία": dt_cur.strftime("%Y-%m-%d"),
                                    "Δυάδα (Trade)": f"{pending_leg['match']} ({pending_leg['pick']} @{pending_leg['odd']}) + {leg_cand['match']} ({leg_cand['pick']} @{leg_cand['odd']})",
                                    "Σκορ": f"{pending_leg['score']} | {leg_cand['score']}",
                                    "Απόδοση Δυάδας": dbl_odd,
                                    "Συνδ. Πιθ. %": round(pending_leg["prob"] * leg_cand["prob"] * 100.0, 1),
                                    "Ποντάρισμα €": round(bet_stake, 2),
                                    "Αποτέλεσμα": "✅ WIN" if won_dbl else "❌ LOSS",
                                    "Καθαρό €": round(pnl, 2),
                                    "Κεφάλαιο €": round(bankroll, 2),
                                })
                                eq_curve.append({"Date": dt_cur, "Bankroll": round(bankroll, 2)})
                                pending_leg = None
                            else:
                                pending_leg = leg_cand

                elif strategy_mode.startswith("🦈"):
                    cands = []
                    for side_k, odd_v, res_c in [("H", oh, "H"), ("D", od, "D"), ("A", oa, "A")]:
                        if 1.45 <= odd_v <= 4.00:
                            edge_v = (probs[side_k] * odd_v) - 1.0
                            if edge_v >= min_edge:
                                cands.append((side_k, odd_v, probs[side_k], edge_v, steam[side_k], ftr == res_c))
                    if cands:
                        cands.sort(key=lambda x: x[3], reverse=True)
                        side_k, odd_v, p_v, edge_v, st_v, won = cands[0]
                        pnl = bet_stake * (odd_v - 1.0) if won else -bet_stake
                        bankroll += pnl
                        peak = max(peak, bankroll)
                        max_dd = max(max_dd, (peak - bankroll) / peak if peak > 0 else 0.0)
                        trades.append({
                            "Ημερομηνία": dt_cur.strftime("%Y-%m-%d"),
                            "Αγώνας": f"{ht} vs {at}",
                            "Σκορ": f"{int(row['FTHG'])}-{int(row['FTAG'])}",
                            "Σημείο": PICK_LABELS_GR.get(side_k, side_k),
                            "Απόδοση": round(odd_v, 2),
                            "Πιθανότητα %": round(p_v * 100.0, 1),
                            "Ποντάρισμα €": round(bet_stake, 2),
                            "Αποτέλεσμα": "✅ WIN" if won else "❌ LOSS",
                            "Καθαρό €": round(pnl, 2),
                            "Κεφάλαιο €": round(bankroll, 2),
                        })
                        eq_curve.append({"Date": dt_cur, "Bankroll": round(bankroll, 2)})

                else:
                    cands = []
                    for side_k, odd_v, res_c in [("H", oh, "H"), ("D", od, "D"), ("A", oa, "A")]:
                        if 1.40 <= odd_v <= 4.20:
                            edge_v = (probs[side_k] * odd_v) - 1.0
                            if steam[side_k] >= min_steam_drop and edge_v >= (min_edge * 0.25):
                                cands.append((side_k, odd_v, probs[side_k], edge_v, steam[side_k], ftr == res_c))
                    if cands:
                        cands.sort(key=lambda x: x[4] + x[3], reverse=True)
                        side_k, odd_v, p_v, edge_v, st_v, won = cands[0]
                        pnl = bet_stake * (odd_v - 1.0) if won else -bet_stake
                        bankroll += pnl
                        peak = max(peak, bankroll)
                        max_dd = max(max_dd, (peak - bankroll) / peak if peak > 0 else 0.0)
                        trades.append({
                            "Ημερομηνία": dt_cur.strftime("%Y-%m-%d"),
                            "Αγώνας": f"{ht} vs {at}",
                            "Σκορ": f"{int(row['FTHG'])}-{int(row['FTAG'])}",
                            "Σημείο": PICK_LABELS_GR.get(side_k, side_k),
                            "Απόδοση": round(odd_v, 2),
                            "Steam %": round(st_v * 100.0, 1),
                            "Ποντάρισμα €": round(bet_stake, 2),
                            "Αποτέλεσμα": "✅ WIN" if won else "❌ LOSS",
                            "Καθαρό €": round(pnl, 2),
                            "Κεφάλαιο €": round(bankroll, 2),
                        })
                        eq_curve.append({"Date": dt_cur, "Bankroll": round(bankroll, 2)})

        # STRICTLY UPDATE STATS & ELO *AFTER* MATCH
        hg, ag = float(row["FTHG"]), float(row["FTAG"])
        h_rec["h_gf"].append(hg); h_rec["h_ga"].append(ag); h_rec["h_games"] += 1
        a_rec["a_gf"].append(ag); a_rec["a_ga"].append(hg); a_rec["a_games"] += 1
        if "HST" in df.columns and pd.notna(row.get("HST")):
            h_rec["h_sot"].append(float(row["HST"]))
        if "AST" in df.columns and pd.notna(row.get("AST")):
            a_rec["a_sot"].append(float(row["AST"]))
        lg_hist["hg"].append(hg); lg_hist["ag"].append(ag)

        exp_h = 1.0 / (1.0 + 10.0 ** (-(elo_h + 65.0 - elo_a) / 400.0))
        act_h = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
        k_elo = 20.0 * (math.log(abs(hg - ag) + 1.0) + 1.0)
        elo[(lg, ht)] = elo_h + k_elo * (act_h - exp_h)
        elo[(lg, at)] = elo_a + k_elo * ((1.0 - act_h) - (1.0 - exp_h))

    t_df = pd.DataFrame(trades)
    eq_df = pd.DataFrame(eq_curve)
    if t_df.empty:
        return t_df, eq_df, {"bets": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "net_pnl": 0.0, "roi": 0.0, "pf": 0.0, "max_dd": 0.0, "final_bank": initial_bankroll}

    tot_staked = float(t_df["Ποντάρισμα €"].sum())
    net_pnl = float(t_df["Καθαρό €"].sum())
    wins = int((t_df["Αποτέλεσμα"] == "✅ WIN").sum())
    gross_win = float(t_df.loc[t_df["Καθαρό €"] > 0, "Καθαρό €"].sum())
    gross_loss = abs(float(t_df.loc[t_df["Καθαρό €"] < 0, "Καθαρό €"].sum()))
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else 9.99

    metrics = {
        "bets": len(t_df),
        "wins": wins,
        "losses": len(t_df) - wins,
        "win_rate": round((wins / len(t_df)) * 100.0, 1),
        "total_staked": round(tot_staked, 2),
        "net_pnl": round(net_pnl, 2),
        "roi": round((net_pnl / tot_staked) * 100.0, 2) if tot_staked > 0 else 0.0,
        "pf": pf,
        "max_dd": round(max_dd * 100.0, 1),
        "final_bank": round(bankroll, 2),
    }
    return t_df, eq_df, metrics


# ==============================================================================
# SIDEBAR — TRADING ACCOUNT CONTROLS (ALL UNIQUE KEYS)
# ==============================================================================
with st.sidebar:
    st.markdown("## 📈 QUANT PITCH TRADING")
    st.caption("Δυάδες 1.40–1.95 • 0% Look-Ahead • Εκθετικό Compounding")
    st.divider()

    coupon_date = st.date_input("📅 Ημερομηνία Κουπονιού", value=datetime.now(), key="sb_coupon_date")
    active_leagues = st.multiselect(
        "Ενεργά Πρωταθλήματα:",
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
            "🇳🇱 Eredivisie",
            "🇵🇹 Liga Portugal",
        ],
        key="sb_active_leagues",
    )

    st.divider()
    st.markdown("### 💼 Διαχείριση Λογαριασμού (Trading Rules)")
    user_bankroll = st.number_input("Τρέχον Κεφάλαιο Λογαριασμού (€)", min_value=20.0, max_value=100000.0, value=500.0, step=50.0, key="sb_bankroll")
    risk_per_trade = st.slider("Ρίσκο ανά Δυάδα / Trade (% Κεφαλαίου)", min_value=1.0, max_value=8.0, value=3.5, step=0.5, key="sb_risk_pct")
    dd_brake_on = st.checkbox("🛡️ Drawdown Brake (Μισό ρίσκο αν DD ≥ 10%)", value=True, key="sb_dd_brake")

    rec_trade_stake = smart_round_stake(user_bankroll * (risk_per_trade / 100.0))
    st.success(f"🎯 Ποντάρισμα Επόμενης Δυάδας: **€{rec_trade_stake:.0f}** (Καθαρό στρογγυλεμένο ποσό)")

    st.divider()
    odds_api_key = st.text_input(
        "The Odds API Key (Δωρεάν • για Pinnacle Sharp)",
        type="password",
        help="Δωρεάν στο the-odds-api.com (500 requests/μήνα).",
        key="sb_odds_api_key",
    )

# ==============================================================================
# HEADER & 3 CLEAN TABS
# ==============================================================================
st.markdown(
    """
<div class="terminal-header">
    <p class="terminal-title">📈 QUANT PITCH // 1.40–1.95 DOUBLES TRADING & COMPOUNDING TERMINAL</p>
    <p class="terminal-sub">🎯 Δυάδες 1.40–1.95 (0% Look-Ahead) • 🦈 Sharp Pinnacle +EV • 📊 Multi-Season Point-in-Time Exponential Backtest</p>
</div>
""",
    unsafe_allow_html=True,
)

tab1, tab2, tab3 = st.tabs(
    [
        "🎯 Δυάδες 1.40–1.95 & Εκθετικό Compounding",
        "🦈 Sharp Pinnacle +EV (Μονά)",
        "📊 Point-in-Time Backtest (Πολλές Σεζόν & Πορτφόλιο)",
    ]
)

date_str = coupon_date.strftime("%Y%m%d")

with st.spinner("Φόρτωση αγώνων & βαθμολογιών..."):
    day_matches = cached_espn_matches(tuple(active_leagues), date_str)
    slugs = tuple(set(m["league_slug"] for m in day_matches)) if day_matches else ()
    standings_map = cached_standings(slugs) if slugs else {}

# ==============================================================================
# TAB 1: TRADING DOUBLES (1.40 - 1.95) & EXPONENTIAL COMPOUNDING
# ==============================================================================
with tab1:
    st.subheader(f"🎯 Καθαρές Δυάδες Trading (1.40 – 1.95) — {coupon_date.strftime('%d/%m/%Y')}")
    st.caption("Συνδυάζει **μόνο τα 2–4 ασφαλέστερα mismatches** σε δυάδες αυστηρά στο **1.40–1.95** με διαχείριση λογαριασμού σαν prop trading (0% look-ahead).")

    c_f1, c_f2, c_f3 = st.columns(3)
    min_leg_p = c_f1.slider("Ελάχιστη Πιθανότητα ανά Ματς (%)", 70, 84, 75, key="t1_min_leg_p")
    max_dbls = c_f2.slider("Μέγιστες Δυάδες Ημέρας (Risk Cap)", 1, 3, 2, key="t1_max_dbls")
    odd_band = c_f3.slider("Εύρος Απόδοσης Δυάδας", 1.35, 2.10, (1.40, 1.95), step=0.05, key="t1_odd_band")

    doubles, all_legs = build_trading_doubles_slate(
        day_matches,
        standings_map,
        min_leg_prob=float(min_leg_p),
        min_dbl_odd=float(odd_band[0]),
        max_dbl_odd=float(odd_band[1]),
        max_doubles=int(max_dbls),
    )

    if not doubles:
        st.info(
            f"Δεν βρέθηκε καθαρή δυάδα στο **{odd_band[0]:.2f}–{odd_band[1]:.2f}** με τα σημερινά αυστηρά κριτήρια. "
            "Όπως στο trading: **No Setup = No Trade** (προστατεύεις το κεφάλαιο)."
        )
    else:
        for d_idx, dbl in enumerate(doubles, start=1):
            l1, l2 = dbl["legs"][0], dbl["legs"][1]
            box_cls = "double-box-won" if dbl["status"] == "won" else ("double-box-lost" if dbl["status"] == "lost" else "double-box")
            odd_cls = "odd-pill-lost" if dbl["status"] == "lost" else "odd-pill"
            ret_eur = round(rec_trade_stake * dbl["total_odd"], 2)
            net_eur = round(ret_eur - rec_trade_stake, 2)

            if dbl["status"] == "won":
                st_badge = f"<span style='color:#00F5A0; font-weight:800;'>✅ ΚΕΡΔΙΣΜΕΝΗ ΔΥΑΔΑ (+€{net_eur:.2f})</span>"
            elif dbl["status"] == "lost":
                st_badge = f"<span style='color:#FF4D6D; font-weight:800;'>❌ ΧΑΜΕΝΗ ΔΥΑΔΑ (-€{rec_trade_stake:.0f})</span>"
            else:
                st_badge = f"<span style='color:#00D9F5; font-weight:700;'>⏳ ΑΝΟΙΚΤΗ (Πιθανό καθαρό +€{net_eur:.2f})</span>"

            st.markdown(
                f"""
                <div class="{box_cls}">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                        <div>
                            <span style="font-size:1.18rem; font-weight:800; color:#FFFFFF;">🎯 TRADING ΔΥΑΔΑ #{d_idx}</span> &nbsp; {st_badge}<br>
                            <small style="color:#9CB0C9;">Μέγεθος θέσης ({risk_per_trade:.1f}% λογαριασμού): <b>€{rec_trade_stake:.0f}</b> → Επιστροφή <b>€{ret_eur:.2f}</b></small>
                        </div>
                        <div style="text-align:right;">
                            <span class="{odd_cls}">Απόδοση Δυάδας: {dbl['total_odd']:.2f}</span> &nbsp;
                            <span class="fair-pill">Συνδ. Πιθανότητα: {dbl['combined_prob_pct']}%</span>
                        </div>
                    </div>
                    <hr style="border-color:#1E364D; margin:10px 0;">
                    <div style="font-size:0.92rem; line-height:1.7;">
                        <b>1)</b> {l1['match']} <small style="color:#8EA4C0;">({l1['league']} • Σκορ/Ώρα: <b>{l1['score']}</b>)</small> →
                        <span class="{'pick-won' if l1['status']=='won' else ('pick-lost' if l1['status']=='lost' else 'pick-pending')}">{l1['pick_label']} @ {l1['odd']:.2f}</span>
                        <small style="color:#9CB0C9;">(Πιθ. {l1['prob_pct']}% | xG {l1['xg']} | {l1['rank_pair']})</small><br>
                        <b>2)</b> {l2['match']} <small style="color:#8EA4C0;">({l2['league']} • Σκορ/Ώρα: <b>{l2['score']}</b>)</small> →
                        <span class="{'pick-won' if l2['status']=='won' else ('pick-lost' if l2['status']=='lost' else 'pick-pending')}">{l2['pick_label']} @ {l2['odd']:.2f}</span>
                        <small style="color:#9CB0C9;">(Πιθ. {l2['prob_pct']}% | xG {l2['xg']} | {l2['rank_pair']})</small>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        lk1, lk2 = st.columns(2)
        with lk1:
            snap = {"locked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "date": date_str, "stake": rec_trade_stake, "doubles": doubles}
            st.download_button(
                "🔒 Κλείδωσε Δυάδες Πριν τη Σέντρα (.json)",
                data=json.dumps(snap, ensure_ascii=False, indent=2).encode("utf-8"),
                file_name=f"trading_doubles_{date_str}.json",
                mime="application/json",
                use_container_width=True,
                key="t1_lock_dl",
            )
        with lk2:
            up = st.file_uploader("📂 Φόρτωσε Κλειδωμένες Δυάδες (.json) για Έλεγχο", type=["json"], key="t1_lock_up")
            if up is not None:
                try:
                    ld = json.load(up)
                    sc_map = {str(m["event_id"]): m for m in day_matches}
                    g_rows = []
                    for idx_d, d_it in enumerate(ld.get("doubles", []), start=1):
                        sts, desc = [], []
                        for lg in d_it.get("legs", []):
                            ml = sc_map.get(str(lg["event_id"]))
                            sc_now = f"{ml['home_score']}-{ml['away_score']}" if (ml and ml["state"] in ("in", "post")) else "PRE"
                            sts.append(evaluate_pick_outcome(lg["pick_code"], ml["state"] if ml else "pre", sc_now))
                            desc.append(f"{lg['match']} ({lg['pick_code']} | {sc_now})")
                        res_d = "❌ ΧΑΜΕΝΗ" if "lost" in sts else ("✅ ΚΕΡΔΙΣΜΕΝΗ" if all(x == "won" for x in sts) else "⏳ ΑΝΟΙΚΤΗ")
                        g_rows.append({"Δυάδα": f"#{idx_d}", "Αγώνες": " + ".join(desc), "Απόδοση": d_it["total_odd"], "Αποτέλεσμα": res_d})
                    st.dataframe(pd.DataFrame(g_rows), use_container_width=True, hide_index=True)
                except Exception as e:
                    st.error(f"Σφάλμα: {e}")

    st.divider()
    st.markdown("### 📈 Πλάνο Εκθετικού Compounding (Διαχείριση Λογαριασμού σαν Trading)")
    ec1, ec2 = st.columns(2)
    sim_avg_odd = ec1.slider("Μέση Απόδοση Δυάδας", 1.40, 1.95, 1.65, step=0.05, key="t1_sim_avg_odd")
    sim_wr = ec2.slider("Στόχος Win Rate Δυάδων (%)", 55, 78, 66, key="t1_sim_wr")

    comp_map = build_exponential_compounding_roadmap(
        start_bankroll=user_bankroll,
        risk_pct=risk_per_trade,
        avg_double_odd=sim_avg_odd,
        win_rate_pct=sim_wr,
    )
    rm1, rm2, rm3 = st.columns(3)
    rm1.metric("Breakeven Win Rate (0% ζημιά)", f"{comp_map['breakeven_wr']}%")
    rm2.metric("Αναμενόμενο +EV ανά Δυάδα", f"{comp_map['ev_per_trade_pct']:+.2f}%")
    rm3.metric("Καθαρό Ποντάρισμα Τώρα", f"€{rec_trade_stake:.0f}")

    if comp_map["ev_per_trade_pct"] <= 0:
        st.warning(f"⚠️ Με μέση απόδοση **{sim_avg_odd:.2f}**, χρειάζεσαι πάνω από **{comp_map['breakeven_wr']}%** επιτυχία για εκθετική άνοδο!")
    st.dataframe(comp_map["roadmap_df"], use_container_width=True, hide_index=True)


# ==============================================================================
# TAB 2: SHARP PINNACLE +EV SCANNER
# ==============================================================================
with tab2:
    st.subheader("🦈 Sharp Pinnacle +EV Scanner (Μέγιστο 5 Καθαρά Μονά)")
    st.caption("Συγκρίνει την de-vigged πραγματική πιθανότητα της **Pinnacle** με τους soft bookmakers και βγάζει μόνο καθαρά **+EV** μονά.")

    c1, c2, c3 = st.columns([2, 1, 1])
    sharp_league = c1.selectbox("Πρωτάθλημα για Pinnacle Scan:", list(ODDS_API_SPORTS.keys()), key="t2_sharp_league")
    min_ev_live = c2.slider("Ελάχιστο +EV (%)", 1.0, 8.0, 2.5, step=0.5, key="t2_min_ev")
    run_sharp = c3.button("🚀 Σκάναρε Pinnacle +EV", type="primary", use_container_width=True, key="t2_run_sharp")

    if run_sharp:
        if not odds_api_key:
            st.warning("Βάλε το δωρεάν **The Odds API Key** στο αριστερό sidebar (0€, `the-odds-api.com`).")
        else:
            with st.spinner("Σκανάρω Pinnacle vs Soft Bookmakers..."):
                evs, err, rem = fetch_odds_api(odds_api_key, ODDS_API_SPORTS[sharp_league])
                if err:
                    st.error(err)
                else:
                    st.caption(f"Σκαναρίστηκαν {len(evs)} αγώνες • Υπόλοιπο requests μήνα: `{rem}`")
                    df_ev = scan_pinnacle_sharp_value(evs, min_ev_pct=min_ev_live, max_picks=5)
                    if df_ev.empty:
                        st.info("Δεν υπάρχουν καθαρά +EV σημεία έναντι της Pinnacle αυτή τη στιγμή.")
                    else:
                        st.success(f"Βρέθηκαν **{len(df_ev)}** +EV μονά (Ποντάρισμα: **€{rec_trade_stake:.0f}**):")
                        st.dataframe(df_ev, use_container_width=True, hide_index=True)


# ==============================================================================
# TAB 3: STRICT POINT-IN-TIME MULTI-SEASON / PORTFOLIO BACKTEST (0% LOOK-AHEAD)
# ==============================================================================
with tab3:
    st.subheader("📊 Point-in-Time Backtest — Εκθετικό Κεφάλαιο σε Πολλές Σεζόν & Πρωταθλήματα (0% Look-Ahead)")
    st.caption("100% χρονολογικό (κάθε πρόβλεψη βγαίνει **αυστηρά πριν** τη σέντρα με Elo, Εντός/Εκτός, Σουτ `HST`/`AST` & πραγματικές αποδόσεις). Επίλεξε **πολλές σεζόν μαζί** (έως 7 χρόνια!) και **αρχικό κεφάλαιο** για αληθινό εκθετικό backtest.")

    b1, b2, b3, b4 = st.columns(4)
    bt_strat = b1.selectbox(
        "Στρατηγική Backtest:",
        [
            "📈 Trading Doubles (1.40–1.95) — Exponential Compounding",
            "🦈 Elo + Home/Away + Shots Value (1X2 Singles)",
            "🔥 Hybrid: Elo + Sharp Pinnacle Steam",
        ],
        key="t3_bt_strat",
    )
    bt_leagues_sel = b2.multiselect(
        "Πρωταθλήματα Backtest (1 ή Πορτφόλιο):",
        options=list(FD_LEAGUES.keys()),
        default=["🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League (E0)", "🇪🇸 La Liga (SP1)", "🇩🇪 Bundesliga (D1)", "🇳🇱 Eredivisie (N1)"],
        key="t3_bt_leagues",
    )
    bt_seasons_sel = b3.multiselect(
        "Σεζόν (Πολλές Χρονιές Μαζί):",
        options=FD_SEASONS,
        default=["2526", "2425", "2324", "2223"],
        key="t3_bt_seasons",
    )
    bt_book = b4.selectbox("Αληθινές Αποδόσεις:", ["Bet365", "Market Max", "Pinnacle Opening"], key="t3_bt_book")

    k_c1, k_c2, k_c3, k_c4 = st.columns(4)
    bt_init_cap = k_c1.number_input("Αρχικό Κεφάλαιο Backtest (€)", min_value=50.0, max_value=100000.0, value=float(user_bankroll), step=50.0, key="t3_init_cap")
    bt_risk_pct = k_c2.slider("Ρίσκο ανά Trade (% Κεφαλαίου)", 1.0, 8.0, float(risk_per_trade), step=0.5, key="t3_risk_pct")
    bt_dd_brake = k_c3.checkbox("🛡️ Drawdown Brake (DD ≥ 10% → μισό ρίσκο)", value=bool(dd_brake_on), key="t3_dd_brake")
    bt_odd_rng = k_c4.slider("Εύρος Απόδοσης Δυάδας (Backtest)", 1.35, 2.10, (1.40, 1.95), step=0.05, key="t3_bt_odd_rng")

    p1, p2, p3, p4, p5 = st.columns(5)
    bt_min_prob = p1.slider("Ελάχ. Πιθανότητα Ματς (%)", 70, 84, 74, key="t3_bt_min_prob")
    bt_min_edge = p2.slider("Value Min Edge (%)", 2, 15, 6, key="t3_bt_min_edge")
    bt_min_steam = p3.slider("Pinnacle Steam Drop (%)", 2, 15, 5, key="t3_bt_min_steam")
    bt_start = p4.date_input("Από Ημερομηνία", value=datetime(2020, 8, 1), key="t3_bt_start")
    bt_end = p5.date_input("Έως Ημερομηνία", value=datetime.now(), key="t3_bt_end")

    col_run1, col_run2 = st.columns(2)
    run_port_bt = col_run1.button("⚡ Τρέξε Εκθετικό Backtest (Επιλεγμένα Πρωταθλήματα & Σεζόν)", type="primary", use_container_width=True, key="t3_run_port")
    run_audit_bt = col_run2.button("🏆 Έλεγχος Κάθε Πρωταθλήματος Ξεχωριστά (Ποια να Κρατήσεις)", use_container_width=True, key="t3_run_audit")

    if run_port_bt:
        if not bt_leagues_sel or not bt_seasons_sel:
            st.warning("Διάλεξε τουλάχιστον 1 πρωτάθλημα και 1 σεζόν.")
        else:
            with st.spinner("Φορτώνω ιστορικές σεζόν & τρέχω χρονολογικό 0% Look-Ahead Backtest..."):
                frames = []
                for lbl in bt_leagues_sel:
                    df_lg = load_fd_multi_season(tuple(bt_seasons_sel), FD_LEAGUES[lbl])
                    if df_lg is not None and not df_lg.empty:
                        frames.append(df_lg)
                if not frames:
                    st.error("Δεν βρέθηκαν ιστορικά δεδομένα για τις επιλεγμένες σεζόν/πρωταθλήματα.")
                else:
                    df_combined = pd.concat(frames, ignore_index=True).sort_values("DateParsed").reset_index(drop=True)
                    t_df, eq_df, met = run_strict_pit_backtest(
                        df_combined,
                        strategy_mode=bt_strat,
                        min_prob_leg=bt_min_prob / 100.0,
                        min_dbl_odd=float(bt_odd_rng[0]),
                        max_dbl_odd=float(bt_odd_rng[1]),
                        min_edge=bt_min_edge / 100.0,
                        min_steam_drop=bt_min_steam / 100.0,
                        odds_source=bt_book,
                        initial_bankroll=bt_init_cap,
                        risk_pct=bt_risk_pct,
                        drawdown_brake=bt_dd_brake,
                        start_date=bt_start,
                        end_date=bt_end,
                    )
                    if t_df.empty:
                        st.warning("Δεν βρέθηκαν αρκετές δυάδες/trades με αυτά τα φίλτρα. Δοκίμασε να χαμηλώσεις λίγο το Ελάχ. Πιθανότητα Ματς (π.χ. 72%).")
                    else:
                        growth_pct = ((met["final_bank"] / bt_init_cap) - 1.0) * 100.0
                        m1, m2, m3, m4, m5, m6 = st.columns(6)
                        m1.metric("Σύνολο Trades", f"{met['bets']} ({met['wins']}W-{met['losses']}L)")
                        m2.metric("Win Rate", f"{met['win_rate']}%")
                        m3.metric("Τελικό Κεφάλαιο", f"€{met['final_bank']:,.2f}", f"{growth_pct:+.1f}%")
                        m4.metric("ROI", f"{met['roi']:+.2f}%")
                        m5.metric("Profit Factor", f"{met['pf']:.2f}")
                        m6.metric("Max Drawdown", f"-{met['max_dd']}%")

                        fig = go.Figure()
                        fig.add_trace(
                            go.Scatter(
                                x=eq_df["Date"], y=eq_df["Bankroll"], mode="lines", name="Account Equity €",
                                line=dict(color="#00F5A0" if met["net_pnl"] >= 0 else "#FF4D6D", width=2.5),
                                fill="tozeroy",
                                fillcolor="rgba(0,245,160,0.08)" if met["net_pnl"] >= 0 else "rgba(255,77,109,0.08)",
                            )
                        )
                        fig.add_hline(y=bt_init_cap, line_dash="dash", line_color="#6E85A3")
                        fig.update_layout(
                            template="plotly_dark", paper_bgcolor="#070B12", plot_bgcolor="#0D1522",
                            title=f"Exponential Equity Curve ({len(bt_leagues_sel)} Λίγκες • {len(bt_seasons_sel)} Σεζόν) | Αρχικό: €{bt_init_cap:,.0f} → Τελικό: €{met['final_bank']:,.2f}",
                            height=380, margin=dict(l=20, r=20, t=45, b=20),
                        )
                        st.plotly_chart(fig, use_container_width=True)
                        st.dataframe(t_df, use_container_width=True, hide_index=True)

    if run_audit_bt:
        if not bt_seasons_sel:
            st.warning("Διάλεξε τουλάχιστον 1 σεζόν.")
        else:
            with st.spinner("Ελέγχω όλα τα πρωταθλήματα ένα-ένα πάνω σε όλες τις επιλεγμένες σεζόν..."):
                audit_rows = []
                for lbl, code in FD_LEAGUES.items():
                    df_l = load_fd_multi_season(tuple(bt_seasons_sel), code)
                    if df_l is None or df_l.empty:
                        continue
                    _, _, m_l = run_strict_pit_backtest(
                        df_l,
                        strategy_mode=bt_strat,
                        min_prob_leg=bt_min_prob / 100.0,
                        min_dbl_odd=float(bt_odd_rng[0]),
                        max_dbl_odd=float(bt_odd_rng[1]),
                        min_edge=bt_min_edge / 100.0,
                        min_steam_drop=bt_min_steam / 100.0,
                        odds_source=bt_book,
                        initial_bankroll=bt_init_cap,
                        risk_pct=bt_risk_pct,
                        drawdown_brake=bt_dd_brake,
                        start_date=bt_start,
                        end_date=bt_end,
                    )
                    if m_l["bets"] > 0:
                        verdict = "✅ ΚΡΑΤΑ ΤΟ" if m_l["roi"] >= 2.0 else ("⚠️ ΟΡΙΑΚΟ" if m_l["roi"] >= -2.0 else "❌ ΚΟΨΕ ΤΟ")
                        audit_rows.append({
                            "Πρωτάθλημα": lbl,
                            "Trades": m_l["bets"],
                            "Win Rate %": m_l["win_rate"],
                            "Profit Factor": m_l["pf"],
                            "Τελικό Κεφάλαιο €": round(m_l["final_bank"], 2),
                            "Καθαρό €": m_l["net_pnl"],
                            "ROI %": m_l["roi"],
                            "Max DD %": m_l["max_dd"],
                            "Ετυμηγορία": verdict,
                        })
                if not audit_rows:
                    st.warning("Δεν βρέθηκαν δεδομένα για αυτές τις σεζόν/φίλτρα.")
                else:
                    df_aud = pd.DataFrame(audit_rows).sort_values("ROI %", ascending=False).reset_index(drop=True)
                    st.markdown(f"### 🏆 Κατάταξη Πρωταθλημάτων ({bt_strat} • Σεζόν: {', '.join(bt_seasons_sel)})")
                    st.dataframe(df_aud, use_container_width=True, hide_index=True)
