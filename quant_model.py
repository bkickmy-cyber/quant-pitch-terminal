import numpy as np
import pandas as pd
from scipy.stats import poisson


def dixon_coles_matrix(lam_h, lam_a, rho=-0.08, max_goals=8):
    """
    Dixon-Coles adjusted bivariate Poisson scoreline matrix.
    Returns exact probabilities for 1, X, 2, 1X, X2, O1.5, O2.5, U2.5, BTTS.
    """
    lam_h = float(np.clip(lam_h, 0.15, 4.8))
    lam_a = float(np.clip(lam_a, 0.15, 4.8))
    h_probs = poisson.pmf(np.arange(max_goals + 1), lam_h)
    a_probs = poisson.pmf(np.arange(max_goals + 1), lam_a)
    mat = np.outer(h_probs, a_probs)

    # Low-score correlation adjustment
    mat[0, 0] *= max(0.01, 1.0 - (lam_h * lam_a * rho))
    mat[0, 1] *= max(0.01, 1.0 + (lam_h * rho))
    mat[1, 0] *= max(0.01, 1.0 + (lam_a * rho))
    mat[1, 1] *= max(0.01, 1.0 - rho)
    mat = mat / mat.sum()

    p_home = float(np.tril(mat, -1).sum())
    p_draw = float(np.trace(mat))
    p_away = float(np.triu(mat, 1).sum())

    p_under15 = 0.0
    p_under25 = 0.0
    p_btts = 0.0
    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            tot = i + j
            if tot <= 1:
                p_under15 += mat[i, j]
            if tot <= 2:
                p_under25 += mat[i, j]
            if i >= 1 and j >= 1:
                p_btts += mat[i, j]

    # Most likely exact score
    best_idx = np.unravel_index(np.argmax(mat), mat.shape)
    likely_score = f"{best_idx[0]}-{best_idx[1]}"

    return {
        "H": p_home,
        "D": p_draw,
        "A": p_away,
        "1X": p_home + p_draw,
        "X2": p_away + p_draw,
        "O15": float(1.0 - p_under15),
        "O25": float(1.0 - p_under25),
        "U25": float(p_under25),
        "BTTS": float(p_btts),
        "NG": float(1.0 - p_btts),
        "likely_score": likely_score,
        "exp_total_goals": round(lam_h + lam_a, 2),
    }


def form_score(form_str):
    """Convert recent form string like 'WWDLW' to normalized score in [0, 1]."""
    if not form_str or not isinstance(form_str, str):
        return 0.5
    chars = [c.upper() for c in form_str if c.upper() in ("W", "D", "L")]
    if not chars:
        return 0.5
    # Weight most recent matches slightly heavier
    weights = np.linspace(0.7, 1.3, len(chars))
    pts = np.array([1.0 if c == "W" else (0.35 if c == "D" else 0.0) for c in chars])
    return float(np.sum(pts * weights) / np.sum(weights))


def run_point_in_time_backtest(
    df,
    strategy_mode="Quant Value (Poisson+DC)",
    market="1X2",
    min_edge=0.05,
    min_steam_drop=0.06,
    min_games=5,
    initial_bankroll=1000.0,
    sizing_mode="Quarter Kelly",
    flat_stake_pct=0.02,
    max_odd=5.5,
    odds_source="Market Max",
):
    """
    Strictly chronological Point-in-Time backtest (ZERO look-ahead bias).
    Every prediction at match t uses ONLY team history strictly BEFORE match t.
    """
    team_stats = {}
    league_hg_hist, league_ag_hist = [], []

    bankroll = initial_bankroll
    peak = initial_bankroll
    max_dd = 0.0
    trades = []
    equity_curve = [{"Date": df["DateParsed"].iloc[0], "Bankroll": bankroll}]

    def get_hist(team):
        if team not in team_stats:
            team_stats[team] = {
                "h_gf": [], "h_ga": [], "a_gf": [], "a_ga": [],
                "h_sot": [], "a_sot": [], "games": 0
            }
        return team_stats[team]

    for _, row in df.iterrows():
        ht, at = row["HomeTeam"], row["AwayTeam"]
        h_rec, a_rec = get_hist(ht), get_hist(at)

        # ---- STEP 1: PREDICT USING STRICTLY PRIOR DATA ----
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

            probs = dixon_coles_matrix(lam_h, lam_a)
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
                if strategy_mode == "Quant Value (Poisson+DC)":
                    if edge >= min_edge:
                        qualified.append(cand)
                elif strategy_mode == "Smart Money Steam (Dropping Odds)":
                    if steam_drop >= min_steam_drop:
                        qualified.append(cand)
                elif strategy_mode == "Hybrid: Quant + Smart Money":
                    if edge >= (min_edge * 0.5) and steam_drop >= min_steam_drop:
                        qualified.append(cand)

            if qualified and bankroll > 5:
                qualified.sort(key=lambda x: x[3] + x[4], reverse=True)
                side, odd, fair_p, edge, steam_drop, won = qualified[0]

                if sizing_mode == "Quarter Kelly":
                    eff_p = (
                        max(fair_p, (1.0 / odd) + 0.02)
                        if strategy_mode == "Smart Money Steam (Dropping Odds)"
                        else fair_p
                    )
                    kelly_f = max(0.0, ((eff_p * odd) - 1.0) / (odd - 1.0))
                    stake_frac = min(0.05, kelly_f * 0.25)
                    stake = max(bankroll * stake_frac, bankroll * 0.005)
                else:
                    stake = bankroll * flat_stake_pct

                pnl = stake * (odd - 1.0) if won else -stake
                bankroll += pnl
                peak = max(peak, bankroll)
                dd = (peak - bankroll) / peak if peak > 0 else 0.0
                max_dd = max(max_dd, dd)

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

        # ---- STEP 2: UPDATE HISTORY ONLY AFTER MATCH FINISHES ----
        hg, ag = float(row["FTHG"]), float(row["FTAG"])
        h_rec["h_gf"].append(hg)
        h_rec["h_ga"].append(ag)
        h_rec["games"] += 1
        a_rec["a_gf"].append(ag)
        a_rec["a_ga"].append(hg)
        a_rec["games"] += 1

        if "HST" in df.columns and pd.notna(row.get("HST")):
            h_rec["h_sot"].append(float(row["HST"]))
        if "AST" in df.columns and pd.notna(row.get("AST")):
            a_rec["a_sot"].append(float(row["AST"]))

        league_hg_hist.append(hg)
        league_ag_hist.append(ag)

    return pd.DataFrame(trades), pd.DataFrame(equity_curve), max_dd


def scan_historical_surebets(df):
    """Audit real Surebets (Arbitrage) across Market Max odds in historical dataset."""
    arbs = []
    if all(c in df.columns for c in ["MaxH", "MaxD", "MaxA"]):
        for _, r in df.iterrows():
            oh, od, oa = r["MaxH"], r["MaxD"], r["MaxA"]
            if pd.notna(oh) and pd.notna(od) and pd.notna(oa) and min(oh, od, oa) > 1.0:
                inv_sum = (1.0 / oh) + (1.0 / od) + (1.0 / oa)
                if inv_sum < 1.0:
                    roi = ((1.0 / inv_sum) - 1.0) * 100.0
                    arbs.append(
                        {
                            "Date": r["DateParsed"].strftime("%Y-%m-%d"),
                            "Match": f"{r['HomeTeam']} vs {r['AwayTeam']}",
                            "Market": "1X2",
                            "Max Odds": f"{oh:.2f} / {od:.2f} / {oa:.2f}",
                            "Margin %": round(inv_sum * 100, 2),
                            "Guaranteed Profit %": round(roi, 2),
                        }
                    )
    if all(c in df.columns for c in ["Max>2.5", "Max<2.5"]):
        for _, r in df.iterrows():
            oo, ou = r["Max>2.5"], r["Max<2.5"]
            if pd.notna(oo) and pd.notna(ou) and min(oo, ou) > 1.0:
                inv_sum = (1.0 / oo) + (1.0 / ou)
                if inv_sum < 1.0:
                    roi = ((1.0 / inv_sum) - 1.0) * 100.0
                    arbs.append(
                        {
                            "Date": r["DateParsed"].strftime("%Y-%m-%d"),
                            "Match": f"{r['HomeTeam']} vs {r['AwayTeam']}",
                            "Market": "Over/Under 2.5",
                            "Max Odds": f"O:{oo:.2f} / U:{ou:.2f}",
                            "Margin %": round(inv_sum * 100, 2),
                            "Guaranteed Profit %": round(roi, 2),
                        }
                    )
    return pd.DataFrame(arbs)
