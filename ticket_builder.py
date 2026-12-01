import numpy as np
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from engine.quant_model import dixon_coles_matrix, form_score
from engine.data_feeds import quick_team_news_signal

PICK_LABELS_GR = {
    "H": "1 (Νίκη Γηπεδούχου)",
    "D": "X (Ισοπαλία)",
    "A": "2 (Νίκη Φιλοξενούμενου)",
    "1X": "1X (Διπλή Ευκαιρία)",
    "X2": "X2 (Διπλή Ευκαιρία)",
    "O25": "Over 2.5 Γκολ",
    "U25": "Under 2.5 Γκολ",
    "O15": "Over 1.5 Γκολ",
    "BTTS": "Goal / Goal (BTTS)",
}


def _lookup_standing(standings_dict, team_id, team_name):
    if not standings_dict:
        return None
    if team_id and team_id in standings_dict:
        return standings_dict[team_id]
    low = team_name.lower()
    if low in standings_dict:
        return standings_dict[low]
    # Fuzzy partial match fallback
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


def _build_reason_gr(
    match, pick_code, odd, fair_odd, prob, edge_pct, lam_h, lam_a,
    h_st, a_st, h_news, a_news, odds_type
):
    """Build rich, specific Greek explanation ('ΓΙΑΤΙ') citing stats, form, news & motivation."""
    reasons = []
    hn, an = match["home_name"], match["away_name"]

    # 1. Quant / xG / Poisson explanation
    reasons.append(
        f"**Μαθηματικό Μοντέλο (Dixon-Coles):** Προβάλλει **{lam_h:.2f} – {lam_a:.2f} xG** "
        f"(πιθανότητα **{prob*100:.1f}%**, Δίκαιη Απόδοση **{fair_odd:.2f}** vs {odds_type} **{odd:.2f}** → Edge **{edge_pct:+.1f}%**)."
    )

    # 2. Standings & Attack/Defense numbers
    if h_st and a_st:
        reasons.append(
            f"**Στατιστικά Σεζόν:** {hn} (#{h_st['rank']}, {h_st['gf_pg']:.2f} γκολ υπέρ / {h_st['ga_pg']:.2f} κατά) "
            f"vs {an} (#{a_st['rank']}, {a_st['gf_pg']:.2f} υπέρ / {a_st['ga_pg']:.2f} κατά)."
        )

    # 3. Form & Momentum
    hf, af = match.get("home_form", ""), match.get("away_form", "")
    if hf or af:
        reasons.append(f"**Φόρμα Τελευταίων Αγώνων:** {hn} `{hf or '-'}` | {an} `{af or '-'}`.")

    # 4. Motivation / Table Context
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
        reasons.append("**Κίνητρο & Βαθμολογία:** " + " • ".join(m_notes) + ".")

    # 5. Latest News & Exogenous Factors ("Παράγοντες / Απουσίες")
    news_notes = []
    if h_news and h_news.get("neg_count", 0) > 0:
        news_notes.append(
            f"⚠️ {hn}: εντοπίστηκαν red flags ({', '.join(h_news['neg_flags'])})"
        )
    elif h_news and h_news.get("pos_count", 0) > 0:
        news_notes.append(
            f"✅ {hn}: θετικό κλίμα στα ρεπορτάζ ({', '.join(h_news['pos_flags'])})"
        )

    if a_news and a_news.get("neg_count", 0) > 0:
        news_notes.append(
            f"⚠️ {an}: εντοπίστηκαν red flags ({', '.join(a_news['neg_flags'])})"
        )
    elif a_news and a_news.get("pos_count", 0) > 0:
        news_notes.append(
            f"✅ {an}: θετικό κλίμα στα ρεπορτάζ ({', '.join(a_news['pos_flags'])})"
        )

    if news_notes:
        reasons.append("**Ειδήσεις & Παράγοντες:** " + " | ".join(news_notes) + ".")
    else:
        reasons.append("**Ειδήσεις & Παράγοντες:** Καθαρό ρεπορτάζ χωρίς έκτακτα red flags τραυματισμών/κρίσης.")

    return " ".join(reasons)


def analyze_daily_slate(matches, standings_map, scan_news=True, max_news_matches=14):
    """
    Evaluate all upcoming/live matches of the day using:
    1) Current League Standings (GF/GA, Rank, PPG)
    2) Recent Form Momentum
    3) Real-time Google News RSS Red-Flag & Sentiment scan (for top slate matches)
    4) Dixon-Coles Poisson Probability Matrix + Market Odd Comparison
    Returns list of analyzed match dicts with candidate picks.
    """
    # Prioritize upcoming ('pre') matches, include early live ('in') if slate is small
    active_matches = [m for m in matches if m["state"] in ("pre", "in")]
    if not active_matches:
        active_matches = matches[:20]

    # Parallel fast news scan for up to max_news_matches
    news_cache = {}
    if scan_news and active_matches:
        target_matches = active_matches[:max_news_matches]
        teams_to_scan = []
        for m in target_matches:
            teams_to_scan.append((m["home_name"], m["league_slug"]))
            teams_to_scan.append((m["away_name"], m["league_slug"]))
        unique_teams = list(dict.fromkeys(teams_to_scan))

        with ThreadPoolExecutor(max_workers=10) as ex:
            futs = {
                ex.submit(quick_team_news_signal, t_name, slug): t_name
                for (t_name, slug) in unique_teams
            }
            for f, t_name in futs.items():
                try:
                    news_cache[t_name] = f.result()
                except Exception:
                    news_cache[t_name] = {"neg_count": 0, "pos_count": 0, "neg_flags": [], "pos_flags": [], "headline": "", "net_impact": 0.0}

    analyzed_picks = []

    for m in active_matches:
        slug = m["league_slug"]
        st_dict = standings_map.get(slug, {})
        h_st = _lookup_standing(st_dict, m.get("home_id"), m["home_name"])
        a_st = _lookup_standing(st_dict, m.get("away_id"), m["away_name"])

        # Base League Average Goals
        avg_h = 1.48
        avg_a = 1.18

        if h_st and a_st:
            # Shrinkage toward league mean so early-season extremes don't explode
            k = 3.0
            h_gf = (h_st["gf_pg"] * h_st["gp"] + k * avg_h) / (h_st["gp"] + k)
            h_ga = (h_st["ga_pg"] * h_st["gp"] + k * avg_a) / (h_st["gp"] + k)
            a_gf = (a_st["gf_pg"] * a_st["gp"] + k * avg_a) / (a_st["gp"] + k)
            a_ga = (a_st["ga_pg"] * a_st["gp"] + k * avg_h) / (a_st["gp"] + k)

            lam_h = ((h_gf / avg_h) * (a_ga / avg_h) * avg_h) * 1.08
            lam_a = ((a_gf / avg_a) * (h_ga / avg_a) * avg_a) * 0.94
        else:
            lam_h = avg_h
            lam_a = avg_a

        # Form adjustment
        h_form_val = form_score(m.get("home_form", ""))
        a_form_val = form_score(m.get("away_form", ""))
        lam_h *= 1.0 + (h_form_val - 0.5) * 0.24 - (a_form_val - 0.5) * 0.10
        lam_a *= 1.0 + (a_form_val - 0.5) * 0.24 - (h_form_val - 0.5) * 0.10

        # News & Exogenous Factors adjustment
        h_news = news_cache.get(m["home_name"], {"neg_count": 0, "pos_count": 0, "neg_flags": [], "pos_flags": [], "headline": "", "net_impact": 0.0})
        a_news = news_cache.get(m["away_name"], {"neg_count": 0, "pos_count": 0, "neg_flags": [], "pos_flags": [], "headline": "", "net_impact": 0.0})
        lam_h *= (1.0 + h_news["net_impact"] - (a_news["net_impact"] * 0.4))
        lam_a *= (1.0 + a_news["net_impact"] - (h_news["net_impact"] * 0.4))

        # Baseline (pre-news/pre-form) probs to estimate market price when live bookmaker odd is missing
        base_probs = dixon_coles_matrix(
            ((h_st["gf_pg"] + a_st["ga_pg"]) / 2.0) if (h_st and a_st) else 1.42,
            ((a_st["gf_pg"] + h_st["ga_pg"]) / 2.0) if (h_st and a_st) else 1.15,
        )
        probs = dixon_coles_matrix(lam_h, lam_a)
        espn_ml = m.get("espn_ml", {})

        # Evaluate candidate markets for this match
        markets_eval = ["H", "D", "A", "1X", "X2", "O25", "U25", "BTTS"]
        for code in markets_eval:
            true_p = probs[code]
            if true_p <= 0.14 or true_p >= 0.88:
                continue
            fair_odd = 1.0 / true_p

            # Use live ESPN bookmaker odds if available for 1X2, else baseline market estimate with 5% overround
            if code in espn_ml and espn_ml[code]:
                mkt_odd = float(espn_ml[code])
                odds_type = "Live Odd"
            else:
                # Baseline market odd reflects league standings without our news+form edge (realistic 5% vig)
                base_p = max(0.08, min(0.90, base_probs[code]))
                mkt_odd = round(max(1.12, (1.0 / base_p) * 0.955), 2)
                odds_type = "Est. Odd"

            edge = (true_p * mkt_odd) - 1.0
            edge_pct = edge * 100.0

            # News alignment bonus: does the news support this pick?
            news_bonus = 0.0
            if code in ("H", "1X") and (a_news["neg_count"] > 0 or h_news["pos_count"] > 0):
                news_bonus += 8.0
            elif code in ("A", "X2") and (h_news["neg_count"] > 0 or a_news["pos_count"] > 0):
                news_bonus += 8.0
            elif code in ("O25", "BTTS") and (lam_h + lam_a >= 2.85):
                news_bonus += 6.0
            elif code == "U25" and (lam_h + lam_a <= 2.15):
                news_bonus += 6.0

            # Composite Confidence Score (0 - 99)
            conf_score = np.clip(
                (true_p * 62.0) + (max(edge_pct, -5.0) * 2.2) + news_bonus + (6.0 if (h_st and a_st) else 0.0),
                20.0,
                96.0,
            )

            reason = _build_reason_gr(
                m, code, mkt_odd, fair_odd, true_p, edge_pct,
                lam_h, lam_a, h_st, a_st, h_news, a_news, odds_type
            )

            analyzed_picks.append(
                {
                    "event_id": m["event_id"],
                    "league": m["league_label"],
                    "kickoff": m["detail"],
                    "state": m["state"],
                    "match": f"{m['home_name']} vs {m['away_name']}",
                    "home_name": m["home_name"],
                    "away_name": m["away_name"],
                    "pick_code": code,
                    "pick_label": PICK_LABELS_GR[code],
                    "odd": round(mkt_odd, 2),
                    "odds_type": odds_type,
                    "fair_odd": round(fair_odd, 2),
                    "prob_pct": round(true_p * 100.0, 1),
                    "edge_pct": round(edge_pct, 1),
                    "conf_score": round(float(conf_score), 1),
                    "exp_goals": probs["exp_total_goals"],
                    "likely_score": probs["likely_score"],
                    "news_flags": h_news["neg_count"] + a_news["neg_count"],
                    "reason": reason,
                }
            )

    return analyzed_picks


def _pick_unique_matches(candidates, n, min_odd=1.20, max_odd=10.0, allowed_codes=None, sort_key="conf_score", used_ids=None):
    """Select top N picks ensuring NO two legs come from the same football match."""
    used = set(used_ids) if used_ids else set()
    filtered = [
        c for c in candidates
        if c["odd"] >= min_odd
        and c["odd"] <= max_odd
        and (allowed_codes is None or c["pick_code"] in allowed_codes)
        and c["event_id"] not in used
    ]
    filtered.sort(key=lambda x: (x[sort_key], x["edge_pct"]), reverse=True)
    selected = []
    seen = set(used)
    for c in filtered:
        if c["event_id"] not in seen:
            selected.append(c)
            seen.add(c["event_id"])
        if len(selected) == n:
            break
    return selected


def build_daily_tickets(analyzed_picks):
    """
    Construct all requested daily betting products from analyzed picks:
    - Singles (Top Best Single Matches of the Day)
    - Δυάδα Ασφαλείας (Safe/Core Double)
    - Δυάδα Αξίας (Value Double)
    - Τριάδα Ημέρας (Balanced Treble)
    - Τριάδα Γκολ (Goals Treble: Over/Under/BTTS)
    - 🔥 ΔΕΛΤΙΟ ΦΩΤΙΑ (Best 3-4 high-conviction picks with juicy odds 1.70 - 3.10)
    - 🃏 ΔΕΛΤΙΟ ΤΖΟΚΕΡ (3-4 value bombs / high odds 2.40 - 6.00+)
    """
    if not analyzed_picks:
        return {}

    # Best single pick per unique match (highest composite score + positive edge preference)
    by_match = {}
    for p in analyzed_picks:
        eid = p["event_id"]
        rank_val = p["conf_score"] + max(p["edge_pct"], 0) * 1.3
        if eid not in by_match or rank_val > by_match[eid][0]:
            by_match[eid] = (rank_val, p)

    singles = [v[1] for v in sorted(by_match.values(), key=lambda x: x[0], reverse=True)]

    # 1. Δυάδα Ασφαλείας (High probability, odds 1.35 - 2.05)
    safe_double = _pick_unique_matches(
        analyzed_picks, n=2, min_odd=1.35, max_odd=2.05, sort_key="conf_score"
    )

    # 2. Δυάδα Αξίας (Value Double, odds 1.85 - 2.95, preferably different matches)
    safe_ids = {x["event_id"] for x in safe_double}
    value_double = _pick_unique_matches(
        analyzed_picks, n=2, min_odd=1.80, max_odd=2.95, sort_key="edge_pct", used_ids=safe_ids
    )
    if len(value_double) < 2:
        value_double = _pick_unique_matches(
            analyzed_picks, n=2, min_odd=1.75, max_odd=3.10, sort_key="edge_pct"
        )

    # 3. Τριάδα Ημέρας (Balanced 3-leg treble, odds 1.50 - 2.40)
    balanced_treble = _pick_unique_matches(
        analyzed_picks, n=3, min_odd=1.50, max_odd=2.45, sort_key="conf_score"
    )

    # 4. Τριάδα Γκολ (Over 2.5 / Under 2.5 / BTTS)
    goals_treble = _pick_unique_matches(
        analyzed_picks,
        n=3,
        min_odd=1.55,
        max_odd=2.50,
        allowed_codes={"O25", "U25", "BTTS"},
        sort_key="conf_score",
    )

    # 5. 🔥 ΔΕΛΤΙΟ ΦΩΤΙΑ (Best overall multi-factor picks with strong odds 1.75 - 3.20)
    # Score specifically rewards strong odds + edge + news backing
    fire_scored = []
    for p in analyzed_picks:
        if 1.75 <= p["odd"] <= 3.25 and p["prob_pct"] >= 38.0:
            fire_score = p["conf_score"] + (p["edge_pct"] * 2.0) + (p["news_flags"] * 4.5) + ((p["odd"] - 1.75) * 6.0)
            cp = dict(p)
            cp["fire_score"] = fire_score
            fire_scored.append(cp)
    fire_ticket = _pick_unique_matches(fire_scored, n=4, min_odd=1.75, max_odd=3.25, sort_key="fire_score")
    if len(fire_ticket) < 3:
        fire_ticket = _pick_unique_matches(analyzed_picks, n=3, min_odd=1.65, max_odd=3.40, sort_key="edge_pct")

    # 6. 🃏 ΔΕΛΤΙΟ ΤΖΟΚΕΡ (High-Odds Value Bombs: odds 2.45 - 6.50, positive/near-positive edge or news red flags)
    joker_scored = []
    for p in analyzed_picks:
        if 2.45 <= p["odd"] <= 6.50:
            joker_score = (p["edge_pct"] * 3.0) + (p["prob_pct"] * 0.65) + (p["news_flags"] * 5.0)
            cp = dict(p)
            cp["joker_score"] = joker_score
            joker_scored.append(cp)
    joker_ticket = _pick_unique_matches(joker_scored, n=3, min_odd=2.45, max_odd=6.50, sort_key="joker_score")
    if len(joker_ticket) < 2:
        joker_ticket = _pick_unique_matches(analyzed_picks, n=3, min_odd=2.20, max_odd=7.00, sort_key="edge_pct")

    def calc_total_odd(legs):
        if not legs:
            return 0.0
        prod = 1.0
        for l in legs:
            prod *= l["odd"]
        return round(prod, 2)

    return {
        "singles": singles,
        "safe_double": {"legs": safe_double, "total_odd": calc_total_odd(safe_double)},
        "value_double": {"legs": value_double, "total_odd": calc_total_odd(value_double)},
        "balanced_treble": {"legs": balanced_treble, "total_odd": calc_total_odd(balanced_treble)},
        "goals_treble": {"legs": goals_treble, "total_odd": calc_total_odd(goals_treble)},
        "fire_ticket": {"legs": fire_ticket, "total_odd": calc_total_odd(fire_ticket)},
        "joker_ticket": {"legs": joker_ticket, "total_odd": calc_total_odd(joker_ticket)},
    }
