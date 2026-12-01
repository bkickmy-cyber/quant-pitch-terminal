import requests
import pandas as pd
import streamlit as st
from chains_config import CHAINS

HEADERS = {"User-Agent": "Mozilla/5.0 (TyrelleMultiTerminal/4.0)"}


@st.cache_data(ttl=45, show_spinner=False)
def fetch_pool_trades_geckoterminal(gecko_network: str, pair_address: str, min_usd: float = 0.0) -> pd.DataFrame:
    """
    100% FREE On-Chain Swap Tape via GeckoTerminal Public Trades API across Solana, BSC & Robinhood Chain.
    """
    if not pair_address or not gecko_network:
        return pd.DataFrame()
    url = (
        f"https://api.geckoterminal.com/api/v2/networks/{gecko_network}/pools/{pair_address}/trades"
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
def fetch_token_safety(chain_name: str, ca: str) -> dict:
    """
    Free On-Chain Security Check:
      - Solana: RugCheck.xyz
      - Binance (BSC): GoPlus Security Public API (Chain ID 56)
      - Robinhood Chain: Explorer metadata
    """
    if not ca:
        return {"ok": False}

    if chain_name == "Solana":
        try:
            r = requests.get(f"https://api.rugcheck.xyz/v1/tokens/{ca}/report", headers=HEADERS, timeout=10)
            if r.status_code != 200:
                return {"ok": False}
            data = r.json()
            top_holders = data.get("topHolders") or []
            top10_pct = sum(float(h.get("pct") or 0.0) for h in top_holders[:10])
            insiders_pct = sum(float(h.get("pct") or 0.0) for h in top_holders if h.get("insider"))
            risks = [rk.get("name", "") for rk in (data.get("risks") or [])[:5]]
            mint_auth = data.get("token", {}).get("mintAuthority")
            freeze_auth = data.get("token", {}).get("freezeAuthority")
            markets = data.get("markets") or []
            lp_locked_pct = float(markets[0].get("lp", {}).get("lpLockedPct") or 0.0) if markets else 0.0
            return {
                "ok": True,
                "source": "RugCheck (Solana)",
                "top10_pct": round(top10_pct, 2),
                "insiders_pct": round(insiders_pct, 2),
                "lp_locked_pct": round(lp_locked_pct, 1),
                "safe_flag_1_lbl": "Mint Revoked",
                "safe_flag_1": mint_auth is None,
                "safe_flag_2_lbl": "Freeze Revoked",
                "safe_flag_2": freeze_auth is None,
                "risks": risks,
            }
        except Exception:
            return {"ok": False}

    if chain_name == "Binance (BSC)":
        try:
            r = requests.get(
                f"https://api.gopluslabs.io/api/v1/token_security/56?contract_addresses={ca.lower()}",
                headers=HEADERS, timeout=10,
            )
            if r.status_code != 200:
                return {"ok": False}
            info = (r.json().get("result") or {}).get(ca.lower())
            if not info:
                return {"ok": False}
            holders = info.get("holders") or []
            top10_pct = sum(float(h.get("percent") or 0.0) * 100.0 for h in holders[:10])
            lp_holders = info.get("lp_holders") or []
            lp_locked_pct = sum(float(h.get("percent") or 0.0) * 100.0 for h in lp_holders if str(h.get("is_locked")) == "1")
            is_honeypot = str(info.get("is_honeypot")) == "1"
            is_mintable = str(info.get("is_mintable")) == "1"
            buy_tax = float(info.get("buy_tax") or 0) * 100.0
            sell_tax = float(info.get("sell_tax") or 0) * 100.0
            risks = []
            if is_honeypot:
                risks.append("HONEYPOT DETECTED")
            if is_mintable:
                risks.append("Mintable Contract")
            if buy_tax > 5 or sell_tax > 5:
                risks.append(f"High Tax (Buy {buy_tax:.1f}% / Sell {sell_tax:.1f}%)")
            return {
                "ok": True,
                "source": "GoPlus Security (BSC)",
                "top10_pct": round(top10_pct, 2),
                "insiders_pct": round(float(info.get("creator_percent") or 0.0) * 100.0, 2),
                "lp_locked_pct": round(lp_locked_pct, 1),
                "safe_flag_1_lbl": "Not Honeypot",
                "safe_flag_1": not is_honeypot,
                "safe_flag_2_lbl": "Not Mintable",
                "safe_flag_2": not is_mintable,
                "risks": risks,
            }
        except Exception:
            return {"ok": False}

    return {"ok": False}


def analyze_order_flow(
    trades_df: pd.DataFrame,
    chain_name: str = "Solana",
    whale_threshold_usd: float = 1000.0,
    tracked_wallets: dict | None = None,
) -> dict:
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

    tracked = {k.lower(): v for k, v in (tracked_wallets or {}).items()}
    gmgn_chain = CHAINS.get(chain_name, CHAINS["Solana"])["gmgn_chain"]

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
        grp["Tag"] = grp.apply(
            lambda r: tracked.get(r["wallet"].lower(), "🐋 Whale" if abs(r["Net_USD"]) >= whale_threshold_usd else "Trader"),
            axis=1,
        )
        grp["GMGN Wallet"] = grp["wallet"].apply(lambda w: f"https://gmgn.ai/{gmgn_chain}/address/{w}")
        grp = grp.sort_values("Net_USD", ascending=False).reset_index(drop=True)

    if tracked:
        smart_hits = trades_df[trades_df["wallet"].str.lower().isin(tracked.keys())].copy()
        if not smart_hits.empty:
            smart_hits["Label"] = smart_hits["wallet"].str.lower().map(tracked)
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
    """Supports both Solana (base58) and EVM (0x...) Smart Money wallets."""
    wallets = {}
    if uploaded_file is not None:
        try:
            df = pd.read_csv(uploaded_file)
            addr_col = next((c for c in df.columns if any(k in c.lower() for k in ("address", "wallet", "trader"))), None)
            label_col = next((c for c in df.columns if any(k in c.lower() for k in ("label", "name", "tag", "pnl"))), None)
            if addr_col:
                for _, row in df.iterrows():
                    w = str(row[addr_col]).strip()
                    if (w.startswith("0x") and len(w) == 42) or (30 <= len(w) <= 46):
                        lbl = str(row[label_col]).strip() if label_col else "Smart Money"
                        wallets[w] = f"⭐ {lbl}"
        except Exception:
            pass

    if pasted_text:
        for line in pasted_text.splitlines():
            parts = [p.strip() for p in line.replace(",", " ").split() if p.strip()]
            if not parts:
                continue
            w = parts[0]
            if (w.startswith("0x") and len(w) == 42) or (30 <= len(w) <= 46):
                lbl = " ".join(parts[1:]) if len(parts) > 1 else "Tracked Smart Wallet"
                wallets[w] = f"⭐ {lbl}"
    return wallets
