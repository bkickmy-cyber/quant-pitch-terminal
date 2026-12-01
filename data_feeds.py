import requests
import pandas as pd
import numpy as np
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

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

ESPN_TO_ODDS_API = {
    "gre.1": "soccer_greece_super_league",
    "eng.1": "soccer_epl",
    "eng.2": "soccer_efl_champ",
    "esp.1": "soccer_spain_la_liga",
    "ita.1": "soccer_italy_serie_a",
    "ger.1": "soccer_germany_bundesliga",
    "fra.1": "soccer_france_ligue_one",
    "uefa.champions": "soccer_uefa_champs_league",
    "uefa.europa": "soccer_uefa_europa_league",
    "uefa.europa.conf": "soccer_uefa_europa_conference_league",
    "tur.1": "soccer_turkey_super_league",
    "ned.1": "soccer_netherlands_eredivisie",
    "por.1": "soccer_portugal_primeira_liga",
}

NEGATIVE_NEWS_KEYWORDS = [
    "injury", "injured", "out for", "suspended", "red card", "doubtful", "ruled out",
    "misses", "sidelined", "hamstring", "acl", "surgery", "ban",
    "sacked", "fired", "resign", "crisis", "unpaid", "strike", "protest", "rotated",
    "investigation", "match fixing", "fixing", "allegations", "sanction", "points deduction",
    "τραυματισμ", "εκτός αποστολής", "απουσίες", "τιμωρημέν", "απολύθ", "παραίτηση",
    "κρίση", "απλήρωτ", "ένταση", "πρόεδρος", "διαιτητ", "στημέν", "ύποπτ", "θλάση",
]

POSITIVE_NEWS_KEYWORDS = [
    "returns", "back in training", "fit to play", "boost", "unbeaten", "winning streak",
    "confident", "full squad", "key player back", "record win", "dominant",
    "επιστρέφει", "ετοιμοπόλεμ", "νίκη", "σερί", "αήττητ", "φορμαρισμέν", "πλήρης αποστολή",
]


def american_to_decimal(us_odd):
    """Convert American odds (e.g. -150, +220) to European decimal odds."""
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
    """Safely extract 1X2 decimal odds from ESPN odds block if present."""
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
    params = {}
    if date_str:
        params["dates"] = date_str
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

            # Extract W-D-L record summary if available
            def rec_str(c):
                recs = c.get("records", [])
                return recs[0].get("summary", "") if recs else ""

            matches.append(
                {
                    "event_id": ev.get("id"),
                    "league_label": league_label,
                    "league_slug": league_slug,
                    "date": ev.get("date", ""),
                    "state": state,  # 'in', 'pre', 'post'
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
                    "venue": comp.get("venue", {}).get("fullName", ""),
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
    """
    Fetch current league standings from ESPN public API (free, no key).
    Returns dict keyed by team_name.lower() and team_id with rank, games, gf, ga, pts, ppg.
    """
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
    """Heuristic Live Pressure Index (0-100) from Shots on Target, Total Shots, Corners, Possession."""
    sot = stats.get("shotsOnTarget", 0.0)
    shots = stats.get("totalShots", 0.0)
    corners = stats.get("wonCorners", 0.0)
    poss = stats.get("possessionPct", 50.0)
    raw = (sot * 8.0) + (shots * 2.5) + (corners * 3.5) + (max(poss - 50.0, 0.0) * 0.6)
    return float(np.clip(raw, 0, 100))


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
    """
    Fast RSS news scan for a single team to detect injury/crisis red flags or positive momentum.
    Returns dict: {neg_count, pos_count, top_flags, top_headline, net_impact}
    """
    lang = "el" if league_slug == "gre.1" else "en"
    q = f'"{team_name}" football OR injury OR lineup' if lang == "en" else f'"{team_name}" ποδόσφαιρο OR τραυματισμός OR αποστολή'
    items = fetch_google_news(q, lang=lang, max_items=6)
    neg_flags = []
    pos_flags = []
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
    # Net impact in [-0.14, +0.06] applied to expected goals lambda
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
