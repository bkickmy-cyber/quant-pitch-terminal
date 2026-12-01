import requests
import pandas as pd
import numpy as np
import streamlit as st

HEADERS = {"User-Agent": "Mozilla/5.0 (TyrelleApexTerminal/3.0)"}


@st.cache_data(ttl=45, show_spinner=False)
def fetch_pool_trades_geckoterminal(pair_address: str, min_usd: float = 0.0) -> pd.DataFrame:
    """
    100% FREE On-Chain Solana Swap Tape via GeckoTerminal Public Trades API (no API key).
    Returns up to ~300 most recent swaps with timestamp, side (buy/sell), USD volume, and wallet address.
    """
    if not pair_address:
        return pd.DataFrame()
    url = (
        f"https://api.geckoterminal.com/api/v2/networks/solana/pools/{pair_address}/trades"
        f"?trade_volume_in_usd_greater_than={min_usd}"
    )
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return pd.DataFrame()
        items = r.json().get("data", [])
        if not items:
            return pd.DataFrame()
        rows = []
        for it in items:
            a = it.get("attributes", {})
            vol_usd = float(a.get("volume_in_usd") or 0.0)
            kind = str(a.get("kind") or "").lower()
            if kind not in ("buy", "sell") or vol_usd <= 0:
                continue
            rows.append(
                {
                    "time": pd.to_datetime(a.get("block_timestamp"), utc=True).tz_convert(None),
                    "kind": kind,
                    "volume_usd": vol_usd,
                    "signed_usd": vol_usd if kind == "buy" else -vol_usd,
                    "wallet": a.get("tx_from_address") or "",
                    "tx_hash": a.get("tx_hash") or "",
                }
            )
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
        df["cvd_usd"] = df["signed_usd"].cumsum()
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=120, show_spinner=False)
def fetch_rugcheck_safety(ca: str) -> dict:
    """
    100% FREE On-Chain Solana Security & Top Holder Concentration via RugCheck.xyz public API.
    """
    if not ca:
        return {"ok": False}
    try:
        r = requests.get(f"https://api.rugcheck.xyz/v1/tokens/{ca}/report", headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return {"ok": False}
        data = r.json()
        score = data.get("score_normalised") or data.get("score") or 0
        top_holders = data.get("topHolders") or []
        # Exclude Raydium/LP vaults where possible using insider/known accounts
        top10_pct = sum(float(h.get("pct") or 0.0) for h in top_holders[:10])
        insiders_pct = sum(float(h.get("pct") or 0.0) for h in top_holders if h.get("insider"))
        risks = [rk.get("name", "") for rk in (data.get("risks") or [])[:5]]
        mint_auth = data.get("token", {}).get("mintAuthority")
        freeze_auth = data.get("token", {}).get("freezeAuthority")
        markets = data.get("markets") or []
        lp_locked_pct = 0.0
        if markets:
            lp_locked_pct = float(markets[0].get("lp", {}).get("lpLockedPct") or 0.0)

        return {
            "ok": True,
            "score": score,
            "top10_pct": round(top10_pct, 2),
            "insiders_pct": round(insiders_pct, 2),
            "lp_locked_pct": round(lp_locked_pct, 1),
            "mint_revoked": mint_auth is None,
            "freeze_revoked": freeze_auth is None,
            "risks": risks,
        }
    except Exception:
        return {"ok": False}


def analyze_order_flow(
    trades_df: pd.DataFrame,
    whale_threshold_usd: float = 1000.0,
    tracked_wallets: dict | None = None,
) -> dict:
    """
    Splits live on-chain swap tape into:
      - Total Order Flow (Buy/Sell/Net Delta)
      - Whale / Smart-Size Flow (>= whale_threshold_usd)
      - Retail Flow (< whale_threshold_usd)
      - Top Active Wallets Leaderboard
      - Exact Matches against user's imported Nansen/GMGN Smart Money CSV wallets
    """
    if trades_df is None or trades_df.empty:
        return {
            "has_data": False,
            "verdict": "Χωρίς live trades data",
            "total_buys_usd": 0.0,
            "total_sells_usd": 0.0,
            "net_delta_usd": 0.0,
            "buy_pressure_pct": 50.0,
            "whale_buys_usd": 0.0,
            "whale_sells_usd": 0.0,
            "whale_net_delta_usd": 0.0,
            "retail_net_delta_usd": 0.0,
            "whale_count": 0,
            "top_wallets": pd.DataFrame(),
            "smart_hits": pd.DataFrame(),
        }

    tracked = tracked_wallets or {}

    buys = trades_df[trades_df["kind"] == "buy"]
    sells = trades_df[trades_df["kind"] == "sell"]
    total_buys = float(buys["volume_usd"].sum())
    total_sells = float(sells["volume_usd"].sum())
    total_vol = total_buys + total_sells
    net_delta = total_buys - total_sells
    buy_pct = (total_buys / total_vol) * 100.0 if total_vol > 0 else 50.0

    whales = trades_df[trades_df["volume_usd"] >= whale_threshold_usd]
    retail = trades_df[trades_df["volume_usd"] < whale_threshold_usd]

    w_buys = float(whales[whales["kind"] == "buy"]["volume_usd"].sum())
    w_sells = float(whales[whales["kind"] == "sell"]["volume_usd"].sum())
    w_net = w_buys - w_sells

    r_net = float(retail["signed_usd"].sum())

    # Order Flow Divergence Verdict (Tyrelle / Sol Order Flow Logic)
    if w_net > whale_threshold_usd * 2 and r_net < 0:
        verdict = "🐋 SMART ABSORPTION (Φάλαινες αγοράζουν ενώ το Retail πουλάει!)"
    elif w_net > whale_threshold_usd * 2:
        verdict = "🟢 WHALE ACCUMULATION (Καθαρή εισροή μεγάλων πορτοφολιών)"
    elif w_net < -whale_threshold_usd * 2 and r_net > 0:
        verdict = "🔴 WHALE DISTRIBUTION (Φάλαινες ξεφορτώνουν πάνω στο Retail FOMO!)"
    elif w_net < -whale_threshold_usd * 2:
        verdict = "⚠️ WHALE OUTFLOWS (Εκροές μεγάλων πορτοφολιών)"
    else:
        verdict = "⚪ BALANCED / CHOP (Ισορροπημένο Order Flow)"

    # Group by wallet to build Top Active Wallets table
    grp = (
        trades_df[trades_df["wallet"] != ""]
        .groupby("wallet")
        .agg(
            Trades=("volume_usd", "count"),
            Buys_USD=("signed_usd", lambda s: float(s[s > 0].sum())),
            Sells_USD=("signed_usd", lambda s: float(abs(s[s < 0].sum()))),
            Net_USD=("signed_usd", "sum"),
        )
        .reset_index()
    )
    if not grp.empty:
        grp["Tag"] = grp["wallet"].apply(lambda w: tracked.get(w, "🐋 Whale" if abs(grp.loc[grp["wallet"] == w, "Net_USD"].values[0]) >= whale_threshold_usd else "Trader"))
        grp["GMGN Wallet"] = grp["wallet"].apply(lambda w: f"https://gmgn.ai/sol/address/{w}")
        grp = grp.sort_values("Net_USD", ascending=False).reset_index(drop=True)

    # Smart Money Watchlist Hits
    if tracked:
        smart_hits = trades_df[trades_df["wallet"].isin(tracked.keys())].copy()
        if not smart_hits.empty:
            smart_hits["Label"] = smart_hits["wallet"].map(tracked)
    else:
        smart_hits = pd.DataFrame()

    return {
        "has_data": True,
        "verdict": verdict,
        "total_buys_usd": total_buys,
        "total_sells_usd": total_sells,
        "net_delta_usd": net_delta,
        "buy_pressure_pct": buy_pct,
        "whale_buys_usd": w_buys,
        "whale_sells_usd": w_sells,
        "whale_net_delta_usd": w_net,
        "retail_net_delta_usd": r_net,
        "whale_count": len(whales),
        "top_wallets": grp,
        "smart_hits": smart_hits,
    }


def parse_smart_wallets_input(uploaded_file=None, pasted_text: str = "") -> dict:
    """
    Parses a Nansen AI / GMGN exported CSV or pasted list of Solana wallet addresses.
    Returns {wallet_address: label}.
    """
    wallets = {}
    if uploaded_file is not None:
        try:
            df = pd.read_csv(uploaded_file)
            addr_col = None
            label_col = None
            for c in df.columns:
                cl = c.lower()
                if any(k in cl for k in ("address", "wallet", "trader")):
                    addr_col = c
                if any(k in cl for k in ("label", "name", "tag", "pnl")):
                    label_col = c
            if addr_col:
                for _, row in df.iterrows():
                    w = str(row[addr_col]).strip()
                    if 30 <= len(w) <= 46:
                        lbl = str(row[label_col]).strip() if label_col else "⭐ Smart Money"
                        wallets[w] = f"⭐ {lbl}"
        except Exception:
            pass

    if pasted_text:
        for line in pasted_text.splitlines():
            parts = [p.strip() for p in line.replace(",", " ").split() if p.strip()]
            if not parts:
                continue
            w = parts[0]
            if 30 <= len(w) <= 46:
                lbl = " ".join(parts[1:]) if len(parts) > 1 else "Tracked Smart Wallet"
                wallets[w] = f"⭐ {lbl}"

    return wallets
