import datetime
import os as _os
import sys as _sys
import time
import requests
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
from plotly.subplots import make_subplots

_APP_DIR = _os.path.dirname(_os.path.abspath(__file__))
if _APP_DIR not in _sys.path:
    _sys.path.insert(0, _APP_DIR)

st.set_page_config(
    page_title="TYRELLE 1000x MULTI-CHAIN TERMINAL",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp { background-color: #0b0e14; color: #e6edf3; }
    </style>
    """,
    unsafe_allow_html=True,
)

HEADERS = {"User-Agent": "Mozilla/5.0 (TyrelleTerminal/12.0)"}

CHAINS = {
    "Solana": {
        "short": "SOL",
        "badge": "🟣 SOL",
        "dexscreener_id": "solana",
        "gecko_network": "solana",
        "gmgn_chain": "sol",
        "nansen_chain": "solana",
        "native_wrapped": "So11111111111111111111111111111111111111112",
    },
    "Binance (BSC)": {
        "short": "BSC",
        "badge": "🟡 BSC",
        "dexscreener_id": "bsc",
        "gecko_network": "bsc",
        "gmgn_chain": "bsc",
        "nansen_chain": "bnb",
        "native_wrapped": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    },
    "Robinhood Chain": {
        "short": "HOOD",
        "badge": "🟢 ROBINHOOD",
        "dexscreener_id": "robinhood",
        "gecko_network": "robinhood",
        "gmgn_chain": "robinhood",
        "nansen_chain": "robinhood",
        "native_wrapped": "",
    },
}

DEXSCREENER_TO_CHAIN_NAME = {v["dexscreener_id"]: k for k, v in CHAINS.items()}

# Wrapped majors, LSTs, and stablecoins that should NEVER pollute memecoin scanners
EXCLUDED_BASE_SYMBOLS = {
    "SOL", "WSOL", "USDC", "USDT", "USD1", "USDS", "DAI", "BUSD", "FDUSD", "PYUSD", "TUSD",
    "WBNB", "BNB", "WETH", "ETH", "WBTC", "BTC", "CBBTC", "TBTC", "JLP", "MSOL", "JITOSOL",
    "BNSOL", "BSOL", "INF", "JUPSOL", "STETH", "WSTETH", "CAKE", "XRP", "ADA", "TRX",
}

HISTORIC_RUNNERS = {
    "Solana": [
        "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",  # BONK
        "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",  # WIF
        "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",  # POPCAT
        "9BB6NFEcjBCtnNLFko2FqVQBq8HHM13kCyYcdQbgpump",  # FARTCOIN
        "2qEHjDLDLbuBgRYvsxhc5D6uDWAivNFZGan56P1tpump",  # PNUT
        "63LfDmNb3MQ8mw9MtZ2To9bEA2M71kZUUGq5tiJxcqj9",  # GIGA
        "ED5nyyWEzpPPiWimP8vYm7sD7TD3LAt3Q3gRTWHzPJBY",  # MOODENG
        "CzLSujWBLFsSjncfkh59rUFqvafWcY5tzedWJSuypump",  # GOAT
        "2zMMhcVQEXDtdEjfvsFS7S7D5oUodfJHE8vd1gnBouau",  # PENGU
        "J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr",  # SPX
        "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk",  # USELESS
    ],
    "Binance (BSC)": [
        "0xfb5b838b6cfeedc2873ab27866079ac55363d37e",  # FLOKI
        "0xc748673057861a797275cd8a068abb95a902e8de",  # BABYDOGE
        "0x0df0587216a4a1bb7d5082fdc491d93d2dd4b413",  # CHEEMS
    ],
    "Robinhood Chain": [],
}

_OHLCV_CACHE: dict[tuple, tuple[float, pd.DataFrame]] = {}
_LAST_GECKO_REQ_TS = 0.0


def _gecko_get(url: str, timeout: int = 12) -> dict | None:
    """Rate-limit safe GET for GeckoTerminal (prevents HTTP 429)."""
    global _LAST_GECKO_REQ_TS
    for attempt in range(3):
        elapsed = time.time() - _LAST_GECKO_REQ_TS
        if elapsed < 0.45:
            time.sleep(0.45 - elapsed)
        _LAST_GECKO_REQ_TS = time.time()
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                time.sleep(2.0 * (attempt + 1))
                continue
            return None
        except Exception:
            time.sleep(0.5)
    return None


@st.cache_data(ttl=180, show_spinner=False)
def get_native_prices_usd() -> dict:
    defaults = {"SOL": 180.0, "BNB": 650.0, "ETH": 3200.0}
    queries = {
        "SOL": "https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112",
        "BNB": "https://api.dexscreener.com/latest/dex/tokens/0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c",
    }
    for sym, url in queries.items():
        try:
            r = requests.get(url, headers=HEADERS, timeout=6)
            if r.status_code == 200:
                for p in (r.json().get("pairs") or []):
                    if p.get("quoteToken", {}).get("symbol") in ("USDC", "USDT"):
                        defaults[sym] = float(p.get("priceUsd", defaults[sym]))
                        break
        except Exception:
            pass
    return defaults


def _normalize_dexscreener_pair(p: dict, earliest_created_ms: int | None = None) -> dict | None:
    cid = p.get("chainId", "")
    chain_name = DEXSCREENER_TO_CHAIN_NAME.get(cid)
    if not chain_name:
        return None
    cfg = CHAINS[chain_name]
    ca = p.get("baseToken", {}).get("address")
    if not ca:
        return None
    liq = float(p.get("liquidity", {}).get("usd", 0) or 0)
    mc = float(p.get("marketCap") or p.get("fdv") or 0)
    # CRITICAL: Use earliest pairCreatedAt across ALL pools of this token so old coins
    # with a newly-opened LP pool NEVER disguise themselves as "1 hour old"!
    created_ms = earliest_created_ms or p.get("pairCreatedAt")
    age_days = ((time.time() * 1000 - created_ms) / 86_400_000) if created_ms else 999.0
    tx24 = p.get("txns", {}).get("h24", {})
    return {
        "chain": chain_name,
        "chain_short": cfg["short"],
        "chain_badge": cfg["badge"],
        "gecko_network": cfg["gecko_network"],
        "dexscreener_id": cid,
        "ca": ca,
        "pair_address": p.get("pairAddress", ""),
        "symbol": str(p.get("baseToken", {}).get("symbol") or "UNKNOWN").strip(),
        "name": str(p.get("baseToken", {}).get("name") or "Unknown").strip(),
        "price_usd": float(p.get("priceUsd") or 0),
        "market_cap": mc,
        "liquidity_usd": liq,
        "vol_24h": float(p.get("volume", {}).get("h24") or 0),
        "vol_1h": float(p.get("volume", {}).get("h1") or 0),
        "chg_24h": float(p.get("priceChange", {}).get("h24") or 0),
        "buys_24h": int(tx24.get("buys") or 0),
        "sells_24h": int(tx24.get("sells") or 0),
        "age_days": max(0.01, age_days),
        "age_hours": max(0.1, age_days * 24.0),
        "gmgn_url": f"https://gmgn.ai/{cfg['gmgn_chain']}/token/{ca}",
        "nansen_url": f"https://app.nansen.ai/token-god-mode?tokenAddress={ca}&chain={cfg['nansen_chain']}",
        "dexscreener_url": f"https://dexscreener.com/{cid}/{ca}",
    }


def _dedupe_and_clean_tokens(tok_list: list[dict], blacklist_symbols: set[str] | None = None) -> list[dict]:
    """Deduplicates by (chain, CA) and (chain, symbol), and removes stables/wrapped/blacklisted symbols."""
    bl = EXCLUDED_BASE_SYMBOLS | {s.strip().upper() for s in (blacklist_symbols or set()) if s.strip()}
    seen_ca = set()
    seen_sym = set()
    clean = []
    for t in tok_list:
        ca_l = str(t.get("ca", "")).lower()
        sym_u = str(t.get("symbol", "")).strip().upper()
        chain = t.get("chain", "")
        if not ca_l or sym_u in bl:
            continue
        if (chain, ca_l) in seen_ca or (sym_u and (chain, sym_u) in seen_sym):
            continue
        seen_ca.add((chain, ca_l))
        if sym_u:
            seen_sym.add((chain, sym_u))
        clean.append(t)
    return clean


def fetch_tokens_by_chain_and_addresses(chain_name: str, addresses: list[str]) -> list[dict]:
    """Batch-fetch from DexScreener while computing TRUE token age = earliest pool across all pairs of that CA."""
    if not addresses or chain_name not in CHAINS:
        return []
    cid = CHAINS[chain_name]["dexscreener_id"]
    results = []
    for i in range(0, len(addresses), 25):
        chunk = addresses[i : i + 25]
        pairs = []
        for url in [
            f"https://api.dexscreener.com/tokens/v1/{cid}/{','.join(chunk)}",
            f"https://api.dexscreener.com/latest/dex/tokens/{','.join(chunk)}",
        ]:
            try:
                r = requests.get(url, headers=HEADERS, timeout=10)
                if r.status_code == 200:
                    payload = r.json()
                    pairs = payload if isinstance(payload, list) else (payload.get("pairs") or [])
                    if pairs:
                        break
            except Exception:
                continue

        # Pass 1: find earliest pairCreatedAt for each CA across all pools
        earliest_by_ca: dict[str, int] = {}
        for p in pairs:
            if p.get("chainId") != cid:
                continue
            ca = p.get("baseToken", {}).get("address")
            c_ms = p.get("pairCreatedAt")
            if ca and c_ms:
                k = ca.lower()
                if k not in earliest_by_ca or c_ms < earliest_by_ca[k]:
                    earliest_by_ca[k] = int(c_ms)

        # Pass 2: pick highest liquidity pair per CA, stamped with true earliest age
        best_by_ca = {}
        for p in pairs:
            if p.get("chainId") != cid:
                continue
            ca = p.get("baseToken", {}).get("address")
            if not ca:
                continue
            norm = _normalize_dexscreener_pair(p, earliest_created_ms=earliest_by_ca.get(ca.lower()))
            if not norm:
                continue
            k = norm["ca"].lower()
            if k not in best_by_ca or norm["liquidity_usd"] > best_by_ca[k]["liquidity_usd"]:
                best_by_ca[k] = norm
        results.extend(best_by_ca.values())
    return results


@st.cache_data(ttl=300, show_spinner=False)
def fetch_historic_billion_runners(selected_chains: tuple[str, ...]) -> list[dict]:
    out = []
    for chain_name in selected_chains:
        cas = HISTORIC_RUNNERS.get(chain_name, [])
        if cas:
            out.extend(fetch_tokens_by_chain_and_addresses(chain_name, cas))
    return out


@st.cache_data(ttl=90, show_spinner=False)
def fetch_scanner_tokens(selected_chains: tuple[str, ...], limit_per_chain: int = 12, blacklist: tuple[str, ...] = ()) -> list[dict]:
    """
    Tab 1 Live Scanner pool loader:
    Pulls trending pools (pages 1 & 2) + fresh new_pools + DexScreener boosts.
    Avoids `sort=h24_volume_usd_desc` which is dominated by 3-year-old $200M+ dinosaurs.
    """
    all_tokens = []
    boosts_by_cid = {}
    for b_url in ["https://api.dexscreener.com/token-boosts/latest/v1", "https://api.dexscreener.com/token-boosts/top/v1"]:
        try:
            r = requests.get(b_url, headers=HEADERS, timeout=8)
            if r.status_code == 200:
                for item in r.json():
                    cid, ca = item.get("chainId", ""), item.get("tokenAddress")
                    if cid and ca:
                        boosts_by_cid.setdefault(cid, []).append(ca)
        except Exception:
            pass

    for chain_name in selected_chains:
        cfg = CHAINS.get(chain_name)
        if not cfg:
            continue
        net, cid, wrapped = cfg["gecko_network"], cfg["dexscreener_id"], cfg["native_wrapped"].lower()
        addresses, seen = [], set()
        for endpoint in [
            f"https://api.geckoterminal.com/api/v2/networks/{net}/trending_pools?page=1",
            f"https://api.geckoterminal.com/api/v2/networks/{net}/trending_pools?page=2",
            f"https://api.geckoterminal.com/api/v2/networks/{net}/new_pools?page=1",
        ]:
            payload = _gecko_get(endpoint)
            if payload:
                for item in payload.get("data", []):
                    tid = item.get("relationships", {}).get("base_token", {}).get("data", {}).get("id", "")
                    prefix = f"{net}_"
                    if tid.startswith(prefix):
                        ca = tid[len(prefix):]
                        if ca.lower() != wrapped and ca.lower() not in seen:
                            seen.add(ca.lower())
                            addresses.append(ca)
        for ca in boosts_by_cid.get(cid, []):
            if ca.lower() not in seen and ca.lower() != wrapped:
                seen.add(ca.lower())
                addresses.append(ca)

        addresses = addresses[: max(limit_per_chain * 2, 20)]
        if addresses:
            all_tokens.extend(fetch_tokens_by_chain_and_addresses(chain_name, addresses))
    return _dedupe_and_clean_tokens(all_tokens, set(blacklist))


@st.cache_data(ttl=60, show_spinner=False)
def fetch_early_migrated_tokens(selected_chains: tuple[str, ...], limit_per_chain: int = 12, max_age_hours: float = 72.0, blacklist: tuple[str, ...] = ()) -> list[dict]:
    """
    STRICT Fresh Early Hunter loader:
    - Pulls ONLY fresh sources: GeckoTerminal `new_pools` (pages 1, 2, 3) + DexScreener `token-profiles/latest` + `token-boosts/latest`.
    - NEVER pulls old `trending_pools` or top-volume dinosaur pools!
    - Enforces TRUE token age (earliest pool created <= max_age_hours) and post-bond liquidity >= $10K.
    """
    all_tokens = []
    latest_by_cid = {}
    for d_url in ["https://api.dexscreener.com/token-profiles/latest/v1", "https://api.dexscreener.com/token-boosts/latest/v1"]:
        try:
            r = requests.get(d_url, headers=HEADERS, timeout=8)
            if r.status_code == 200:
                for item in r.json():
                    cid, ca = item.get("chainId", ""), item.get("tokenAddress")
                    if cid and ca:
                        latest_by_cid.setdefault(cid, []).append(ca)
        except Exception:
            pass

    for chain_name in selected_chains:
        cfg = CHAINS.get(chain_name)
        if not cfg:
            continue
        net, cid, wrapped = cfg["gecko_network"], cfg["dexscreener_id"], cfg["native_wrapped"].lower()
        addresses, seen = [], set()
        for endpoint in [
            f"https://api.geckoterminal.com/api/v2/networks/{net}/new_pools?page=1",
            f"https://api.geckoterminal.com/api/v2/networks/{net}/new_pools?page=2",
            f"https://api.geckoterminal.com/api/v2/networks/{net}/new_pools?page=3",
        ]:
            payload = _gecko_get(endpoint)
            if payload:
                for item in payload.get("data", []):
                    tid = item.get("relationships", {}).get("base_token", {}).get("data", {}).get("id", "")
                    prefix = f"{net}_"
                    if tid.startswith(prefix):
                        ca = tid[len(prefix):]
                        if ca.lower() != wrapped and ca.lower() not in seen:
                            seen.add(ca.lower())
                            addresses.append(ca)
        for ca in latest_by_cid.get(cid, []):
            if ca.lower() not in seen and ca.lower() != wrapped:
                seen.add(ca.lower())
                addresses.append(ca)

        addresses = addresses[:45]
        if addresses:
            fetched = fetch_tokens_by_chain_and_addresses(chain_name, addresses)
            # STRICT freshness + post-bond liquidity + cap out giant old coins
            fresh_migrated = [
                t for t in fetched
                if t["age_hours"] <= max_age_hours
                and t["liquidity_usd"] >= 10_000
                and 25_000 <= t["market_cap"] <= 25_000_000
            ]
            fresh_migrated.sort(key=lambda x: x["age_hours"])
            all_tokens.extend(fresh_migrated[:limit_per_chain])
    return _dedupe_and_clean_tokens(all_tokens, set(blacklist))


def search_multi_chain_token(query: str, selected_chains: list[str] | None = None) -> list[dict]:
    q = query.strip()
    if not q:
        return []
    allowed_cids = {CHAINS[c]["dexscreener_id"] for c in (selected_chains or list(CHAINS.keys())) if c in CHAINS}
    if (" " not in q) and ((q.startswith("0x") and len(q) == 42) or (32 <= len(q) <= 46)):
        try:
            r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{q}", headers=HEADERS, timeout=10)
            if r.status_code == 200:
                pairs = r.json().get("pairs") or []
                earliest = {}
                for p in pairs:
                    if p.get("chainId") in allowed_cids and p.get("pairCreatedAt"):
                        k = (p.get("chainId"), p.get("baseToken", {}).get("address", "").lower())
                        if k not in earliest or p["pairCreatedAt"] < earliest[k]:
                            earliest[k] = int(p["pairCreatedAt"])
                best = {}
                for p in pairs:
                    if p.get("chainId") in allowed_cids:
                        k_e = (p.get("chainId"), p.get("baseToken", {}).get("address", "").lower())
                        norm = _normalize_dexscreener_pair(p, earliest_created_ms=earliest.get(k_e))
                        if norm:
                            k = (norm["chain"], norm["ca"].lower())
                            if k not in best or norm["liquidity_usd"] > best[k]["liquidity_usd"]:
                                best[k] = norm
                if best:
                    return sorted(best.values(), key=lambda x: x["liquidity_usd"], reverse=True)
        except Exception:
            pass
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/search?q={q}", headers=HEADERS, timeout=10)
        if r.status_code == 200:
            pairs = r.json().get("pairs") or []
            best = {}
            for p in pairs:
                if p.get("chainId") in allowed_cids:
                    norm = _normalize_dexscreener_pair(p)
                    if norm:
                        k = (norm["chain"], norm["ca"].lower())
                        if k not in best or norm["liquidity_usd"] > best[k]["liquidity_usd"]:
                            best[k] = norm
            if best:
                return sorted(best.values(), key=lambda x: x["liquidity_usd"], reverse=True)[:15]
    except Exception:
        pass
    return []


def fetch_ohlcv_geckoterminal(
    gecko_network: str,
    pair_address: str,
    timeframe: str = "hour",
    aggregate: int = 1,
    limit: int = 200,
    before_timestamp: int | None = None,
    deep_history_2022: bool = False,
) -> pd.DataFrame:
    if not pair_address or not gecko_network:
        return pd.DataFrame()
    cache_key = (gecko_network, pair_address, timeframe, aggregate, limit, before_timestamp, deep_history_2022)
    now = time.time()
    if cache_key in _OHLCV_CACHE:
        ts_saved, df_saved = _OHLCV_CACHE[cache_key]
        if (now - ts_saved) < 300 and not df_saved.empty:
            return df_saved.copy()

    def _one_call(before_ts: int | None) -> pd.DataFrame:
        url = (
            f"https://api.geckoterminal.com/api/v2/networks/{gecko_network}/pools/{pair_address}"
            f"/ohlcv/{timeframe}?aggregate={aggregate}&limit={min(1000, limit)}&currency=usd"
        )
        if before_ts is not None:
            url += f"&before_timestamp={int(before_ts)}"
        payload = _gecko_get(url)
        if not payload:
            return pd.DataFrame()
        ohlcv = payload.get("data", {}).get("attributes", {}).get("ohlcv_list", [])
        if not ohlcv:
            return pd.DataFrame()
        d = pd.DataFrame(ohlcv, columns=["ts", "open", "high", "low", "close", "volume"])
        d["time"] = pd.to_datetime(d["ts"], unit="s")
        for col in ["open", "high", "low", "close", "volume"]:
            d[col] = d[col].astype(float)
        return d

    df1 = _one_call(before_timestamp)
    if df1.empty:
        return pd.DataFrame()
    frames = [df1]
    if deep_history_2022 and timeframe == "day" and len(df1) >= 800:
        oldest_ts = int(df1["ts"].min())
        if oldest_ts > 1640995200:
            df2 = _one_call(oldest_ts)
            if not df2.empty:
                frames.append(df2)
    full = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["ts"]).sort_values("time").reset_index(drop=True)
    if not full.empty:
        _OHLCV_CACHE[cache_key] = (now, full.copy())
    return full


def fetch_pool_trades_geckoterminal(gecko_network: str, pair_address: str, min_usd: float = 0.0) -> pd.DataFrame:
    if not pair_address or not gecko_network:
        return pd.DataFrame()
    url = (
        f"https://api.geckoterminal.com/api/v2/networks/{gecko_network}/pools/{pair_address}/trades"
        f"?trade_volume_in_usd_greater_than={min_usd}"
    )
    payload = _gecko_get(url)
    if not payload:
        return pd.DataFrame()
    rows = []
    for it in payload.get("data", []):
        a = it.get("attributes", {})
        vol_usd = float(a.get("volume_in_usd") or 0.0)
        kind = str(a.get("kind") or "").lower()
        if kind in ("buy", "sell") and vol_usd > 0:
            rows.append(
                {
                    "time": pd.to_datetime(a.get("block_timestamp"), utc=True).tz_convert(None),
                    "kind": kind,
                    "volume_usd": vol_usd,
                    "signed_usd": vol_usd if kind == "buy" else -vol_usd,
                    "wallet": a.get("tx_from_address") or "",
                }
            )
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
    df["cvd_usd"] = df["signed_usd"].cumsum()
    return df


@st.cache_data(ttl=120, show_spinner=False)
def fetch_token_safety(chain_name: str, ca: str) -> dict:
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
            r = requests.get(f"https://api.gopluslabs.io/api/v1/token_security/56?contract_addresses={ca.lower()}", headers=HEADERS, timeout=10)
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
                "risks": ["HONEYPOT"] if is_honeypot else [],
            }
        except Exception:
            return {"ok": False}
    return {"ok": False}


def parse_smart_wallets_input(uploaded_file=None, pasted_text: str = "") -> dict:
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
                        wallets[w] = f"⭐ {str(row[label_col]).strip()}" if label_col else "⭐ Smart Money"
        except Exception:
            pass
    if pasted_text:
        for line in pasted_text.splitlines():
            parts = [p.strip() for p in line.replace(",", " ").split() if p.strip()]
            if parts and ((parts[0].startswith("0x") and len(parts[0]) == 42) or (30 <= len(parts[0]) <= 46)):
                wallets[parts[0]] = f"⭐ {' '.join(parts[1:])}" if len(parts) > 1 else "⭐ Smart Wallet"
    return wallets


def analyze_order_flow(trades_df: pd.DataFrame, chain_name: str = "Solana", whale_threshold_usd: float = 1000.0, tracked_wallets: dict | None = None) -> dict:
    if trades_df is None or trades_df.empty:
        return {
            "has_data": False, "verdict": "Χωρίς live trades data", "total_buys_usd": 0.0, "total_sells_usd": 0.0,
            "net_delta_usd": 0.0, "buy_pressure_pct": 50.0, "whale_buys_usd": 0.0, "whale_sells_usd": 0.0,
            "whale_net_delta_usd": 0.0, "retail_net_delta_usd": 0.0, "whale_count": 0,
        }
    buys = trades_df[trades_df["kind"] == "buy"]
    sells = trades_df[trades_df["kind"] == "sell"]
    t_buys, t_sells = float(buys["volume_usd"].sum()), float(sells["volume_usd"].sum())
    t_vol = t_buys + t_sells
    whales = trades_df[trades_df["volume_usd"] >= whale_threshold_usd]
    retail = trades_df[trades_df["volume_usd"] < whale_threshold_usd]
    w_buys, w_sells = float(whales[whales["kind"] == "buy"]["volume_usd"].sum()), float(whales[whales["kind"] == "sell"]["volume_usd"].sum())
    w_net, r_net = w_buys - w_sells, float(retail["signed_usd"].sum())

    if w_net > whale_threshold_usd * 2 and r_net < 0:
        verdict = "🐋 SMART ABSORPTION (Φάλαινες αγοράζουν ενώ το Retail πουλάει!)"
    elif w_net > whale_threshold_usd * 2:
        verdict = "🟢 WHALE ACCUMULATION"
    elif w_net < -whale_threshold_usd * 2:
        verdict = "🔴 WHALE DISTRIBUTION / OUTFLOWS"
    else:
        verdict = "⚪ BALANCED / CHOP"

    return {
        "has_data": True, "verdict": verdict, "total_buys_usd": t_buys, "total_sells_usd": t_sells,
        "net_delta_usd": t_buys - t_sells, "buy_pressure_pct": (t_buys / t_vol * 100.0) if t_vol > 0 else 50.0,
        "whale_buys_usd": w_buys, "whale_sells_usd": w_sells, "whale_net_delta_usd": w_net,
        "retail_net_delta_usd": r_net, "whale_count": len(whales),
    }


def compute_fib_levels(swing_low: float, swing_high: float) -> dict:
    if swing_high <= 0 or swing_high <= swing_low:
        return {}
    rng = swing_high - swing_low
    return {
        "ath": swing_high, "swing_low": swing_low,
        "fib_050": swing_high - 0.500 * rng,
        "fib_618": swing_high - 0.618 * rng,
        "fib_786": swing_high - 0.786 * rng,
        "fib_886": swing_high - 0.886 * rng,
        "ext_100": swing_high,
        "ext_1618": swing_low + 1.618 * rng,
        "ext_2618": swing_low + 2.618 * rng,
    }


def compute_ohlcv_orderflow_metrics(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    rng = (d["high"] - d["low"]).replace(0, np.nan)
    bp = ((d["close"] - d["low"]) / rng).fillna(0.5).clip(0.0, 1.0)
    lwick = ((np.minimum(d["open"], d["close"]) - d["low"]) / rng).fillna(0.0).clip(0.0, 1.0)
    d["buy_pressure"] = bp
    d["lower_wick_ratio"] = lwick
    d["bar_delta"] = d["volume"] * (2.0 * bp - 1.0)
    d["cvd"] = d["bar_delta"].cumsum()
    return d


def analyze_candles_and_wyckoff(df: pd.DataFrame, current_mc: float, current_price: float, ignore_mev_wicks: bool = True) -> dict:
    if df is None or df.empty or current_price <= 0 or current_mc <= 0:
        return {"valid": False, "ath_mc": current_mc, "low_mc": current_mc * 0.2, "drawdown_pct": 0.0, "vol_compression_ratio": 1.0, "of_absorbed": False, "fibs_mc": {}}
    d = compute_ohlcv_orderflow_metrics(df)
    supply_est = current_mc / current_price
    if ignore_mev_wicks:
        bh = d[["open", "close"]].max(axis=1)
        ath_price, low_price, ath_idx = max(float(bh.max()), current_price), float(d[["open", "close"]].min(axis=1).min()), bh.idxmax()
    else:
        ath_price, low_price, ath_idx = max(float(d["high"].max()), current_price), float(d["low"].min()), d["high"].idxmax()
    pre = d.loc[:ath_idx]
    swing_low = float(pre["low"].min()) if not pre.empty else low_price
    if swing_low >= ath_price * 0.95:
        swing_low = min(low_price, ath_price * 0.15)
    ath_mc, low_mc = ath_price * supply_est, swing_low * supply_est
    dd = max(0.0, ((ath_price - current_price) / ath_price) * 100.0) if ath_price > 0 else 0.0
    vols = d["volume"].astype(float).values
    peak_v = float(np.percentile(vols, 95)) if len(vols) >= 5 else float(np.max(vols))
    rec_n = max(3, min(12, len(vols) // 5))
    vr = (float(np.mean(vols[-rec_n:])) / peak_v) if peak_v > 0 else 1.0

    # Check if latest closed candle shows Order Flow Absorption (for Wave-2 active signal detection)
    last_bp = float(d["buy_pressure"].iloc[-1])
    last_lwick = float(d["lower_wick_ratio"].iloc[-1])
    last_delta = float(d["bar_delta"].iloc[-1])
    of_absorbed = (last_bp >= 0.55 and last_delta > 0) or (last_lwick >= 0.35 and float(d["close"].iloc[-1]) >= float(d["open"].iloc[-1]))

    return {"valid": True, "ath_mc": ath_mc, "low_mc": low_mc, "drawdown_pct": dd, "vol_compression_ratio": vr, "of_absorbed": of_absorbed, "fibs_mc": compute_fib_levels(low_mc, ath_mc)}


def score_early_migrated_setup(ath_mc: float, current_mc: float, drawdown_pct: float, vol_compression_ratio: float, liquidity_usd: float, age_hours: float, buys_24h: int, sells_24h: int, vol_24h: float) -> dict:
    score, reasons = 0, []
    if liquidity_usd >= 25_000 and current_mc >= 50_000:
        score += 25
        reasons.append("✅ Ρευστότητα ≥$25K & MC ≥$50K (υγιές post-bond pool).")
    elif liquidity_usd >= 12_000 and current_mc >= 30_000:
        score += 15
        reasons.append("⚠️ Οριακή post-bond ρευστότητα ($12K–$25K).")
    else:
        score += 5
        reasons.append("❌ Πολύ χαμηλή ρευστότητα.")

    if 40 <= drawdown_pct <= 78:
        score += 30
        stage = "🎯 POST-BUNDLE DIP (40%–78%)"
        reasons.append(f"✅ Καθαρό post-bundle dip (-{drawdown_pct:.1f}% από το 1ο ATH).")
    elif 20 <= drawdown_pct < 40:
        score += 18
        stage = "⏳ EARLY PULLBACK (20%–40%)"
        reasons.append(f"⏳ Πρώιμη διόρθωση (-{drawdown_pct:.1f}%).")
    elif drawdown_pct < 20:
        score += 10
        stage = "🔥 BREAKOUT / FOMO"
        reasons.append(f"⚠️ Πολύ κοντά στο ATH (-{drawdown_pct:.1f}%) — περίμενε dip.")
    else:
        score += 4
        stage = "💀 DEEP BLEED (>78%)"
        reasons.append(f"❌ Βαθιά πτώση (-{drawdown_pct:.1f}%).")

    turnover = (vol_24h / current_mc) if current_mc > 0 else 0.0
    if sells_24h >= 20 and buys_24h >= 25 and turnover >= 0.5:
        score += 25
        reasons.append(f"✅ Οργανική δραστηριότητα: {buys_24h} buys / {sells_24h} sells.")
    elif sells_24h >= 8 and buys_24h >= 10:
        score += 16
        reasons.append(f"⚠️ Μέτρια δραστηριότητα: {buys_24h} buys / {sells_24h} sells.")
    else:
        score += 2
        reasons.append(f"❌ Λίγες πωλήσεις ({sells_24h}) — πιθανό honeypot/νεκρό.")

    score += 12 if age_hours <= 48 else (7 if age_hours <= 120 else 3)
    if vol_compression_ratio <= 0.60 and drawdown_pct >= 35:
        score += 8
    score = max(0, min(100, score))
    return {"score": score, "stage": stage, "reasons": reasons}


def evaluate_early_diamond(eh_sc: dict, safety: dict, max_top10_pct: float = 35.0, max_insiders_pct: float = 10.0, min_early_score: int = 55) -> dict:
    reasons = list(eh_sc.get("reasons", []))
    score = int(eh_sc.get("score", 0))
    fail_reasons = []
    if not safety or not safety.get("ok"):
        fail_reasons.append("❌ RugCheck/GoPlus: Δεν επαληθεύτηκε το contract.")
        return {"is_diamond": False, "diamond_score": max(0, score - 20), "safety_badge": "⚠️ UNVERIFIED", "reasons": reasons + fail_reasons}
    if not safety.get("safe_flag_1", False):
        fail_reasons.append(f"❌ {safety.get('safe_flag_1_lbl', 'Flag 1')}: FAIL")
    if not safety.get("safe_flag_2", False):
        fail_reasons.append(f"❌ {safety.get('safe_flag_2_lbl', 'Flag 2')}: FAIL")
    top10, insiders = float(safety.get("top10_pct", 100.0)), float(safety.get("insiders_pct", 100.0))
    if top10 > max_top10_pct:
        fail_reasons.append(f"❌ Top 10 Holders = {top10:.1f}% (> {max_top10_pct:.0f}%)")
    if insiders > max_insiders_pct:
        fail_reasons.append(f"❌ Insiders = {insiders:.1f}% (> {max_insiders_pct:.0f}%)")
    for rk in (safety.get("risks") or []):
        if any(w in rk.lower() for w in ("honeypot", "danger", "rug", "freeze", "mint", "unlocked", "high tax")):
            fail_reasons.append(f"❌ Risk: {rk}")
    if score < min_early_score:
        fail_reasons.append(f"❌ Early Score = {score}/100 (< {min_early_score})")
    is_diamond = len(fail_reasons) == 0
    if is_diamond:
        reasons.append(f"💎 RUGCHECK PASSED: Top10={top10:.1f}%, Insiders={insiders:.1f}%, LP Lock={safety.get('lp_locked_pct', 0):.0f}%.")
        return {"is_diamond": True, "diamond_score": min(100, score + 10), "safety_badge": f"💎 SAFE (Top10 {top10:.0f}%)", "reasons": reasons}
    return {"is_diamond": False, "diamond_score": max(0, score - 25), "safety_badge": "🚫 REJECTED", "reasons": reasons + fail_reasons}


def score_apex_setup(ath_mc: float, current_mc: float, drawdown_pct: float, vol_compression_ratio: float, liquidity_usd: float, age_days: float, buys_24h: int, sells_24h: int, of_absorbed: bool = False, whale_net_delta_usd: float = 0.0) -> dict:
    score_a = 25 if ath_mc >= 20_000_000 else (22 if ath_mc >= 10_000_000 else (18 if ath_mc >= 4_000_000 else (13 if ath_mc >= 1_000_000 else 6)))
    score_p = 10 + (8 if whale_net_delta_usd > 5_000 else (-6 if whale_net_delta_usd < -5_000 else 0)) + (4 if of_absorbed else 0) + (3 if liquidity_usd >= 100_000 else 0)
    score_p = max(0, min(25, score_p))
    score_e = 25 if 40 <= drawdown_pct <= 75 else (17 if 75 < drawdown_pct <= 82 else (14 if 28 <= drawdown_pct < 40 else 5))
    score_x = 25 if (vol_compression_ratio <= 0.35 and drawdown_pct >= 40) else (18 if vol_compression_ratio <= 0.65 else 10)
    total = score_a + score_p + score_e + score_x

    has_active_wave2_signal = (40 <= drawdown_pct <= 78) and of_absorbed and (total >= 72) and (vol_compression_ratio <= 0.70)
    if has_active_wave2_signal:
        verdict = "🎯 ACTIVE SIGNAL (WAVE 2 DIP)"
    elif total >= 74 and 40 <= drawdown_pct <= 82:
        verdict = "🟢 SNIPER ZONE (APEX A+)"
    elif total >= 60:
        verdict = "⏳ WATCHLIST"
    else:
        verdict = "🚫 PASS"
    return {"total_score": total, "verdict": verdict, "has_active_signal": has_active_wave2_signal}


def build_trade_plan(portfolio_usd: float, risk_per_trade_usd: float, fibs_mc: dict, current_mc: float, sl_mode: str = "No Stop-Loss (Χωρίς SL — Hold / Zero)") -> dict:
    if not fibs_mc or current_mc <= 0:
        return {}
    no_sl = "Χωρίς SL" in sl_mode or "No Stop" in sl_mode
    stop_pct = 100.0 if no_sl else (20.0 if "Tight" in sl_mode else 40.0)
    sl_mc = 0.0 if no_sl else current_mc * (1.0 - stop_pct / 100.0)
    pos_usd = min(risk_per_trade_usd / (stop_pct / 100.0), portfolio_usd * 0.15)
    actual_risk = pos_usd * (stop_pct / 100.0)
    tps = [
        {"TP": "TP1 (ATH/2.5x)", "Target MC ($)": max(fibs_mc["ext_100"], current_mc * 2.5), "Sell (%)": 25},
        {"TP": "TP2 (Wave2/5x)", "Target MC ($)": max(fibs_mc["ext_1618"], current_mc * 5.0), "Sell (%)": 50},
        {"TP": "💎 MOONBAG (15x–1000x)", "Target MC ($)": max(fibs_mc["ext_2618"], current_mc * 15.0), "Sell (%)": 25},
    ]
    w_mult = sum((tp["Target MC ($)"] / current_mc) * (tp["Sell (%)"] / 100.0) for tp in tps)
    exp_profit = pos_usd * (w_mult - 1.0)
    rr = exp_profit / actual_risk if actual_risk > 0 else 0.0
    return {"position_usd": pos_usd, "sl_mc": sl_mc, "no_sl": no_sl, "expected_profit_usd": exp_profit, "rr_ratio": rr, "breakeven_winrate": (1.0 / (1.0 + rr) * 100.0) if rr > 0 else 100.0, "tps": tps}


def _empty_metrics(initial_usd: float) -> dict:
    return {"total_trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "net_pnl_usd": 0.0, "net_roi_pct": 0.0, "final_equity_usd": initial_usd, "profit_factor": 0.0, "expectancy_usd": 0.0, "max_dd_pct": 0.0, "total_friction_usd": 0.0}


def compute_backtest_metrics(trades: list[dict], initial_usd: float, final_equity_usd: float, max_dd_pct: float, total_friction_usd: float) -> dict:
    if not trades:
        return _empty_metrics(initial_usd)
    pnls = [t["PnL ($)"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    gp, gl = sum(wins), abs(sum(losses))
    pf = (gp / gl) if gl > 0 else (99.0 if gp > 0 else 0.0)
    net = sum(pnls)
    return {"total_trades": len(trades), "wins": len(wins), "losses": len(losses), "win_rate": len(wins) / len(trades) * 100.0, "net_pnl_usd": net, "net_roi_pct": net / initial_usd * 100.0 if initial_usd > 0 else 0.0, "final_equity_usd": initial_usd + net, "profit_factor": pf, "expectancy_usd": net / len(trades), "max_dd_pct": max_dd_pct, "total_friction_usd": total_friction_usd}


def run_zero_lookahead_backtest(
    df: pd.DataFrame, symbol: str, current_mc: float, current_price: float,
    initial_portfolio_usd: float = 5000.0, risk_per_trade_usd: float = 100.0,
    strategy_mode: str = "Wave-1 Pullback + Order Flow Absorption",
    pullback_min_pct: float = 35.0, pullback_max_pct: float = 75.0,
    entry_fib: str = "0.786", sl_mode: str = "No Stop-Loss (Χωρίς SL)",
    moonbag_mode: str = "Trailing Moonbag (-40% από Peak μετά το 5x)",
    move_sl_be_after_tp1: bool = True, min_ath_mc: float = 500_000.0, max_vol_ratio: float = 0.85,
    fee_pct: float = 1.0, slippage_pct: float = 2.0, ignore_mev_wicks: bool = True,
    warmup_bars: int = 8, cooldown_bars: int = 4, start_date=None, end_date=None,
) -> dict:
    if df is None or df.empty or current_price <= 0 or current_mc <= 0:
        return {"trades": [], "events": [], "equity_curve": pd.DataFrame(), "metrics": _empty_metrics(initial_portfolio_usd), "era_snapshot": {"existed": False, "reason": "Χωρίς κεριά."}}
    df = compute_ohlcv_orderflow_metrics(df.sort_values("time").reset_index(drop=True).copy())
    supply_est = current_mc / current_price
    start_ts = pd.Timestamp(start_date) if start_date is not None else None
    end_ts = (pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)) if end_date is not None else None
    first_ts, last_ts = pd.Timestamp(df["time"].iloc[0]), pd.Timestamp(df["time"].iloc[-1])
    if end_ts is not None and first_ts > end_ts:
        return {"trades": [], "events": [], "equity_curve": pd.DataFrame(), "metrics": _empty_metrics(initial_portfolio_usd), "era_snapshot": {"existed": False, "reason": f"Δεν υπήρχε ακόμα (1ο κερί: {first_ts.strftime('%Y-%m-%d')})."}}
    if start_ts is not None and last_ts < start_ts:
        return {"trades": [], "events": [], "equity_curve": pd.DataFrame(), "metrics": _empty_metrics(initial_portfolio_usd), "era_snapshot": {"existed": False, "reason": f"Τελευταίο κερί: {last_ts.strftime('%Y-%m-%d')}."}}

    no_sl = "Χωρίς SL" in sl_mode or "No Stop" in sl_mode
    use_pullback_of = "Order Flow" in strategy_mode or "Pullback" in strategy_mode
    fee_r, slip_r = fee_pct / 100.0, slippage_pct / 100.0
    equity, peak_eq, max_dd, friction = initial_portfolio_usd, initial_portfolio_usd, 0.0, 0.0
    in_pos, pos, last_exit, traded_ath = False, None, -999, -1.0
    trades, events, eq_pts, era_snap = [], [], [], None

    opens, highs, lows, closes, vols = [df[c].astype(float).values for c in ("open", "high", "low", "close", "volume")]
    bps, lwicks, deltas, times = df["buy_pressure"].values, df["lower_wick_ratio"].values, df["bar_delta"].values, df["time"].values
    eff_warm = min(warmup_bars, max(3, len(df) // 8))

    for t in range(eff_warm, len(df)):
        cur_ts = pd.Timestamp(times[t])
        if in_pos:
            pos["peak_price"] = max(pos["peak_price"], highs[t])
            peak_mult = pos["peak_price"] / pos["exec_entry_price"]
            if (pos["sl_price"] > 0.0) and (lows[t] <= pos["sl_price"]):
                ex_px = pos["sl_price"] * (1.0 - slip_r)
                net_m = (ex_px / pos["exec_entry_price"]) * (1.0 - fee_r)
                rem = pos["pos_usd"] * pos["remaining_frac"]
                pnl = rem * (net_m - 1.0)
                pos["realized_pnl_usd"] += pnl
                equity += pnl
                reason = "STOP LOSS (BE)" if pos["sl_at_be"] else "STOP LOSS"
                events.append({"time": cur_ts, "mc": ex_px * supply_est, "type": "SL", "label": reason})
                trades.append({"Symbol": symbol, "Entry Time": pos["entry_time"], "Exit Time": cur_ts, "ATH MC ($)": pos["ath_mc"], "Entry MC ($)": pos["entry_mc"], "Peak MC ($)": pos["peak_price"] * supply_est, "Exit MC ($)": ex_px * supply_est, "SL MC ($)": pos["sl_mc"], "Max Mult": round(peak_mult, 2), "Size ($)": round(pos["pos_usd"], 2), "PnL ($)": round(pos["realized_pnl_usd"], 2), "ROI (%)": round(pos["realized_pnl_usd"] / pos["pos_usd"] * 100.0, 1), "Outcome": reason, "TPs Hit": ", ".join(pos["tps_hit"]) or "None", "_fibs_mc": pos["fibs_mc"]})
                in_pos, pos, last_exit = False, None, t
            else:
                for tp in pos["tps"]:
                    if not tp["hit"] and highs[t] >= tp["price"]:
                        ex_px = tp["price"] * (1.0 - slip_r)
                        net_m = (ex_px / pos["exec_entry_price"]) * (1.0 - fee_r)
                        tr_usd = pos["pos_usd"] * tp["frac"]
                        pnl = tr_usd * (net_m - 1.0)
                        pos["realized_pnl_usd"] += pnl
                        pos["remaining_frac"] = max(0.0, pos["remaining_frac"] - tp["frac"])
                        tp["hit"] = True
                        equity += pnl
                        pos["tps_hit"].append(tp["name"])
                        events.append({"time": cur_ts, "mc": ex_px * supply_est, "type": "TP", "label": tp["name"]})
                        if move_sl_be_after_tp1 and (not no_sl) and tp["name"].startswith("TP1"):
                            pos["sl_price"] = pos["exec_entry_price"] * 1.02
                            pos["sl_at_be"] = True
                if in_pos and pos["remaining_frac"] > 0.001 and pos["tps"][-1]["hit"] and "Trailing" in moonbag_mode and peak_mult >= 5.0:
                    trail_px = pos["peak_price"] * 0.60
                    if lows[t] <= trail_px:
                        ex_px = trail_px * (1.0 - slip_r)
                        gross_m = ex_px / pos["exec_entry_price"]
                        net_m = gross_m * (1.0 - fee_r)
                        rem = pos["pos_usd"] * pos["remaining_frac"]
                        pnl = rem * (net_m - 1.0)
                        pos["realized_pnl_usd"] += pnl
                        pos["remaining_frac"] = 0.0
                        equity += pnl
                        out_lbl = f"💎 MOONBAG ({gross_m:.1f}x)"
                        pos["tps_hit"].append(out_lbl)
                        events.append({"time": cur_ts, "mc": ex_px * supply_est, "type": "MOON", "label": out_lbl})
                        trades.append({"Symbol": symbol, "Entry Time": pos["entry_time"], "Exit Time": cur_ts, "ATH MC ($)": pos["ath_mc"], "Entry MC ($)": pos["entry_mc"], "Peak MC ($)": pos["peak_price"] * supply_est, "Exit MC ($)": ex_px * supply_est, "SL MC ($)": pos["sl_mc"], "Max Mult": round(peak_mult, 2), "Size ($)": round(pos["pos_usd"], 2), "PnL ($)": round(pos["realized_pnl_usd"], 2), "ROI (%)": round(pos["realized_pnl_usd"] / pos["pos_usd"] * 100.0, 1), "Outcome": out_lbl, "TPs Hit": ", ".join(pos["tps_hit"]), "_fibs_mc": pos["fibs_mc"]})
                        in_pos, pos, last_exit = False, None, t

        in_win = ((start_ts is None or cur_ts >= start_ts) and (end_ts is None or cur_ts <= end_ts))
        if in_win:
            past_o, past_h, past_l, past_c, past_v = opens[:t], highs[:t], lows[:t], closes[:t], vols[:t]
            ath_idx = int(np.argmax(np.maximum(past_o, past_c))) if ignore_mev_wicks else int(np.argmax(past_h))
            run_ath_px = float(np.maximum(past_o, past_c)[ath_idx]) if ignore_mev_wicks else float(past_h[ath_idx])
            run_ath_mc = run_ath_px * supply_est
            prev_c = float(past_c[-1])
            dd_prev = max(0.0, ((run_ath_px - prev_c) / run_ath_px) * 100.0) if run_ath_px > 0 else 0.0
            sw_low = float(np.min(past_l[: ath_idx + 1]))
            if sw_low >= run_ath_px * 0.90:
                sw_low = float(np.min(past_l))
            fibs = compute_fib_levels(sw_low, run_ath_px)
            fibs_mc = {k: v * supply_est for k, v in fibs.items()} if fibs else {}
            peak_v = float(np.percentile(past_v, 95)) if len(past_v) >= 5 else float(np.max(past_v))
            rec_n = max(3, min(10, len(past_v) // 5))
            vol_r = (float(np.mean(past_v[-rec_n:])) / peak_v) if peak_v > 0 else 1.0
            of_abs = (float(bps[t - 1]) >= 0.55 and float(deltas[t - 1]) > 0) or (float(lwicks[t - 1]) >= 0.35 and prev_c >= float(past_o[-1]))

            if era_snap is None:
                reason_txt = f"ATH ${run_ath_mc:,.0f} < Min" if run_ath_mc < min_ath_mc else (f"Dip -{dd_prev:.1f}% (θέλει {pullback_min_pct:.0f}%–{pullback_max_pct:.0f}%)" if not (pullback_min_pct <= dd_prev <= pullback_max_pct) else ("Χωρίς Order Flow Absorption" if not of_abs else "Αναμονή"))
                era_snap = {"existed": True, "era_mc": closes[t] * supply_est, "running_ath_mc": run_ath_mc, "drawdown_pct": dd_prev, "fibs_mc": fibs_mc, "reason": reason_txt}

            if not in_pos and (t - last_exit) >= cooldown_bars and equity > 10.0 and run_ath_mc >= min_ath_mc and (t - 1) > ath_idx and (run_ath_px > traded_ath * 1.15 or traded_ath < 0) and fibs:
                trig, raw_f, lbl = False, 0.0, ""
                if use_pullback_of:
                    if pullback_min_pct <= dd_prev <= pullback_max_pct and vol_r <= max_vol_ratio and of_abs:
                        trig, raw_f, lbl = True, opens[t], f"OF DIP (-{dd_prev:.0f}%)"
                else:
                    tgt = fibs["fib_618"] if entry_fib == "0.618" else fibs["fib_786"]
                    if vol_r <= max_vol_ratio and prev_c > tgt * 0.96 and lows[t] <= tgt:
                        trig, raw_f, lbl = True, min(opens[t], tgt) if opens[t] < tgt else tgt, f"FIB {entry_fib}"
                if trig and raw_f > 0:
                    ex_entry = raw_f * (1.0 + slip_r)
                    sl_px = 0.0 if no_sl else (raw_f * 0.80 if "Tight" in sl_mode else raw_f * 0.60)
                    stop_p = 1.0 if no_sl else max(0.05, (ex_entry - sl_px) / ex_entry)
                    pos_usd = min(risk_per_trade_usd / stop_p, equity * 0.15)
                    friction += pos_usd * (fee_r + slip_r)
                    equity -= pos_usd * fee_r
                    events.append({"time": cur_ts, "mc": ex_entry * supply_est, "type": "ENTRY", "label": f"🎯 {lbl}"})
                    era_snap = {"existed": True, "era_mc": ex_entry * supply_est, "running_ath_mc": run_ath_mc, "drawdown_pct": dd_prev, "fibs_mc": fibs_mc, "reason": f"🎯 {lbl} @ {cur_ts.strftime('%Y-%m-%d')}"}
                    pos = {
                        "entry_time": cur_ts, "ath_mc": run_ath_mc, "exec_entry_price": ex_entry,
                        "entry_mc": ex_entry * supply_est, "peak_price": max(ex_entry, highs[t]),
                        "sl_price": sl_px, "sl_mc": sl_px * supply_est if sl_px > 0 else 0.0, "sl_at_be": False,
                        "pos_usd": pos_usd, "remaining_frac": 1.0, "realized_pnl_usd": -(pos_usd * fee_r),
                        "tps_hit": [], "fibs_mc": fibs_mc,
                        "tps": [
                            {"name": "TP1 (ATH/2.5x — 25%)", "price": max(fibs["ext_100"], ex_entry * 2.5), "frac": 0.25, "hit": False},
                            {"name": "TP2 (Wave2/5x — 50%)", "price": max(fibs["ext_1618"], ex_entry * 5.0), "frac": 0.50, "hit": False},
                        ],
                    }
                    in_pos, traded_ath = True, run_ath_px

        mtm = equity + (pos["pos_usd"] * pos["remaining_frac"] * ((closes[t] / pos["exec_entry_price"]) - 1.0) if in_pos else 0.0)
        peak_eq = max(peak_eq, mtm)
        max_dd = max(max_dd, ((peak_eq - mtm) / peak_eq * 100.0) if peak_eq > 0 else 0.0)
        eq_pts.append({"time": cur_ts, "equity_usd": mtm})

    if in_pos and pos is not None:
        last_c = closes[-1] * (1.0 - slip_r)
        gross_m = last_c / pos["exec_entry_price"]
        pnl = pos["pos_usd"] * pos["remaining_frac"] * (gross_m * (1.0 - fee_r) - 1.0)
        pos["realized_pnl_usd"] += pnl
        equity += pnl
        out_lbl = f"💎 MOONBAG LIVE ({gross_m:.1f}x)" if pos["tps"][-1]["hit"] else "OPEN (MTM)"
        events.append({"time": last_ts, "mc": last_c * supply_est, "type": "MOON" if pos["tps"][-1]["hit"] else "MTM", "label": out_lbl})
        trades.append({"Symbol": symbol, "Entry Time": pos["entry_time"], "Exit Time": last_ts, "ATH MC ($)": pos["ath_mc"], "Entry MC ($)": pos["entry_mc"], "Peak MC ($)": pos["peak_price"] * supply_est, "Exit MC ($)": last_c * supply_est, "SL MC ($)": pos["sl_mc"], "Max Mult": round(pos["peak_price"] / pos["exec_entry_price"], 2), "Size ($)": round(pos["pos_usd"], 2), "PnL ($)": round(pos["realized_pnl_usd"], 2), "ROI (%)": round(pos["realized_pnl_usd"] / pos["pos_usd"] * 100.0, 1), "Outcome": out_lbl, "TPs Hit": ", ".join(pos["tps_hit"]) or "None", "_fibs_mc": pos["fibs_mc"]})

    if era_snap is None:
        era_snap = {"existed": False, "reason": "Δεν βρέθηκαν κεριά εντός του διαστήματος."}
    return {"trades": trades, "events": events, "equity_curve": pd.DataFrame(eq_pts), "metrics": compute_backtest_metrics(trades, initial_portfolio_usd, equity, max_dd, friction), "era_snapshot": era_snap}


# ==============================================================================
# TAB 6 ENGINE: US/CLOUD-FRIENDLY HYPERLIQUID + KRAKEN FUTURES SPOT BUY SCANNER
# (NEVER returns all 0s on Streamlit Cloud like geo-blocked Binance fapi!)
# ==============================================================================
def _parse_hyperliquid_payload(payload: list) -> tuple[pd.DataFrame, str]:
    target_assets = ["BTC", "ETH", "SOL", "BNB", "HYPE", "PUMP", "DOGE", "XRP", "LINK", "NEAR", "SUI"]
    if not isinstance(payload, list) or len(payload) < 2:
        return pd.DataFrame(), ""
    universe = payload[0].get("universe", [])
    ctxs = payload[1]
    ctx_by_name = {}
    for idx, meta in enumerate(universe):
        if idx < len(ctxs):
            ctx_by_name[meta.get("name", "")] = ctxs[idx]

    rows = []
    for sym in target_assets:
        c = ctx_by_name.get(sym)
        if not c:
            continue
        mark = float(c.get("markPx") or 0.0)
        oracle = float(c.get("oraclePx") or mark or 0.0)
        prev_day = float(c.get("prevDayPx") or mark or 0.0)
        if mark <= 0:
            continue
        chg24 = ((mark - prev_day) / prev_day * 100.0) if prev_day > 0 else 0.0
        # Hyperliquid funding is hourly decimal -> convert to 8h % and annualized %
        f_1h = float(c.get("funding") or 0.0)
        f8_pct = f_1h * 8.0 * 100.0
        f_yr_pct = f_1h * 24.0 * 365.0 * 100.0
        basis_pct = ((mark - oracle) / oracle * 100.0) if oracle > 0 else 0.0
        oi_usd = float(c.get("openInterest") or 0.0) * mark
        vol24 = float(c.get("dayNtlVlm") or 0.0)

        if f8_pct <= -0.002 and chg24 <= -2.0:
            sig = "🟢 SPOT BUY ALERT (Flush + Neg Funding)"
        elif chg24 <= -3.0 and basis_pct <= 0.02 and f8_pct <= 0.008:
            sig = "🟡 WATCH SPOT BUY (Dip + Spot ≥ Perp)"
        elif f8_pct >= 0.025 and chg24 >= 4.0:
            sig = "🔴 OVERHEATED LONGS (Κίνδυνος Flush)"
        else:
            sig = "⚪ NEUTRAL (Αναμονή Sweep)"

        rows.append({
            "Asset": sym,
            "Price ($)": round(mark, 4 if mark < 5 else 2),
            "24h %": round(chg24, 2),
            "Funding 8h": f"{f8_pct:+.4f}%",
            "Funding 1yr": f"{f_yr_pct:+.1f}%",
            "Perp vs Spot": f"{basis_pct:+.3f}%",
            "Open Interest": fmt_usd(oi_usd),
            "24h Volume": fmt_usd(vol24),
            "Spot Buy Signal": sig,
        })
    return pd.DataFrame(rows), "Hyperliquid Live Perps/Oracle API (Global / No Geo-Block)"


def _parse_kraken_futures_payload(payload: dict) -> tuple[pd.DataFrame, str]:
    sym_map = {
        "PF_XBTUSD": "BTC", "PF_ETHUSD": "ETH", "PF_SOLUSD": "SOL",
        "PF_BNBUSD": "BNB", "PF_DOGEUSD": "DOGE", "PF_XRPUSD": "XRP",
        "PF_LINKUSD": "LINK", "PF_NEARUSD": "NEAR", "PF_SUIUSD": "SUI",
    }
    tickers = payload.get("tickers") or []
    rows = []
    for t in tickers:
        s = t.get("symbol", "")
        if s not in sym_map:
            continue
        mark = float(t.get("markPrice") or t.get("last") or 0.0)
        idx_px = float(t.get("indexPrice") or mark or 0.0)
        open24 = float(t.get("open24h") or mark or 0.0)
        if mark <= 0:
            continue
        chg24 = ((mark - open24) / open24 * 100.0) if open24 > 0 else 0.0
        f_rel = float(t.get("fundingRate") or 0.0)
        f8_pct = f_rel * 8.0 * 100.0
        f_yr_pct = f_rel * 24.0 * 365.0 * 100.0
        basis_pct = ((mark - idx_px) / idx_px * 100.0) if idx_px > 0 else 0.0
        oi_usd = float(t.get("openInterest") or 0.0) * mark
        vol24 = float(t.get("volumeQuote") or 0.0)

        if f8_pct <= -0.002 and chg24 <= -2.0:
            sig = "🟢 SPOT BUY ALERT (Flush + Neg Funding)"
        elif chg24 <= -3.0 and basis_pct <= 0.02 and f8_pct <= 0.008:
            sig = "🟡 WATCH SPOT BUY (Dip + Spot ≥ Perp)"
        elif f8_pct >= 0.025 and chg24 >= 4.0:
            sig = "🔴 OVERHEATED LONGS (Κίνδυνος Flush)"
        else:
            sig = "⚪ NEUTRAL (Αναμονή Sweep)"

        rows.append({
            "Asset": sym_map[s],
            "Price ($)": round(mark, 4 if mark < 5 else 2),
            "24h %": round(chg24, 2),
            "Funding 8h": f"{f8_pct:+.4f}%",
            "Funding 1yr": f"{f_yr_pct:+.1f}%",
            "Perp vs Spot": f"{basis_pct:+.3f}%",
            "Open Interest": fmt_usd(oi_usd),
            "24h Volume": fmt_usd(vol24),
            "Spot Buy Signal": sig,
        })
    return pd.DataFrame(rows), "Kraken Futures Live API (Global / US-Friendly)"


@st.cache_data(ttl=45, show_spinner=False)
def fetch_live_spot_liquidation_scanner() -> tuple[pd.DataFrame, str]:
    # 1. Primary: Hyperliquid (Zero geo-block, includes HYPE & PUMP!)
    try:
        r = requests.post(
            "https://api.hyperliquid.xyz/info",
            json={"type": "metaAndAssetCtxs"},
            headers={**HEADERS, "Content-Type": "application/json"},
            timeout=10,
        )
        if r.status_code == 200:
            df_hl, src_hl = _parse_hyperliquid_payload(r.json())
            if not df_hl.empty:
                return df_hl, src_hl
    except Exception:
        pass

    # 2. Fallback: Kraken Futures Public API (Zero geo-block on US Streamlit Cloud)
    try:
        r = requests.get("https://futures.kraken.com/derivatives/api/v3/tickers", headers=HEADERS, timeout=10)
        if r.status_code == 200:
            df_kr, src_kr = _parse_kraken_futures_payload(r.json())
            if not df_kr.empty:
                return df_kr, src_kr
    except Exception:
        pass

    return pd.DataFrame(), "Offline"


def evaluate_liquidate_fun_signal(cluster_swept: bool, covered_ratio: float, spot_flow_pos: bool, cb_prem_pos: bool, sandbag_wall: bool, neg_funding: bool) -> dict:
    pts = (25 if cluster_swept else 0) + (30 if covered_ratio >= 1.05 else (12 if covered_ratio >= 0.95 else -15)) + (15 if spot_flow_pos else 0) + (10 if cb_prem_pos else 0) + (10 if sandbag_wall else 0) + (10 if neg_funding else 0)
    pts = max(0, min(100, pts))
    if covered_ratio < 0.95:
        verdict = "⛔ ΜΗΝ ΑΓΟΡΑΖΕΙΣ (CASCADE — Κόκκινο Covered)"
    elif pts >= 70:
        verdict = "🎯 ΙΣΧΥΡΟ SPOT BUY SIGNAL (Flush Absorbed)"
    elif pts >= 45:
        verdict = "🟡 WATCHLIST / ΜΙΚΡΟ SCALE-IN"
    else:
        verdict = "⚪ ΑΝΑΜΟΝΗ"
    return {"score": pts, "verdict": verdict}


def fmt_usd(val) -> str:
    if val is None or pd.isna(val):
        return "-"
    v = float(val)
    if abs(v) >= 1_000_000_000:
        return f"${v / 1_000_000_000:.2f}B"
    if abs(v) >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if abs(v) >= 1_000:
        return f"${v / 1_000:.1f}K"
    return f"${v:.2f}"


def render_copy_ca_bar(tk: dict):
    st.markdown(f"**📋 1-Click Copy CA — {tk['chain_badge']} `{tk['symbol']}` ({tk['name']}):**")
    c1, c2, c3, c4 = st.columns([3.2, 0.9, 0.9, 0.9])
    with c1:
        st.code(tk["ca"], language=None)
    with c2:
        st.link_button("🟢 GMGN", tk["gmgn_url"], use_container_width=True)
    with c3:
        st.link_button("🔵 Nansen", tk["nansen_url"], use_container_width=True)
    with c4:
        st.link_button("📊 DexScr", tk["dexscreener_url"], use_container_width=True)


def plot_journey(df_hist: pd.DataFrame, tk: dict, res: dict, chart_key: str, highlight_date=None):
    supply_est = tk["market_cap"] / tk["price_usd"] if tk["price_usd"] > 0 else 1.0
    df_p = df_hist.copy()
    for c in ("open", "high", "low", "close"):
        df_p[c] = df_p[c] * supply_est
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.58, 0.18, 0.24])
    fig.add_trace(go.Candlestick(x=df_p["time"], open=df_p["open"], high=df_p["high"], low=df_p["low"], close=df_p["close"], name="MC ($)"), row=1, col=1)
    fig.add_trace(go.Bar(x=df_p["time"], y=df_p["volume"], name="Volume ($)", marker_color="#388bfd", opacity=0.55), row=2, col=1)
    if highlight_date is not None:
        fig.add_vline(x=pd.Timestamp(highlight_date), line_color="#58a6ff", line_dash="dot", row=1, col=1)
    snap = res["trades"][-1].get("_fibs_mc") if res.get("trades") else res.get("era_snapshot", {}).get("fibs_mc")
    if snap:
        for lbl, k, col, dsh in [("ATH", "ath", "#f0883e", "dot"), ("Fib 0.618", "fib_618", "#3fb950", "dash"), ("Fib 0.786", "fib_786", "#00e676", "solid"), ("TP 1.618", "ext_1618", "#d2a8ff", "dash")]:
            if k in snap:
                fig.add_hline(y=snap[k], line_color=col, line_dash=dsh, annotation_text=f"{lbl}: {fmt_usd(snap[k])}", annotation_position="top right", row=1, col=1)
    ev_df = pd.DataFrame(res.get("events", []))
    if not ev_df.empty:
        for t_ev, sym, col, name in [("ENTRY", "triangle-up", "#00e676", "🎯 SIGNAL"), ("TP", "star", "#ffd700", "💰 TP"), ("MOON", "diamond", "#d2a8ff", "💎 MOONBAG"), ("SL", "x", "#f85149", "🛑 SL"), ("MTM", "circle", "#58a6ff", "📌 MTM")]:
            sub = ev_df[ev_df["type"] == t_ev]
            if not sub.empty:
                fig.add_trace(go.Scatter(x=sub["time"], y=sub["mc"], mode="markers+text", text=sub["label"], textposition="top center", marker=dict(symbol=sym, size=14, color=col), name=name), row=1, col=1)
    eq_df = res.get("equity_curve", pd.DataFrame())
    if not eq_df.empty:
        fig.add_trace(go.Scatter(x=eq_df["time"], y=eq_df["equity_usd"], mode="lines", name="Equity ($)", line=dict(color="#3fb950", width=2)), row=3, col=1)
    fig.update_layout(template="plotly_dark", height=640, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=35, b=10), title=f"📈 {tk['chain_badge']} {tk['symbol']} — Πορεία & Σήματα")
    st.plotly_chart(fig, use_container_width=True, key=chart_key)


# ==============================================================================
# SIDEBAR
# ==============================================================================
native_px = get_native_prices_usd()
with st.sidebar:
    st.title("💎 TYRELLE 1000x")
    st.caption(f"SOL ≈ ${native_px['SOL']:.0f} • BNB ≈ ${native_px['BNB']:.0f}")
    selected_chains = st.multiselect("Chains", list(CHAINS.keys()), default=list(CHAINS.keys()), key="sf_chains") or ["Solana"]
    selected_chains_tuple = tuple(selected_chains)

    portfolio_usd = st.number_input("Portfolio ($)", min_value=100.0, value=5000.0, step=250.0, key="sf_port")
    risk_per_trade_usd = st.number_input("Max Ρίσκο / Trade ($)", min_value=10.0, value=100.0, step=25.0, key="sf_risk")
    whale_threshold = st.number_input("Όριο Whale ($)", min_value=250.0, value=1000.0, step=250.0, key="sf_whale")

    st.divider()
    blacklist_raw = st.text_input("🚫 Απόκρυψη Tickers (Blacklist)", value="CLAUDIA, CLAUDE", help="Βάλε tickers με κόμμα που δεν θες να βλέπεις ποτέ στα scans.", key="sf_bl")
    blacklist_tuple = tuple(sorted({x.strip().upper() for x in blacklist_raw.split(",") if x.strip()}))

    sm_csv = st.file_uploader("Upload Smart Wallets CSV", type=["csv"], key="sf_csv")
    sm_paste = st.text_area("Ή paste Wallets", height=55, key="sf_paste")
    tracked_wallets = parse_smart_wallets_input(sm_csv, sm_paste)
    ignore_mev = st.checkbox("Φιλτράρισμα MEV Wicks", value=True, key="sf_mev")
    limit_per_chain = st.slider("Tokens / Chain", 4, 15, 10, key="sf_lim")

st.title("💎 TYRELLE 1000x MULTI-CHAIN APEX TERMINAL")
t1, t2, t3, t4, t5, t6 = st.tabs([
    "📡 1. Live Scanner (Fresh + Wave 2)",
    "💎 2. Early Hunter (Strict Fresh + RugCheck)",
    "🔬 3. Inspector + Flow",
    "⚖️ 4. Position Sizer",
    "🧪 5. 1000x Backtest (2022–2026)",
    "🔥 6. Liquidate.fun + Live Majors Radar",
])

# ==============================================================================
# TAB 1: LIVE SCANNER (NO ANCIENT DINOSAURS UNLESS ACTIVE WAVE-2 SIGNAL!)
# ==============================================================================
with t1:
    st.subheader("📡 Live Multi-Chain Scanner (Φρέσκα + Ενεργά Wave-2 Σήματα Μόνο)")
    s1_c1, s1_c2, s1_c3, s1_c4 = st.columns([1.2, 1.2, 1.5, 1.2])
    with s1_c1:
        t1_max_age_days = st.slider("Max Ηλικία (ημέρες — Tyrelle ≤30d)", 3, 60, 30, key="t1_age")
    with s1_c2:
        t1_max_ath_m = st.number_input("Max ATH ($M — Κόβει δεινόσαυρους)", min_value=5.0, max_value=500.0, value=60.0, step=10.0, key="t1_maxath")
    with s1_c3:
        t1_allow_old_wave2 = st.checkbox("Επιτρέπονται παλιά (>Max) ΜΟΝΟ αν έχουν ενεργό Wave-2 Σήμα", value=True, key="t1_w2")
    with s1_c4:
        st.write("")
        run_s1 = st.button("🔄 Σάρωση Τώρα", type="primary", use_container_width=True, key="b_t1")

    if run_s1:
        st.session_state.pop("s1_df", None)
        st.session_state.pop("s1_store", None)
        with st.spinner("Σαρώνω φρέσκα trending & Wave-2 setups (χωρίς απαρχαιωμένα 200M coins)..."):
            toks = fetch_scanner_tokens(selected_chains_tuple, limit_per_chain, blacklist_tuple)
            rows, store1 = [], {}
            prog = st.progress(0)
            for i, t in enumerate(toks):
                dfc = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "hour", 4, 120)
                if dfc.empty:
                    dfc = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "hour", 1, 120)
                wy = analyze_candles_and_wyckoff(dfc, t["market_cap"], t["price_usd"], ignore_mev)
                ap = score_apex_setup(wy["ath_mc"], t["market_cap"], wy["drawdown_pct"], wy["vol_compression_ratio"], t["liquidity_usd"], t["age_days"], t["buys_24h"], t["sells_24h"], of_absorbed=wy["of_absorbed"])

                # STRICT ANTI-DINOSAUR RULE:
                # 1. Cut coins whose ATH exceeded max_ath_m (e.g. >$60M dinosaurs unless active signal)
                # 2. Cut old coins (> t1_max_age_days) UNLESS they have an ACTIVE Wave-2 signal!
                is_fresh = (t["age_days"] <= t1_max_age_days) and (wy["ath_mc"] <= t1_max_ath_m * 1_000_000.0)
                is_wave2_exception = t1_allow_old_wave2 and ap["has_active_signal"] and (wy["ath_mc"] <= 120_000_000.0)
                if not (is_fresh or is_wave2_exception):
                    prog.progress((i + 1) / max(1, len(toks)))
                    continue

                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                store1[key] = t
                rows.append({
                    "Coin": key,
                    "APEX Score": ap["total_score"],
                    "Verdict": ap["verdict"],
                    "Τύπος": "🆕 Fresh" if is_fresh else "🌊 Old Wave-2 Signal",
                    "MC": fmt_usd(t["market_cap"]),
                    "ATH": fmt_usd(wy["ath_mc"]),
                    "DD %": round(wy["drawdown_pct"], 1),
                    "Age (d)": round(t["age_days"], 1),
                    "GMGN": t["gmgn_url"],
                })
                prog.progress((i + 1) / max(1, len(toks)))
            prog.empty()
            st.session_state["s1_df"] = pd.DataFrame(rows)
            st.session_state["s1_store"] = store1
            st.session_state["s1_n"] = st.session_state.get("s1_n", 0) + 1

    df1 = st.session_state.get("s1_df", pd.DataFrame())
    st1_map = st.session_state.get("s1_store", {})
    n1 = st.session_state.get("s1_n", 0)
    if not df1.empty:
        df1 = df1.sort_values("APEX Score", ascending=False).reset_index(drop=True)
        st.dataframe(df1, use_container_width=True, hide_index=True, key=f"tbl1_{n1}", column_config={"APEX Score": st.column_config.ProgressColumn("APEX Score", min_value=0, max_value=100, format="%d"), "DD %": st.column_config.NumberColumn("DD %", format="-%.1f%%"), "GMGN": st.column_config.LinkColumn("GMGN", display_text="Open GMGN")})
        ch1 = st.selectbox("📋 1-Click Copy CA:", df1["Coin"].tolist(), key=f"sel1_{n1}")
        if ch1 in st1_map:
            render_copy_ca_bar(st1_map[ch1])
    else:
        st.caption("Πάτα **🔄 Σάρωση Τώρα** — εμφανίζει μόνο φρέσκα (≤30 ημερών) ή παλιά ΜΟΝΟ αν έχουν ενεργό Wave-2 σήμα.")

# ==============================================================================
# TAB 2: EARLY HUNTER (STRICT FRESH MIGRATED ONLY + RUGCHECK + DAY SIGNALS)
# ==============================================================================
with t2:
    st.subheader("💎 Early Hunter — Αυστηρά Φρέσκα Migrated (Χωρίς Παλιά!) + RugCheck + Σήματα Ημέρας")
    e1, e2, e3, e4 = st.columns(4)
    with e1:
        eh_age = st.slider("Max Πραγματική Ηλικία (ώρες)", 4, 120, 48, step=4, key="eh_a")
    with e2:
        eh_top10 = st.slider("Max Top10 % (RugCheck)", 15, 60, 35, key="eh_t")
    with e3:
        eh_sl = st.selectbox("Stop-Loss (Backtest)", ["No Stop-Loss (Χωρίς SL)", "Tight 20%", "Wide 40%"], key="eh_s")
    with e4:
        st.write("")
        run_eh = st.button("💎 Σάρωση Φρέσκων Διαμαντιών", type="primary", use_container_width=True, key="b_t2")

    if run_eh:
        st.session_state.pop("e_df", None)
        st.session_state.pop("e_store", None)
        with st.spinner(f"Σαρώνω ΑΥΣΤΗΡΑ φρέσκα pools (≤{eh_age}h, 3 σελίδες new_pools) + RugCheck/GoPlus..."):
            mtoks = fetch_early_migrated_tokens(selected_chains_tuple, max(limit_per_chain, 12), max_age_hours=float(eh_age), blacklist=blacklist_tuple)
            erows, estore = [], {}
            prog = st.progress(0)
            for i, t in enumerate(mtoks):
                if t["sells_24h"] < 6:
                    prog.progress((i + 1) / max(1, len(mtoks)))
                    continue
                saf = fetch_token_safety(t["chain"], t["ca"])
                dfe = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "minute", 15, 300)
                if dfe.empty:
                    dfe = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "hour", 1, 150)
                wy = analyze_candles_and_wyckoff(dfe, t["market_cap"], t["price_usd"], ignore_mev)
                # Double-check ATH is not an ancient $50M+ coin
                if wy["ath_mc"] > 30_000_000:
                    prog.progress((i + 1) / max(1, len(mtoks)))
                    continue
                ehs = score_early_migrated_setup(wy["ath_mc"], t["market_cap"], wy["drawdown_pct"], wy["vol_compression_ratio"], t["liquidity_usd"], t["age_hours"], t["buys_24h"], t["sells_24h"], t["vol_24h"])
                dia = evaluate_early_diamond(ehs, saf, float(eh_top10), 10.0, 50)
                btr = run_zero_lookahead_backtest(dfe, t["symbol"], t["market_cap"], t["price_usd"], portfolio_usd, risk_per_trade_usd, sl_mode=eh_sl, min_ath_mc=40_000.0, ignore_mev_wicks=ignore_mev, warmup_bars=4, cooldown_bars=2)
                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                estore[key] = {"tk": t, "df": dfe, "res": btr, "dia": dia}
                erows.append({
                    "Coin": key,
                    "Diamond": "💎 YES" if dia["is_diamond"] else "🚫 NO",
                    "Score": dia["diamond_score"],
                    "RugCheck": dia["safety_badge"],
                    "Stage": ehs["stage"],
                    "MC": fmt_usd(t["market_cap"]),
                    "1st ATH": fmt_usd(wy["ath_mc"]),
                    "DD %": round(wy["drawdown_pct"], 1),
                    "Age (h)": round(t["age_hours"], 1),
                    "Sells": t["sells_24h"],
                    "BT PnL": round(btr["metrics"]["net_pnl_usd"], 2),
                    "_d": dia["is_diamond"],
                })
                prog.progress((i + 1) / max(1, len(mtoks)))
            prog.empty()
            st.session_state["e_df"] = pd.DataFrame(erows)
            st.session_state["e_store"] = estore
            st.session_state["e_n"] = st.session_state.get("e_n", 0) + 1

    edf = st.session_state.get("e_df", pd.DataFrame())
    emap = st.session_state.get("e_store", {})
    en = st.session_state.get("e_n", 0)
    if not edf.empty:
        n_d = int(edf["_d"].sum())
        st.caption(f"Βρέθηκαν **{len(edf)}** αυστηρά φρέσκα Migrated pools (≤{eh_age}h) • **💎 {n_d} Διαμάντια** πέρασαν RugCheck.")
        only_d = st.checkbox("💎 Μόνο τα Διαμάντια (Strict RugCheck PASS)", value=(n_d > 0), key=f"ef_{en}")
        vdf = edf[edf["_d"]].copy() if only_d else edf.copy()
        vdf = vdf.sort_values(["_d", "Score"], ascending=[False, False]).reset_index(drop=True)
        if not vdf.empty:
            st.dataframe(vdf.drop(columns=["_d"]), use_container_width=True, hide_index=True, key=f"tble_{en}")
            che = st.selectbox("🔎 Επίλεξε Φρέσκο Coin:", vdf["Coin"].tolist(), key=f"sele_{en}")
            if che in emap:
                item_e = emap[che]
                tk_e, df_e_raw = item_e["tk"], item_e["df"]
                render_copy_ca_bar(tk_e)
                for rl in item_e["dia"]["reasons"]:
                    st.write(rl)

                st.divider()
                st.markdown("### 📅 Σήματα Ημέρας για το Επιλεγμένο Early Hunter")
                dc1, dc2, dc3 = st.columns(3)
                with dc1:
                    eh_sig_day = st.date_input("Ημέρα Ελέγχου Σήματος", value=datetime.date.today(), min_value=datetime.date(2022, 1, 1), max_value=datetime.date.today(), key=f"eh_sday_{en}_{che}")
                with dc2:
                    eh_sig_win = st.selectbox("Παράθυρο", ["Ακριβώς (±0d)", "±1 ημέρα", "±3 ημέρες"], index=1, key=f"eh_swin_{en}_{che}")
                with dc3:
                    eh_sig_sl = st.selectbox("Stop-Loss", ["No Stop-Loss (Χωρίς SL)", "Tight 20%", "Wide 40%"], key=f"eh_ssl_{en}_{che}")

                w_d = 0 if "±0d" in eh_sig_win else (1 if "±1" in eh_sig_win else 3)
                d_s, d_e = eh_sig_day - datetime.timedelta(days=w_d), eh_sig_day + datetime.timedelta(days=w_d)
                day_res = run_zero_lookahead_backtest(
                    df_e_raw, tk_e["symbol"], tk_e["market_cap"], tk_e["price_usd"],
                    portfolio_usd, risk_per_trade_usd,
                    strategy_mode="Wave-1 Pullback + Order Flow Absorption",
                    pullback_min_pct=25.0, pullback_max_pct=82.0, sl_mode=eh_sig_sl,
                    min_ath_mc=20_000.0, max_vol_ratio=0.95, ignore_mev_wicks=ignore_mev,
                    warmup_bars=4, cooldown_bars=2, start_date=d_s, end_date=d_e,
                )
                if day_res["trades"]:
                    st.success(f"🎯 **ΕΔΩΣΕ ΣΗΜΑ ({len(day_res['trades'])} trade)** στο διάστημα {d_s} – {d_e}!")
                    d_tdf = pd.DataFrame(day_res["trades"]).drop(columns=["_fibs_mc"], errors="ignore")
                    for col in ["ATH MC ($)", "Entry MC ($)", "Peak MC ($)", "Exit MC ($)", "SL MC ($)"]:
                        if col in d_tdf.columns:
                            d_tdf[col] = d_tdf[col].apply(lambda v: "ΧΩΡΙΣ SL" if (col == "SL MC ($)" and v == 0) else fmt_usd(v))
                    st.dataframe(d_tdf, use_container_width=True, hide_index=True, key=f"eh_dtbl_{en}_{che}")
                else:
                    st.warning(f"⏳ **ΔΕΝ έδωσε σήμα** ({d_s} – {d_e}) — {day_res.get('era_snapshot', {}).get('reason', '')}")

                if not df_e_raw.empty:
                    plot_journey(df_e_raw, tk_e, day_res if day_res["trades"] else item_e["res"], chart_key=f"plte_{en}_{che}", highlight_date=eh_sig_day)
        else:
            st.warning("Κανένα φρέσκο coin δεν πέρασε το αυστηρό RugCheck αυτή τη στιγμή. Ξετσέκαρε το «Μόνο τα Διαμάντια» για να δεις όλα τα φρέσκα pools.")
    else:
        st.info("Πάτα **💎 Σάρωση Φρέσκων Διαμαντιών** — δεν φέρνει ΠΟΤΕ παλιά 200M coins, μόνο αληθινά φρέσκα Migrated pools.")

# ==============================================================================
# TAB 3: INSPECTOR + ORDER FLOW
# ==============================================================================
with t3:
    q3 = st.text_input("Ticker ή CA (SOL / BSC 0x / Robinhood 0x)", key="q3")
    if st.button("🔎 Search Όλα τα Chains", type="primary", key="b_t3") and q3:
        st.session_state["m3"] = search_multi_chain_token(q3, selected_chains)
    m3 = st.session_state.get("m3", [])
    if m3:
        labels3 = [f"{m['chain_badge']} {m['symbol']} — {m['name']} (MC: {fmt_usd(m['market_cap'])}, Age: {m['age_days']:.1f}d)" for m in m3]
        i3 = st.selectbox("Επίλεξε:", range(len(labels3)), format_func=lambda i: labels3[i], key="s3_i")
        tok3 = m3[i3]
        render_copy_ca_bar(tok3)
        tr3 = fetch_pool_trades_geckoterminal(tok3["gecko_network"], tok3["pair_address"])
        of3 = analyze_order_flow(tr3, tok3["chain"], whale_threshold, tracked_wallets)
        saf3 = fetch_token_safety(tok3["chain"], tok3["ca"])
        st.info(f"**Order Flow:** {of3['verdict']} | **Whale Net Delta:** {fmt_usd(of3['whale_net_delta_usd'])} | **Buy Pressure:** {of3['buy_pressure_pct']:.1f}%")
        if saf3.get("ok"):
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Top 10 Holders", f"{saf3['top10_pct']:.1f}%", saf3["source"])
            k2.metric("LP Locked", f"{saf3['lp_locked_pct']:.1f}%")
            k3.metric(saf3["safe_flag_1_lbl"], "✅ YES" if saf3["safe_flag_1"] else "❌ NO")
            k4.metric(saf3["safe_flag_2_lbl"], "✅ YES" if saf3["safe_flag_2"] else "❌ NO")

# ==============================================================================
# TAB 4: POSITION SIZER
# ==============================================================================
with t4:
    a4 = st.number_input("Wave 1 ATH MC ($)", 50_000.0, 1e9, 10_000_000.0, step=500_000.0, key="a4")
    l4 = st.number_input("Swing Low MC ($)", 5_000.0, 1e9, 200_000.0, step=50_000.0, key="l4")
    c4 = st.number_input("Entry MC ($)", 10_000.0, 1e9, 3_500_000.0, step=100_000.0, key="c4")
    s4 = st.selectbox("Stop-Loss", ["No Stop-Loss (Χωρίς SL — Hold / Zero)", "Tight Stop (20%)", "Wide Stop (40%)"], key="s4")
    pl4 = build_trade_plan(portfolio_usd, risk_per_trade_usd, compute_fib_levels(l4, a4), c4, s4)
    if pl4:
        st.metric("Θέση ($)", fmt_usd(pl4["position_usd"]), f"R:R 1:{pl4['rr_ratio']:.1f} | BE WR: {pl4['breakeven_winrate']:.0f}%")
        df_tp4 = pd.DataFrame(pl4["tps"])
        df_tp4["Target MC ($)"] = df_tp4["Target MC ($)"].apply(fmt_usd)
        st.dataframe(df_tp4, use_container_width=True, hide_index=True, key="t4_tps")

# ==============================================================================
# TAB 5: 1000x & ERA BACKTEST (2022–2026)
# ==============================================================================
with t5:
    today = datetime.date.today()
    min_22 = datetime.date(2022, 1, 1)
    b1, b2, b3, b4 = st.columns(4)
    with b1:
        d_from = st.date_input("Από", datetime.date(2022, 1, 1), min_22, today, key="df5")
    with b2:
        d_to = st.date_input("Έως", today, min_22, today, key="dt5")
    with b3:
        tf5 = st.selectbox("Timeframe", ["1d (2022–2026)", "4h (~150d)", "1h (~40d)"], key="tf5")
    with b4:
        sl5 = st.selectbox("Stop-Loss", ["No Stop-Loss (Χωρίς SL)", "Tight 20%", "Wide 40%"], key="sl5")
    mb5 = st.selectbox("Moonbag (25%)", ["Trailing Moonbag (-40% από Peak μετά το 5x)", "Pure Diamond Moonbag (Hold για $1B / Wave 3)"], key="mb5")
    inc_h = st.checkbox("🏆 Συμπερίληψη $100M–$1B Runners (BONK, WIF, POPCAT, FARTCOIN, FLOKI κ.ά.)", value=True, key="ih5")
    if st.button("🚀 Εκτέλεση 1000x Backtest", type="primary", use_container_width=True, key="b_t5"):
        st.session_state.pop("b5_df", None)
        with st.spinner("Τρέχω Zero Look-Ahead Backtest..."):
            toks5, seen5 = [], set()
            if inc_h:
                for t in fetch_historic_billion_runners(selected_chains_tuple):
                    if (t["chain"], t["ca"].lower()) not in seen5:
                        toks5.append(t)
                        seen5.add((t["chain"], t["ca"].lower()))
            for t in fetch_scanner_tokens(selected_chains_tuple, 5, blacklist_tuple):
                if (t["chain"], t["ca"].lower()) not in seen5:
                    toks5.append(t)
                    seen5.add((t["chain"], t["ca"].lower()))
            u5, a5, l5, d22_5 = {"1d (2022–2026)": ("day", 1, 1000, True), "4h (~150d)": ("hour", 4, 1000, False), "1h (~40d)": ("hour", 1, 1000, False)}[tf5]
            srows, smap, all_tr = [], {}, []
            for tk in toks5:
                dfh = fetch_ohlcv_geckoterminal(tk["gecko_network"], tk["pair_address"], u5, a5, l5, deep_history_2022=d22_5)
                r5 = run_zero_lookahead_backtest(dfh, tk["symbol"], tk["market_cap"], tk["price_usd"], portfolio_usd, risk_per_trade_usd, sl_mode=sl5, moonbag_mode=mb5, ignore_mev_wicks=ignore_mev, start_date=d_from, end_date=d_to)
                key = f"{tk['chain_badge']} {tk['symbol']} ({tk['ca'][:6]}…)"
                smap[key] = {"tk": tk, "df": dfh, "res": r5}
                has_s = len(r5["trades"]) > 0
                if has_s:
                    all_tr.extend(r5["trades"])
                srows.append({"Coin": key, "Chain": tk["chain_short"], "Σήμα;": f"🎯 ΝΑΙ ({len(r5['trades'])})" if has_s else ("⏳ ΟΧΙ" if r5["era_snapshot"].get("existed") else "❌ Πριν"), "Peak Mult": f"{max(x['Max Mult'] for x in r5['trades']):.1f}x" if has_s else "-", "Net PnL ($)": round(r5["metrics"]["net_pnl_usd"], 2) if has_s else 0.0, "Outcome": r5["trades"][-1]["Outcome"] if has_s else "-", "_s": has_s})
            st.session_state["b5_df"] = pd.DataFrame(srows)
            st.session_state["b5_map"] = smap
            st.session_state["b5_tr"] = all_tr
            st.session_state["b5_n"] = st.session_state.get("b5_n", 0) + 1
    df5 = st.session_state.get("b5_df", pd.DataFrame())
    map5 = st.session_state.get("b5_map", {})
    n5 = st.session_state.get("b5_n", 0)
    if not df5.empty:
        only_s = st.checkbox("🎯 Μόνο όσα έδωσαν Σήμα", value=True, key=f"sf5_{n5}")
        v5 = df5[df5["_s"]].copy() if only_s else df5.copy()
        v5 = v5.sort_values(["_s", "Net PnL ($)"], ascending=[False, False]).reset_index(drop=True)
        if not v5.empty:
            st.dataframe(v5.drop(columns=["_s"]), use_container_width=True, hide_index=True, key=f"tbl5_{n5}")
            ch5 = st.selectbox("🔎 Επίλεξε Coin:", v5["Coin"].tolist(), key=f"sel5_{n5}")
            if ch5 in map5:
                render_copy_ca_bar(map5[ch5]["tk"])
                if not map5[ch5]["df"].empty:
                    plot_journey(map5[ch5]["df"], map5[ch5]["tk"], map5[ch5]["res"], chart_key=f"plt5_{n5}_{ch5}")
                if map5[ch5]["res"]["trades"]:
                    st.dataframe(pd.DataFrame(map5[ch5]["res"]["trades"]).drop(columns=["_fibs_mc"], errors="ignore"), use_container_width=True, hide_index=True, key=f"log5_{n5}")

# ==============================================================================
# TAB 6: LIQUIDATE.FUN EMBEDDED TERMINAL + LIVE HYPERLIQUID/KRAKEN SPOT RADAR
# ==============================================================================
with t6:
    st.subheader("🔥 Liquidate.fun Terminal & Live Spot Buy Radar (Hyperliquid / Kraken API)")

    col_rad, col_sc = st.columns([1.6, 1])
    with col_rad:
        c_b1, c_b2 = st.columns([1.2, 1])
        with c_b1:
            if st.button("🔄 Ανανέωση Live Majors", type="primary", use_container_width=True, key="b_t6_scan"):
                fetch_live_spot_liquidation_scanner.clear()
        with c_b2:
            st.link_button("↗️ Άνοιγμα Liquidate.fun (Full Screen)", "https://liquidate.fun/", use_container_width=True)

        df_ls, src_ls = fetch_live_spot_liquidation_scanner()
        if not df_ls.empty:
            st.caption(f"Live Πηγή: **{src_ls}** (Χωρίς geo-block στο Streamlit Cloud)")
            st.dataframe(df_ls, use_container_width=True, hide_index=True, key="tbl_t6_live")
        else:
            st.error("Δεν ήταν δυνατή η σύνδεση με Hyperliquid / Kraken Futures API αυτή τη στιγμή.")

    with col_sc:
        st.markdown("#### 🎯 Liquidate.fun Spot Buy Scorer")
        lf_sw = st.checkbox("Χτυπήθηκε Long Liquidation Cluster;", value=True, key="lf_sw")
        lf_cov = st.number_input("Covered Ratio (από το board)", 0.1, 5.0, 1.15, 0.05, key="lf_cov")
        lf_sp = st.checkbox("Spot Order Flow θετικό;", value=True, key="lf_sp")
        lf_cb = st.checkbox("Coinbase Premium (CB) θετικό;", value=False, key="lf_cb")
        lf_wl = st.checkbox("Sandbag Buy Wall ($8M+) από κάτω;", value=True, key="lf_wl")
        lf_fn = st.checkbox("Funding αρνητικό / χαμηλό;", value=True, key="lf_fn")
        lfr = evaluate_liquidate_fun_signal(lf_sw, lf_cov, lf_sp, lf_cb, lf_wl, lf_fn)
        st.metric("Spot Buy Score", f"{lfr['score']} / 100", lfr["verdict"])

    st.divider()
    st.markdown("#### 🖥️ Live Liquidate.fun Board")
    components.iframe("https://liquidate.fun/", height=780, scrolling=True)
