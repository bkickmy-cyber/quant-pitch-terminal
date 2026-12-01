import requests
import pandas as pd
import streamlit as st

HEADERS = {"User-Agent": "Mozilla/5.0 (TyrelleMultiTerminal/5.0)"}

MAJORS = [
    ("BTCUSDT", "BTC", "Bitcoin"),
    ("ETHUSDT", "ETH", "Ethereum"),
    ("SOLUSDT", "SOL", "Solana"),
    ("BNBUSDT", "BNB", "BNB"),
    ("DOGEUSDT", "DOGE", "Dogecoin"),
    ("XRPUSDT", "XRP", "XRP"),
    ("LINKUSDT", "LINK", "Chainlink"),
]


@st.cache_data(ttl=60, show_spinner=False)
def fetch_majors_spot_radar() -> pd.DataFrame:
    """
    Fetches live Binance Futures Funding + Open Interest + 24h Spot Change for majors tracked on liquidate.fun.
    Produces an automatic Spot Buy / Flush Exhaustion alert status.
    """
    rows = []
    # 1. Premium index (funding + mark price)
    prem_map = {}
    try:
        r = requests.get("https://fapi.binance.com/fapi/v1/premiumIndex", headers=HEADERS, timeout=8)
        if r.status_code == 200:
            for item in r.json():
                prem_map[item.get("symbol")] = item
    except Exception:
        pass

    # 2. 24h Futures Ticker
    tick_map = {}
    try:
        r = requests.get("https://fapi.binance.com/fapi/v1/ticker/24hr", headers=HEADERS, timeout=8)
        if r.status_code == 200:
            for item in r.json():
                tick_map[item.get("symbol")] = item
    except Exception:
        pass

    for sym, short, name in MAJORS:
        pr = prem_map.get(sym, {})
        tk = tick_map.get(sym, {})
        mark = float(pr.get("markPrice") or tk.get("lastPrice") or 0.0)
        index = float(pr.get("indexPrice") or mark or 0.0)
        funding_8h = float(pr.get("lastFundingRate") or 0.0) * 100.0
        funding_yr = funding_8h * 3 * 365
        chg_24h = float(tk.get("priceChangePercent") or 0.0)
        low_24h = float(tk.get("lowPrice") or mark)
        high_24h = float(tk.get("highPrice") or mark)
        dist_from_high = ((high_24h - mark) / high_24h * 100.0) if high_24h > 0 else 0.0
        basis_pct = ((mark - index) / index * 100.0) if index > 0 else 0.0

        # Spot Buy Reversal Logic (aligned with liquidate.fun):
        # Negative funding + negative perp basis (spot trading above perp) + flush from 24h high = prime Spot Buy zone
        if funding_8h <= -0.005 and chg_24h <= -3.0:
            alert = "🟢 SPOT BUY ALERT (Long Flush + Neg Funding)"
        elif funding_8h <= 0.002 and dist_from_high >= 4.0 and basis_pct <= 0.0:
            alert = "🟡 WATCH SPOT BUY (Spot > Perp — Τσέκαρε Covered ≥1.05x)"
        elif funding_8h >= 0.03 and chg_24h >= 5.0:
            alert = "🔴 OVERHEATED LONGS (Κίνδυνος Long Flush — ΜΗΝ αγοράζεις)"
        else:
            alert = "⚪ NEUTRAL (Αναμονή για Liquidation Sweep)"

        rows.append(
            {
                "Asset": f"{short} ({name})",
                "Mark Price ($)": round(mark, 4 if mark < 10 else 2),
                "24h %": round(chg_24h, 2),
                "Από 24h High": f"-{dist_from_high:.1f}%",
                "Funding (8h)": f"{funding_8h:+.4f}%",
                "Funding (1yr)": f"{funding_yr:+.1f}%",
                "Perp vs Spot": f"{basis_pct:+.3f}%",
                "Spot Buy Radar": alert,
            }
        )
    return pd.DataFrame(rows)


def evaluate_liquidate_fun_signal(
    cluster_swept: bool,
    covered_ratio: float,
    spot_flow_positive: bool,
    coinbase_premium_positive: bool,
    sandbag_wall_below: bool,
    funding_negative: bool,
) -> dict:
    """
    Interactive decision scorer using exact Liquidate.fun board signals for Spot Buy execution.
    """
    pts = 0
    notes = []

    if cluster_swept:
        pts += 25
        notes.append("✅ Long Liquidation Cluster χτυπήθηκε (τα υπερμοχλευμένα longs καθάρισαν).")
    else:
        notes.append("⏳ Δεν έχει γίνει ακόμα sweep σε Long Cluster — περίμενε το flush.")

    if covered_ratio >= 1.05:
        pts += 30
        notes.append(f"✅ Covered = {covered_ratio:.2f}x (Πράσινο): Το order book απορροφά το liquidation — υψηλή πιθανότητα αντιστροφής!")
    elif covered_ratio >= 0.95:
        pts += 12
        notes.append(f"⚠️ Covered = {covered_ratio:.2f}x (Γκρι): Οριακή απορρόφηση.")
    else:
        pts -= 15
        notes.append(f"🔴 Covered = {covered_ratio:.2f}x (Κόκκινο): CASCADE RISK! Οι ρευστοποιήσεις τρώνε το book — ΜΗΝ πιάσεις το μαχαίρι!")

    if spot_flow_positive:
        pts += 15
        notes.append("✅ Spot Flow θετικό (αγοράζουν πραγματικό spot, όχι απλά perps).")
    if coinbase_premium_positive:
        pts += 10
        notes.append("✅ Coinbase Premium θετικό (US spot buyers πληρώνουν premium).")
    if sandbag_wall_below:
        pts += 10
        notes.append("✅ Sandbag Buy Wall ($8M+) από κάτω που κρατάει/γεμίζει.")
    if funding_negative:
        pts += 10
        notes.append("✅ Αρνητικό Funding (οι shorts πληρώνουν — καύσιμο για squeeze).")

    pts = max(0, min(100, pts))
    if covered_ratio < 0.95:
        verdict = "⛔ ΜΗΝ ΑΓΟΡΑΖΕΙΣ (CASCADE — Κόκκινο Covered)"
    elif pts >= 70:
        verdict = "🎯 ΙΣΧΥΡΟ SPOT BUY SIGNAL (Flush Absorbed)"
    elif pts >= 45:
        verdict = "🟡 WATCHLIST / ΜΙΚΡΟ SCALE-IN"
    else:
        verdict = "⚪ ΑΝΑΜΟΝΗ (Χωρίς ξεκάθαρο liquidation edge)"

    return {"score": pts, "verdict": verdict, "notes": notes}
