import numpy as np
import pandas as pd


def compute_fib_levels(swing_low: float, swing_high: float) -> dict:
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


def compute_ohlcv_orderflow_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """
    Zero-Lookahead Bar-level Order Flow Proxy from OHLCV:
      - buy_pressure (0..1): (close - low) / (high - low)  [measures absorption & buyer control]
      - bar_delta: volume * (2 * buy_pressure - 1)         [signed buying vs selling volume]
      - cvd: cumulative bar_delta
      - lower_wick_ratio: (min(open, close) - low) / (high - low) [absorption wick!]
    """
    d = df.copy()
    rng = (d["high"] - d["low"]).replace(0, np.nan)
    bp = ((d["close"] - d["low"]) / rng).fillna(0.5).clip(0.0, 1.0)
    body_low = np.minimum(d["open"], d["close"])
    lwick = ((body_low - d["low"]) / rng).fillna(0.0).clip(0.0, 1.0)
    d["buy_pressure"] = bp
    d["lower_wick_ratio"] = lwick
    d["bar_delta"] = d["volume"] * (2.0 * bp - 1.0)
    d["cvd"] = d["bar_delta"].cumsum()
    return d


def analyze_candles_and_wyckoff(df: pd.DataFrame, current_mc: float, current_price: float, ignore_mev_wicks: bool = True) -> dict:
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
    swing_low_price = float(pre_ath_df["low"].min()) if not pre_ath_df.empty else low_price
    if swing_low_price >= ath_price * 0.95:
        swing_low_price = min(low_price, ath_price * 0.15)

    ath_mc = ath_price * supply_est
    low_mc = swing_low_price * supply_est
    drawdown_pct = max(0.0, ((ath_price - current_price) / ath_price) * 100.0) if ath_price > 0 else 0.0

    vols = df["volume"].astype(float).values
    peak_vol = float(np.percentile(vols, 95)) if len(vols) >= 5 else float(np.max(vols))
    recent_n = max(3, min(12, len(vols) // 5))
    recent_vol = float(np.mean(vols[-recent_n:])) if len(vols) >= recent_n else float(np.mean(vols))
    vol_ratio = (recent_vol / peak_vol) if peak_vol > 0 else 1.0

    if 38 <= drawdown_pct <= 80 and vol_ratio <= 0.45:
        wyckoff_state = "QUIET ACCUMULATION (Χαμηλός όγκος στο dip — Ιδανικό Wyckoff)"
    elif 38 <= drawdown_pct <= 82 and vol_ratio <= 0.70:
        wyckoff_state = "MODERATE ACCUMULATION (Υποχωρεί ο όγκος — Έτοιμο για Order Flow trigger)"
    elif drawdown_pct < 30 and vol_ratio >= 0.70:
        wyckoff_state = "HYPE / DISTRIBUTION RISK (Κοντά σε ATH — ΜΗΝ ΚΑΝΕΙΣ FOMO)"
    elif drawdown_pct > 85:
        wyckoff_state = "CAPITULATION / DEEP BLEED (>85% πτώση)"
    else:
        wyckoff_state = "TRANSITION / CHOP (Αναμονή για καθαρό dip 40%–70%)"

    return {
        "valid": True,
        "ath_price": ath_price,
        "low_price": swing_low_price,
        "ath_mc": ath_mc,
        "low_mc": low_mc,
        "drawdown_pct": drawdown_pct,
        "vol_compression_ratio": vol_ratio,
        "wyckoff_state": wyckoff_state,
        "fibs_mc": compute_fib_levels(low_mc, ath_mc),
        "fibs_price": compute_fib_levels(swing_low_price, ath_price),
    }


def score_early_migrated_setup(
    ath_mc: float,
    current_mc: float,
    drawdown_pct: float,
    vol_compression_ratio: float,
    liquidity_usd: float,
    age_hours: float,
    buys_24h: int,
    sells_24h: int,
    vol_24h: float,
) -> dict:
    score = 0
    reasons = []

    if liquidity_usd >= 25_000 and current_mc >= 50_000:
        score += 25
        reasons.append("✅ Migrated & Liquid: Καθαρό post-bond pool με υγιή ρευστότητα.")
    elif liquidity_usd >= 12_000 and current_mc >= 30_000:
        score += 15
        reasons.append("⚠️ Early Migrated: Οριακή ρευστότητα.")
    else:
        score += 5
        reasons.append("❌ Micro/Pre-Bond Risk: Πολύ χαμηλή ρευστότητα.")

    if 40 <= drawdown_pct <= 78:
        score += 30
        stage = "🎯 POST-BUNDLE DIP (40%–78% Range)"
        reasons.append(f"✅ Bundle Selloff Done: -{drawdown_pct:.1f}% από το 1ο ATH — ζώνη 2nd leg!")
    elif 25 <= drawdown_pct < 40:
        score += 18
        stage = "⏳ EARLY PULLBACK (Περίμενε 40%–70%)"
        reasons.append(f"⏳ Drawdown -{drawdown_pct:.1f}% — περίμενε βαθύτερο flush.")
    elif drawdown_pct < 25:
        score += 10
        stage = "🔥 BREAKOUT / FOMO"
        reasons.append(f"⚠️ Μόνο -{drawdown_pct:.1f}% από ATH.")
    else:
        score += 4
        stage = "💀 DEEP BLEED (>78%)"
        reasons.append(f"❌ Drawdown -{drawdown_pct:.1f}% — πιθανό rug/vamp.")

    turnover = (vol_24h / current_mc) if current_mc > 0 else 0.0
    if sells_24h >= 20 and buys_24h >= 25 and turnover >= 0.5:
        score += 25
        reasons.append(f"✅ Organic Activity: {buys_24h} buys / {sells_24h} sells, Vol/MC={turnover:.1f}x.")
    elif sells_24h >= 8 and buys_24h >= 10:
        score += 16
        reasons.append(f"⚠️ Moderate Activity: {buys_24h} buys / {sells_24h} sells (≥8 sells).")
    else:
        score += 2
        reasons.append(f"❌ Low Sells ({sells_24h}).")

    if 0.5 <= age_hours <= 72:
        score += 12
    elif age_hours <= 168:
        score += 7
    else:
        score += 3

    if vol_compression_ratio <= 0.60 and drawdown_pct >= 40:
        score += 8
    elif vol_compression_ratio <= 0.85:
        score += 4

    score = max(0, min(100, score))
    if score >= 75 and 40 <= drawdown_pct <= 78:
        verdict = "🐣 EARLY SNIPER (POST-BUNDLE A+)"
    elif score >= 60:
        verdict = "⏳ EARLY WATCHLIST"
    else:
        verdict = "🚫 SKIP (PVP / RISK)"

    return {"score": score, "stage": stage, "verdict": verdict, "reasons": reasons}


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
    whale_net_delta_usd: float = 0.0,
) -> dict:
    reasons = []
    if ath_mc >= 20_000_000:
        score_a = 25
        reasons.append("✅ A (ATH): >$20M ATH — Meta Setter.")
    elif ath_mc >= 10_000_000:
        score_a = 22
        reasons.append("✅ A (ATH): $10M–$20M ATH — Δυνατό Wave 1/2.")
    elif ath_mc >= 4_000_000:
        score_a = 18
        reasons.append("✅ A (ATH): $4M–$10M ATH — Καθαρή ζώνη Tyrelle.")
    elif ath_mc >= 1_000_000:
        score_a = 13
        reasons.append("⚠️ A (ATH): $1M–$4M ATH — Wave 1 microcosm.")
    else:
        score_a = 4
        reasons.append("❌ A (ATH): <$1M ATH.")

    score_p = 10
    if smart_money_status == "Accumulating (Nansen Green / Divergence)":
        score_p += 12
    elif smart_money_status == "Holding Strong (No Major Outflows)":
        score_p += 8
    elif smart_money_status == "Distributing / Exiting (Nansen Red)":
        score_p -= 10
    else:
        if whale_net_delta_usd > 5_000:
            score_p += 8
            reasons.append(f"🐋 P (Order Flow): Θετικό Whale Net Delta (+${whale_net_delta_usd:,.0f})!")
        elif whale_net_delta_usd < -5_000:
            score_p -= 6
            reasons.append(f"🔴 P (Order Flow): Αρνητικό Whale Net Delta (${whale_net_delta_usd:,.0f}).")

    if liquidity_usd >= 100_000 and current_mc >= 100_000:
        score_p += 3
    elif liquidity_usd < 30_000 or current_mc < 100_000:
        score_p -= 5
    if not fits_meta:
        score_p -= 6
    score_p = max(0, min(25, score_p))

    if 40 <= drawdown_pct <= 75:
        score_e = 25
        zone_label = "WAVE-1 PULLBACK ZONE (40%–75%)"
        reasons.append(f"✅ E (Pullback): Drawdown -{drawdown_pct:.1f}% — Ακριβώς στο Wave-1 Dip Range!")
    elif 75 < drawdown_pct <= 85:
        score_e = 17
        zone_label = "DEEP VALUE (75%–85%)"
    elif 28 <= drawdown_pct < 40:
        score_e = 14
        zone_label = "APPROACHING DIP (28%–40%)"
    elif drawdown_pct < 28:
        score_e = 5
        zone_label = "TOO HIGH / FOMO ZONE"
    else:
        score_e = 3
        zone_label = "BROKEN STRUCTURE (>85%)"

    if vol_compression_ratio <= 0.35 and drawdown_pct >= 40:
        score_x = 25
    elif vol_compression_ratio <= 0.65 and drawdown_pct >= 35:
        score_x = 18
    elif vol_compression_ratio <= 0.85:
        score_x = 11
    else:
        score_x = 5

    total_score = score_a + score_p + score_e + score_x
    if smart_money_status == "Distributing / Exiting (Nansen Red)":
        verdict = "⛔ AVOID — SMART MONEY EXITING"
    elif total_score >= 76 and 40 <= drawdown_pct <= 82:
        verdict = "🎯 SNIPER ENTRY (APEX A+)"
    elif total_score >= 60:
        verdict = "⏳ WATCHLIST — CHECK ORDER FLOW"
    else:
        verdict = "🚫 PASS / WAIT"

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
    portfolio_usd: float,
    risk_per_trade_usd: float,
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
    elif "0.618" in entry_style:
        avg_entry_mc = f618
    elif "0.786" in entry_style:
        avg_entry_mc = f786
    else:
        avg_entry_mc = current_mc

    no_sl = "Χωρίς SL" in sl_mode or "No Stop" in sl_mode
    if no_sl:
        sl_mc = 0.0
        stop_pct = 100.0
    elif "Tight" in sl_mode:
        sl_mc = avg_entry_mc * 0.80
        stop_pct = 20.0
    elif "0.886" in sl_mode:
        sl_mc = f886 * 0.92
        stop_pct = max(5.0, ((avg_entry_mc - sl_mc) / avg_entry_mc) * 100.0)
    else:
        sl_mc = avg_entry_mc * 0.60
        stop_pct = 40.0

    raw_pos_usd = risk_per_trade_usd / (stop_pct / 100.0)
    pos_usd = min(raw_pos_usd, portfolio_usd * 0.15)
    actual_risk_usd = pos_usd * (stop_pct / 100.0)

    # Tyrelle 3-Wave + Permanent 25% Moonbag Plan
    tp1_mc = max(ath, avg_entry_mc * 2.5)
    tp2_mc = max(ext1618, avg_entry_mc * 5.0)
    tp3_mc = max(ext2618, avg_entry_mc * 15.0)
    tps = [
        {"TP": "TP1 (Initial / Wave 1 ATH)", "Level": "ATH / 2.5x", "Target MC ($)": tp1_mc, "Sell (%)": 25},
        {"TP": "TP2 (Tyrelle Wave 2 Main)", "Level": "1.618 / 5x", "Target MC ($)": tp2_mc, "Sell (%)": 50},
        {"TP": "💎 MOONBAG (Wave 3 Goliath)", "Level": "15x–1000x ($300M–$1B)", "Target MC ($)": tp3_mc, "Sell (%)": 25},
    ]
    mgmt_note = "🎯 Tyrelle 3-Wave + Moonbag: Βγάζεις 25% στο TP1 (free ride), 50% στο TP2 (75% σύνολο — ποτέ round-trip!) και κρατάς 25% MOONBAG για 50x–1000x ($300M–$1B)."
    if no_sl:
        mgmt_note += " | 🛡️ Χωρίς SL: Position = Max Risk σου."

    weighted_mult = sum((tp["Target MC ($)"] / avg_entry_mc) * (tp["Sell (%)"] / 100.0) for tp in tps)
    expected_profit_usd = pos_usd * (weighted_mult - 1.0)
    rr_ratio = expected_profit_usd / actual_risk_usd if actual_risk_usd > 0 else 0.0
    breakeven_winrate = (1.0 / (1.0 + rr_ratio)) * 100.0 if rr_ratio > 0 else 100.0

    return {
        "avg_entry_mc": avg_entry_mc,
        "sl_mc": sl_mc,
        "no_sl": no_sl,
        "stop_pct": stop_pct,
        "position_usd": pos_usd,
        "actual_risk_usd": actual_risk_usd,
        "tps": tps,
        "weighted_mult": weighted_mult,
        "expected_profit_usd": expected_profit_usd,
        "rr_ratio": rr_ratio,
        "breakeven_winrate": breakeven_winrate,
        "mgmt_note": mgmt_note,
    }


def evaluate_early_diamond(
    eh_sc: dict,
    safety: dict,
    max_top10_pct: float = 35.0,
    max_insiders_pct: float = 10.0,
    min_early_score: int = 65,
) -> dict:
    """
    Strict Diamond Gate for Early Hunter (Migrated / Post-Bond):
    Combines RugCheck (Solana) / GoPlus (BSC) on-chain security + Early Hunter score.
    Returns is_diamond (bool), safety_badge, and exact rejection/pass reasons.
    """
    reasons = list(eh_sc.get("reasons", []))
    score = int(eh_sc.get("score", 0))
    fail_reasons = []

    if not safety or not safety.get("ok"):
        fail_reasons.append("❌ RugCheck/GoPlus: Δεν επαληθεύτηκε το contract.")
        return {
            "is_diamond": False,
            "diamond_score": max(0, score - 20),
            "safety_badge": "⚠️ UNVERIFIED",
            "fail_reasons": fail_reasons,
            "reasons": reasons + fail_reasons,
        }

    if not safety.get("safe_flag_1", False):
        fail_reasons.append(f"❌ {safety.get('safe_flag_1_lbl', 'Flag 1')}: FAIL (Κίνδυνος Mint/Honeypot!)")
    if not safety.get("safe_flag_2", False):
        fail_reasons.append(f"❌ {safety.get('safe_flag_2_lbl', 'Flag 2')}: FAIL (Κίνδυνος Freeze/Mintable!)")

    top10 = float(safety.get("top10_pct", 100.0))
    insiders = float(safety.get("insiders_pct", 100.0))
    if top10 > max_top10_pct:
        fail_reasons.append(f"❌ Top 10 Holders = {top10:.1f}% (> {max_top10_pct:.0f}% όριο)")
    if insiders > max_insiders_pct:
        fail_reasons.append(f"❌ Insiders/Creator = {insiders:.1f}% (> {max_insiders_pct:.0f}% όριο)")

    risks = safety.get("risks") or []
    critical_words = ("honeypot", "danger", "rug", "freeze", "mint", "unlocked", "high tax", "copycat")
    crit_hits = [rk for rk in risks if any(w in rk.lower() for w in critical_words)]
    if crit_hits:
        fail_reasons.append("❌ RugCheck/GoPlus Risks: " + ", ".join(crit_hits[:3]))

    if score < min_early_score:
        fail_reasons.append(f"❌ Early Score = {score}/100 (< {min_early_score})")

    is_diamond = len(fail_reasons) == 0
    if is_diamond:
        safety_badge = f"💎 SAFE (Top10 {top10:.0f}%)"
        reasons.append(f"💎 RUGCHECK PASSED: Top10={top10:.1f}%, Insiders={insiders:.1f}%, LP Lock={safety.get('lp_locked_pct', 0):.0f}%.")
        diamond_score = min(100, score + 10)
    else:
        safety_badge = "🚫 REJECTED"
        diamond_score = max(0, score - 25)

    return {
        "is_diamond": is_diamond,
        "diamond_score": diamond_score,
        "safety_badge": safety_badge,
        "fail_reasons": fail_reasons,
        "reasons": reasons + fail_reasons,
    }
