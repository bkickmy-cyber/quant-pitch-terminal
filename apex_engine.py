import numpy as np
import pandas as pd


def compute_fib_levels(swing_low: float, swing_high: float) -> dict:
    """
    Tyrelle Anderson-Brown Fibonacci Retracement & Extension Levels.
    Buy zones: 0.618, 0.786, 0.886 retracements from ATH.
    Sell/TP zones: 0.50 (caution), 1.00 (ATH retest), 1.618 (Primary TP), 2.618 (Parabolic TP).
    """
    if swing_high <= 0 or swing_high <= swing_low:
        return {}
    rng = swing_high - swing_low
    return {
        "ath": swing_high,
        "swing_low": swing_low,
        "fib_050": swing_high - 0.500 * rng,
        "fib_618": swing_high - 0.618 * rng,
        "fib_786": swing_high - 0.786 * rng,
        "fib_886": swing_high - 0.886 * rng,
        "ext_100": swing_high,
        "ext_1618": swing_low + 1.618 * rng,
        "ext_2618": swing_low + 2.618 * rng,
    }


def analyze_candles_and_wyckoff(df: pd.DataFrame, current_mc: float, current_price: float, ignore_mev_wicks: bool = True) -> dict:
    """
    Analyzes OHLCV candles to extract true ATH MC, drawdown %, Fib levels, and Wyckoff volume compression.
    """
    if df is None or df.empty or current_price <= 0 or current_mc <= 0:
        return {
            "valid": False,
            "ath_mc": current_mc,
            "low_mc": current_mc * 0.2,
            "drawdown_pct": 0.0,
            "vol_compression_ratio": 1.0,
            "wyckoff_state": "Άγνωστο (Χωρίς ιστορικά κεριά)",
            "fibs_mc": {},
            "fibs_price": {},
        }

    supply_est = current_mc / current_price

    if ignore_mev_wicks:
        body_highs = df[["open", "close"]].max(axis=1)
        ath_price = max(float(body_highs.max()), current_price)
        low_price = float(df[["open", "close"]].min(axis=1).min())
        ath_idx = body_highs.idxmax()
    else:
        ath_price = max(float(df["high"].max()), current_price)
        low_price = float(df["low"].min())
        ath_idx = df["high"].idxmax()

    pre_ath_df = df.loc[:ath_idx]
    if not pre_ath_df.empty:
        swing_low_price = float(pre_ath_df["low"].min())
    else:
        swing_low_price = low_price

    if swing_low_price >= ath_price * 0.95:
        swing_low_price = min(low_price, ath_price * 0.15)

    ath_mc = ath_price * supply_est
    low_mc = swing_low_price * supply_est
    drawdown_pct = ((ath_price - current_price) / ath_price) * 100.0 if ath_price > 0 else 0.0

    vols = df["volume"].astype(float).values
    peak_vol = float(np.percentile(vols, 95)) if len(vols) >= 5 else float(np.max(vols))
    recent_n = max(3, min(12, len(vols) // 5))
    recent_vol = float(np.mean(vols[-recent_n:])) if len(vols) >= recent_n else float(np.mean(vols))
    vol_ratio = (recent_vol / peak_vol) if peak_vol > 0 else 1.0

    if 55 <= drawdown_pct <= 88 and vol_ratio <= 0.35:
        wyckoff_state = "QUIET ACCUMULATION (Χαμηλός όγκος στο dip — Ιδανικό Wyckoff)"
    elif 55 <= drawdown_pct <= 88 and vol_ratio <= 0.65:
        wyckoff_state = "MODERATE ACCUMULATION (Υποχωρεί ο όγκος — Παρακολούθηση)"
    elif drawdown_pct < 30 and vol_ratio >= 0.70:
        wyckoff_state = "HYPE / DISTRIBUTION RISK (Υψηλός όγκος κοντά σε ATH — ΜΗΝ ΚΑΝΕΙΣ FOMO)"
    elif drawdown_pct > 88:
        wyckoff_state = "CAPITULATION / BROKEN FIB (>88.6% πτώση — Υψηλός κίνδυνος θανάτου)"
    else:
        wyckoff_state = "TRANSITION / CHOP (Αναμονή για καθαρό Fib επίπεδο)"

    fibs_mc = compute_fib_levels(low_mc, ath_mc)
    fibs_price = compute_fib_levels(swing_low_price, ath_price)

    return {
        "valid": True,
        "ath_price": ath_price,
        "low_price": swing_low_price,
        "ath_mc": ath_mc,
        "low_mc": low_mc,
        "drawdown_pct": drawdown_pct,
        "vol_compression_ratio": vol_ratio,
        "wyckoff_state": wyckoff_state,
        "fibs_mc": fibs_mc,
        "fibs_price": fibs_price,
    }


def classify_wave(ath_mc: float, age_days: float) -> str:
    if ath_mc >= 20_000_000:
        return "WAVE 2/3 — META SETTER ($20M+ ATH)"
    elif ath_mc >= 5_000_000:
        return "WAVE 1/2 — STRONG MID-CAP ($5M-$20M ATH)"
    elif ath_mc >= 1_000_000:
        return "WAVE 1 — MICROCOSM ($1M-$5M ATH)"
    else:
        return "MICRO-CAP / TRENCHES (<$1M ATH — Υψηλό ρίσκο rug)"


def score_apex_setup(
    ath_mc: float,
    current_mc: float,
    drawdown_pct: float,
    vol_compression_ratio: float,
    liquidity_usd: float,
    age_days: float,
    buys_24h: int,
    sells_24h: int,
    smart_money_status: str = "Neutral / Unchecked",
    fits_meta: bool = True,
) -> dict:
    reasons = []

    if ath_mc >= 20_000_000:
        score_a = 25
        reasons.append("✅ A (ATH): >$20M ATH — Meta Setter, πανίσχυρα Fib supports.")
    elif ath_mc >= 10_000_000:
        score_a = 22
        reasons.append("✅ A (ATH): $10M–$20M ATH — Πολύ δυνατό Wave 1/2 setup.")
    elif ath_mc >= 4_000_000:
        score_a = 18
        reasons.append("✅ A (ATH): $4M–$10M ATH — Καθαρή ζώνη Tyrelle για 618/786.")
    elif ath_mc >= 1_000_000:
        score_a = 13
        reasons.append("⚠️ A (ATH): $1M–$4M ATH — Wave 1 microcosm, αυξημένο ρίσκο.")
    else:
        score_a = 4
        reasons.append("❌ A (ATH): <$1M ATH — Αδύναμο Fib (πιθανό vamp/rug).")

    score_p = 10
    if smart_money_status == "Accumulating (Nansen Green / Divergence)":
        score_p += 12
        reasons.append("✅ P (Positioning): Smart Money συσσωρεύει στο dip (Nansen Divergence).")
    elif smart_money_status == "Holding Strong (No Major Outflows)":
        score_p += 8
        reasons.append("✅ P (Positioning): Smart Money κρατάει τη θέση (Supply Control).")
    elif smart_money_status == "Distributing / Exiting (Nansen Red)":
        score_p -= 10
        reasons.append("❌ P (Positioning): Smart Money πουλάει — ΚΙΝΔΥΝΟΣ exit liquidity!")
    else:
        reasons.append("ℹ️ P (Positioning): Έλεγξε το Nansen AI (δωρεάν για Solana) πριν μπεις.")

    if liquidity_usd >= 100_000 and current_mc >= 100_000:
        score_p += 3
    elif liquidity_usd < 30_000 or current_mc < 100_000:
        score_p -= 5
        reasons.append("⚠️ P (Liquidity): Χαμηλή ρευστότητα ή MC < $100K (πρόσεχε slippage).")

    if not fits_meta:
        score_p -= 6
        reasons.append("⚠️ Meta: Δεν ταιριάζει με το τρέχον Meta — ο Tyrelle αποφεύγει εκτός-Meta plays.")

    score_p = max(0, min(25, score_p))

    if 58 <= drawdown_pct <= 82:
        score_e = 25
        zone_label = "SNIPER ZONE (0.618 – 0.786 Fib)"
        reasons.append(f"✅ E (Fib Entry): Drawdown -{drawdown_pct:.1f}% — Ακριβώς στη ζώνη 0.618–0.786!")
    elif 82 < drawdown_pct <= 88.6:
        score_e = 17
        zone_label = "DEEP VALUE / LAST STAND (0.786 – 0.886 Fib)"
        reasons.append(f"⚠️ E (Fib Entry): Drawdown -{drawdown_pct:.1f}% — Ζώνη 0.886 (αυστηρό SL από κάτω).")
    elif 45 <= drawdown_pct < 58:
        score_e = 14
        zone_label = "APPROACHING 0.618 (Βάλε Limit Order)"
        reasons.append(f"⏳ E (Fib Entry): Drawdown -{drawdown_pct:.1f}% — Περίμενε το 0.618, μη βιάζεσαι.")
    elif drawdown_pct < 45:
        score_e = 5
        zone_label = "TOO HIGH / FOMO ZONE"
        reasons.append(f"❌ E (Fib Entry): Μόνο -{drawdown_pct:.1f}% από ATH — ΜΗΝ ΚΑΝΕΙΣ TOP BLAST!")
    else:
        score_e = 3
        zone_label = "BROKEN STRUCTURE (>88.6%)"
        reasons.append(f"❌ E (Fib Entry): -{drawdown_pct:.1f}% από ATH — Έσπασε το 0.886 (90% πάνε στο 0).")

    if vol_compression_ratio <= 0.30 and drawdown_pct >= 55:
        score_x = 25
        reasons.append(f"✅ X (Volume): Όγκος στο {vol_compression_ratio*100:.0f}% του peak — Ήσυχη Wyckoff συσσώρευση.")
    elif vol_compression_ratio <= 0.55 and drawdown_pct >= 50:
        score_x = 18
        reasons.append(f"✅ X (Volume): Όγκος στο {vol_compression_ratio*100:.0f}% του peak — Καλή συμπίεση.")
    elif vol_compression_ratio <= 0.80:
        score_x = 11
        reasons.append(f"⚠️ X (Volume): Όγκος στο {vol_compression_ratio*100:.0f}% — Ακόμα αρκετός θόρυβος.")
    else:
        score_x = 5
        reasons.append(f"❌ X (Volume): Πολύ υψηλός όγκος ({vol_compression_ratio*100:.0f}%) — Υψηλό volatility / scalpers.")

    if age_days < 0.5:
        score_a = max(0, score_a - 5)
        reasons.append("⚠️ Age: <12 ωρών — Νέο ζεύγος, κίνδυνος vamp/bundle (ο Tyrelle προτιμά 1–30 ημέρες).")

    total_score = score_a + score_p + score_e + score_x

    if smart_money_status == "Distributing / Exiting (Nansen Red)":
        verdict = "⛔ AVOID — SMART MONEY EXITING"
    elif total_score >= 78 and 58 <= drawdown_pct <= 88.6:
        verdict = "🎯 SNIPER ENTRY (APEX A+)"
    elif total_score >= 62 and drawdown_pct < 58:
        verdict = "⏳ WATCHLIST — SET LIMIT AT 0.618 / 0.786"
    elif total_score >= 60 and 58 <= drawdown_pct <= 88.6:
        verdict = "🟡 CONDITIONAL ENTRY (Verify Nansen First)"
    else:
        verdict = "🚫 PASS / WAIT (Negative EV)"

    return {
        "total_score": total_score,
        "score_a": score_a,
        "score_p": score_p,
        "score_e": score_e,
        "score_x": score_x,
        "zone_label": zone_label,
        "verdict": verdict,
        "reasons": reasons,
    }


def build_trade_plan(
    portfolio_sol: float,
    risk_per_trade_sol: float,
    sol_price_usd: float,
    fibs_mc: dict,
    current_mc: float,
    play_type: str,
    entry_style: str = "Ladder (40% @ 0.618 + 60% @ 0.786)",
    sl_mode: str = "Tight Stop (20% κάτω από Entry)",
) -> dict:
    if not fibs_mc or current_mc <= 0:
        return {}

    f618 = fibs_mc["fib_618"]
    f786 = fibs_mc["fib_786"]
    f886 = fibs_mc["fib_886"]
    ath = fibs_mc["ext_100"]
    ext1618 = fibs_mc["ext_1618"]
    ext2618 = fibs_mc["ext_2618"]

    if "0.618" in entry_style and "0.786" in entry_style:
        avg_entry_mc = 0.4 * f618 + 0.6 * f786
        entries = [
            {"Step": "Order 1 (40%)", "Level": "Fib 0.618", "Target MC ($)": f618, "Alloc (%)": 40},
            {"Step": "Order 2 (60%)", "Level": "Fib 0.786", "Target MC ($)": f786, "Alloc (%)": 60},
        ]
    elif "0.618" in entry_style:
        avg_entry_mc = f618
        entries = [{"Step": "Single Entry (100%)", "Level": "Fib 0.618", "Target MC ($)": f618, "Alloc (%)": 100}]
    elif "0.786" in entry_style:
        avg_entry_mc = f786
        entries = [{"Step": "Sniper Entry (100%)", "Level": "Fib 0.786", "Target MC ($)": f786, "Alloc (%)": 100}]
    else:
        avg_entry_mc = current_mc
        entries = [{"Step": "Market Entry (100%)", "Level": "Current MC", "Target MC ($)": current_mc, "Alloc (%)": 100}]

    if "Tight" in sl_mode:
        sl_mc = avg_entry_mc * 0.80
        stop_pct = 20.0
    elif "0.886" in sl_mode:
        sl_mc = f886 * 0.92
        stop_pct = max(5.0, ((avg_entry_mc - sl_mc) / avg_entry_mc) * 100.0)
    else:
        sl_mc = avg_entry_mc * 0.60
        stop_pct = 40.0

    raw_pos_sol = risk_per_trade_sol / (stop_pct / 100.0)
    max_pos_sol = portfolio_sol * 0.15
    pos_sol = min(raw_pos_sol, max_pos_sol)
    actual_risk_sol = pos_sol * (stop_pct / 100.0)

    if "Tweet" in play_type or "Small Trend" in play_type:
        tps = [
            {"TP": "TP1 (Γρήγορο Derisk)", "Level": "0.50 Fib / 2x", "Target MC ($)": max(fibs_mc["fib_050"], avg_entry_mc * 2.0), "Sell (%)": 50},
            {"TP": "TP2 (ATH Retest)", "Level": "ATH (1.00)", "Target MC ($)": ath, "Sell (%)": 40},
            {"TP": "TP3 (Moonbag)", "Level": "Fib 1.618", "Target MC ($)": ext1618, "Sell (%)": 10},
        ]
        mgmt_note = "⚡ Tweet/Trend Play: Τα trends πεθαίνουν γρήγορα. Πάρε γρήγορα κέρδη, ΜΗΝ παντρεύεσαι το bag."
    elif "Tech" in play_type or "Altcoin" in play_type:
        tps = [
            {"TP": "TP1 (Initial Out)", "Level": "ATH Retest (1.00)", "Target MC ($)": ath, "Sell (%)": 25},
            {"TP": "TP2 (Wave 2 Main)", "Level": "Fib 1.618", "Target MC ($)": ext1618, "Sell (%)": 50},
            {"TP": "TP3 (Wave 3 Goliath)", "Level": "Fib 2.618", "Target MC ($)": ext2618, "Sell (%)": 25},
        ]
        mgmt_note = "🚀 Tech / Launchpad / Alt Play: Έχει δυναμική 3 κυμάτων. Βγάλε 75% μέχρι το 1.618 (ποτέ round-trip!) και κράτα 25% moonbag για Wave 3 όσο το Smart Money δεν κάνει distribution."
    else:
        tps = [
            {"TP": "TP1 (Derisk)", "Level": "ATH Retest (1.00)", "Target MC ($)": ath, "Sell (%)": 30},
            {"TP": "TP2 (Main Target)", "Level": "Fib 1.618", "Target MC ($)": ext1618, "Sell (%)": 45},
            {"TP": "TP3 (Runner)", "Level": "Fib 2.618", "Target MC ($)": ext2618, "Sell (%)": 25},
        ]
        mgmt_note = "🔥 Viral Narrative / Meta Play: ΜΗΝ ανεβάζεις τα targets όταν ανεβαίνει το κερί! 75% έξω μέχρι το 1.618. Αν θες να ξαναμπείς, περίμενε νέο 70% dip."

    weighted_mult = sum((tp["Target MC ($)"] / avg_entry_mc) * (tp["Sell (%)"] / 100.0) for tp in tps)
    expected_profit_sol = pos_sol * (weighted_mult - 1.0)
    rr_ratio = expected_profit_sol / actual_risk_sol if actual_risk_sol > 0 else 0.0
    breakeven_winrate = (1.0 / (1.0 + rr_ratio)) * 100.0 if rr_ratio > 0 else 100.0

    return {
        "avg_entry_mc": avg_entry_mc,
        "sl_mc": sl_mc,
        "stop_pct": stop_pct,
        "position_sol": pos_sol,
        "position_usd": pos_sol * sol_price_usd,
        "actual_risk_sol": actual_risk_sol,
        "actual_risk_usd": actual_risk_sol * sol_price_usd,
        "entries": entries,
        "tps": tps,
        "weighted_mult": weighted_mult,
        "expected_profit_sol": expected_profit_sol,
        "expected_profit_usd": expected_profit_sol * sol_price_usd,
        "rr_ratio": rr_ratio,
        "breakeven_winrate": breakeven_winrate,
        "mgmt_note": mgmt_note,
    }
