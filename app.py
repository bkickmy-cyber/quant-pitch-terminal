import datetime
from zoneinfo import ZoneInfo
import os as _os
import re
import sys as _sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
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
    page_title="TYRELLE 1000x + NEWS NARRATIVE + LIQUIDATE TERMINAL",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp { background-color: #0b0e14; color: #e6edf3; }
    .cmd-long {
        background: #0d2318; border-left: 5px solid #00e676;
        border-radius: 8px; padding: 14px 16px; margin: 8px 0;
    }
    .cmd-short {
        background: #261014; border-left: 5px solid #f85149;
        border-radius: 8px; padding: 14px 16px; margin: 8px 0;
    }
    .cmd-info {
        background: #131c2e; border-left: 5px solid #58a6ff;
        border-radius: 8px; padding: 12px 16px; margin: 8px 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

HEADERS = {"User-Agent": "Mozilla/5.0 (TyrelleCompleteTerminal/14.0)"}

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

EXCLUDED_BASE_SYMBOLS = {
    "SOL", "WSOL", "USDC", "USDT", "USD1", "USDS", "DAI", "BUSD", "FDUSD", "PYUSD", "TUSD",
    "WBNB", "BNB", "WETH", "ETH", "WBTC", "BTC", "CBBTC", "TBTC", "JLP", "MSOL", "JITOSOL",
    "BNSOL", "BSOL", "INF", "JUPSOL", "STETH", "WSTETH", "CAKE", "XRP", "ADA", "TRX",
}

NEWS_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "will", "have", "are", "was", "were",
    "been", "has", "had", "not", "but", "what", "when", "where", "who", "why", "how", "about",
    "after", "over", "into", "more", "new", "says", "said", "crypto", "bitcoin", "market",
    "price", "today", "news", "update", "report", "just", "now", "could", "would", "should",
    "their", "they", "them", "your", "our", "its", "out", "off", "all", "can", "may", "year",
    "years", "million", "billion", "percent", "amid", "rally", "drop", "surge", "falls", "rises",
    "reuters", "bloomberg", "coindesk", "cointelegraph", "yahoo", "finance", "cnbc", "decrypt",
}

HISTORIC_RUNNERS = {
    "Solana": [
        "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
        "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
        "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",
        "9BB6NFEcjBCtnNLFko2FqVQBq8HHM13kCyYcdQbgpump",
        "2qEHjDLDLbuBgRYvsxhc5D6uDWAivNFZGan56P1tpump",
        "63LfDmNb3MQ8mw9MtZ2To9bEA2M71kZUUGq5tiJxcqj9",
        "ED5nyyWEzpPPiWimP8vYm7sD7TD3LAt3Q3gRTWHzPJBY",
        "CzLSujWBLFsSjncfkh59rUFqvafWcY5tzedWJSuypump",
        "2zMMhcVQEXDtdEjfvsFS7S7D5oUodfJHE8vd1gnBouau",
        "J3NKxxXZcnNiMjKw9hYb2K4LUxgwB6t1FtPtQVsv3KFr",
        "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk",
    ],
    "Binance (BSC)": [
        "0xfb5b838b6cfeedc2873ab27866079ac55363d37e",
        "0xc748673057861a797275cd8a068abb95a902e8de",
        "0x0df0587216a4a1bb7d5082fdc491d93d2dd4b413",
    ],
    "Robinhood Chain": [],
}

_OHLCV_CACHE: dict[tuple, tuple[float, pd.DataFrame]] = {}
_LAST_GECKO_REQ_TS = 0.0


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
    if abs(v) >= 1.0:
        return f"${v:,.2f}"
    if abs(v) >= 0.01:
        return f"${v:.4f}"
    return f"${v:.6f}"


def fmt_px(val) -> str:
    """Exact readable price (no K truncation for BTC/ETH entries so the user can type it directly!)."""
    if val is None or pd.isna(val) or float(val) <= 0:
        return "-"
    v = float(val)
    if v >= 1000:
        return f"${v:,.1f}"
    if v >= 10:
        return f"${v:,.2f}"
    if v >= 0.1:
        return f"${v:.4f}"
    return f"${v:.6f}"


def _gecko_get(url: str, timeout: int = 10) -> dict | None:
    global _LAST_GECKO_REQ_TS
    for attempt in range(2):
        elapsed = time.time() - _LAST_GECKO_REQ_TS
        if elapsed < 0.28:
            time.sleep(0.28 - elapsed)
        _LAST_GECKO_REQ_TS = time.time()
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
        except Exception:
            time.sleep(0.3)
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
            r = requests.get(url, headers=HEADERS, timeout=5)
            if r.status_code == 200:
                for p in (r.json().get("pairs") or []):
                    if p.get("quoteToken", {}).get("symbol") in ("USDC", "USDT"):
                        defaults[sym] = float(p.get("priceUsd", defaults[sym]))
                        break
        except Exception:
            pass
    return defaults


def _normalize_dexscreener_pair(p: dict, earliest_created_ms: int | None = None, native_px: dict | None = None) -> dict | None:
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
    created_ms = earliest_created_ms or p.get("pairCreatedAt")
    age_days = ((time.time() * 1000 - created_ms) / 86_400_000) if created_ms else 999.0
    tx24 = p.get("txns", {}).get("h24", {})
    tx1 = p.get("txns", {}).get("h1", {})
    tx5 = p.get("txns", {}).get("m5", {})
    vol = p.get("volume", {})
    vol_24h = float(vol.get("h24") or 0)
    vol_1h = float(vol.get("h1") or 0)
    vol_5m = float(vol.get("m5") or 0)

    # Detect launchpad / pump.fun (Tyrelle anti-vampire rule: Pump.fun ends with 'pump' on Solana!)
    dex_id = str(p.get("dexId") or "").lower()
    is_pumpfun = (chain_name == "Solana") and (ca.lower().endswith("pump") or "pump" in dex_id)
    is_fourmeme = (chain_name == "Binance (BSC)") and ("four" in dex_id or ca.lower().endswith("4444"))

    # Estimate Fees in Native Coin (SOL / BNB) — Tyrelle uses 5 SOL fees (Migrated) & 10 SOL fees (Trending)!
    npx = native_px or {"SOL": 180.0, "BNB": 650.0, "ETH": 3200.0}
    nat_sym = "BNB" if cfg["short"] == "BSC" else ("ETH" if cfg["short"] == "HOOD" else "SOL")
    nat_p = float(npx.get(nat_sym, 180.0))
    est_fees_native = (vol_24h * 0.01) / nat_p if nat_p > 0 else 0.0

    return {
        "chain": chain_name,
        "chain_short": cfg["short"],
        "chain_badge": cfg["badge"],
        "gecko_network": cfg["gecko_network"],
        "dexscreener_id": cid,
        "ca": ca,
        "pair_address": p.get("pairAddress", ""),
        "dex_id": dex_id,
        "is_pumpfun": is_pumpfun,
        "is_fourmeme": is_fourmeme,
        "launchpad_tag": "💊 Pump.fun" if is_pumpfun else ("🟡 Four.meme" if is_fourmeme else f"DEX ({dex_id[:8]})"),
        "symbol": str(p.get("baseToken", {}).get("symbol") or "UNKNOWN").strip(),
        "name": str(p.get("baseToken", {}).get("name") or "Unknown").strip(),
        "price_usd": float(p.get("priceUsd") or 0),
        "market_cap": mc,
        "liquidity_usd": liq,
        "vol_24h": vol_24h,
        "vol_1h": vol_1h,
        "vol_5m": vol_5m,
        "est_fees_native": round(est_fees_native, 2),
        "nat_sym": nat_sym,
        "chg_24h": float(p.get("priceChange", {}).get("h24") or 0),
        "chg_1h": float(p.get("priceChange", {}).get("h1") or 0),
        "buys_24h": int(tx24.get("buys") or 0),
        "sells_24h": int(tx24.get("sells") or 0),
        "buys_1h": int(tx1.get("buys") or 0),
        "sells_1h": int(tx1.get("sells") or 0),
        "buys_5m": int(tx5.get("buys") or 0),
        "sells_5m": int(tx5.get("sells") or 0),
        "age_days": max(0.01, age_days),
        "age_hours": max(0.1, age_days * 24.0),
        "gmgn_url": f"https://gmgn.ai/{cfg['gmgn_chain']}/token/{ca}",
        "nansen_url": f"https://app.nansen.ai/token-god-mode?tokenAddress={ca}&chain={cfg['nansen_chain']}",
        "dexscreener_url": f"https://dexscreener.com/{cid}/{ca}",
    }


def _dedupe_and_clean_tokens(tok_list: list[dict], blacklist_symbols: set[str] | None = None) -> list[dict]:
    bl = EXCLUDED_BASE_SYMBOLS | {s.strip().upper() for s in (blacklist_symbols or set()) if s.strip()}
    seen_ca, seen_sym, clean = set(), set(), []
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


def fetch_tokens_by_chain_and_addresses(chain_name: str, addresses: list[str], native_px: dict | None = None) -> list[dict]:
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
                r = requests.get(url, headers=HEADERS, timeout=8)
                if r.status_code == 200:
                    payload = r.json()
                    pairs = payload if isinstance(payload, list) else (payload.get("pairs") or [])
                    if pairs:
                        break
            except Exception:
                continue

        earliest_by_ca: dict[str, int] = {}
        for p in pairs:
            if p.get("chainId") != cid:
                continue
            ca, c_ms = p.get("baseToken", {}).get("address"), p.get("pairCreatedAt")
            if ca and c_ms:
                k = ca.lower()
                if k not in earliest_by_ca or c_ms < earliest_by_ca[k]:
                    earliest_by_ca[k] = int(c_ms)

        best_by_ca = {}
        for p in pairs:
            if p.get("chainId") != cid:
                continue
            ca = p.get("baseToken", {}).get("address")
            if not ca:
                continue
            norm = _normalize_dexscreener_pair(p, earliest_created_ms=earliest_by_ca.get(ca.lower()), native_px=native_px)
            if not norm:
                continue
            k = norm["ca"].lower()
            if k not in best_by_ca or norm["liquidity_usd"] > best_by_ca[k]["liquidity_usd"]:
                best_by_ca[k] = norm
        results.extend(best_by_ca.values())
    return results


@st.cache_data(ttl=300, show_spinner=False)
def fetch_historic_billion_runners(selected_chains: tuple[str, ...]) -> list[dict]:
    npx = get_native_prices_usd()
    out = []
    for chain_name in selected_chains:
        cas = HISTORIC_RUNNERS.get(chain_name, [])
        if cas:
            out.extend(fetch_tokens_by_chain_and_addresses(chain_name, cas, npx))
    return out


@st.cache_data(ttl=75, show_spinner=False)
def fetch_tyrelle_trending_candidates(selected_chains: tuple[str, ...], limit_per_chain: int = 12, blacklist: tuple[str, ...] = ()) -> list[dict]:
    """FAST batch candidate fetcher for Tyrelle's 5-Day Meta & 5m $9K Volume Trending Scanners."""
    npx = get_native_prices_usd()
    all_tokens, boosts_by_cid = [], {}
    for b_url in ["https://api.dexscreener.com/token-boosts/latest/v1", "https://api.dexscreener.com/token-boosts/top/v1"]:
        try:
            r = requests.get(b_url, headers=HEADERS, timeout=6)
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
        addresses = addresses[: max(limit_per_chain * 2, 24)]
        if addresses:
            all_tokens.extend(fetch_tokens_by_chain_and_addresses(chain_name, addresses, npx))
    return _dedupe_and_clean_tokens(all_tokens, set(blacklist))


@st.cache_data(ttl=60, show_spinner=False)
def fetch_early_migrated_tokens(selected_chains: tuple[str, ...], limit_per_chain: int = 12, max_age_hours: float = 48.0, min_mc_usd: float = 40_000.0, pump_only_sol: bool = False, blacklist: tuple[str, ...] = ()) -> list[dict]:
    """
    Tyrelle Exact Migrated / Early Hunter Feed:
      - Pulls strictly from fresh `new_pools` + DexScreener `latest` profiles/boosts.
      - Applies Tyrelle filters BEFORE slow OHLCV calls:
        * True Age <= max_age_hours
        * MC >= $40K (Tyrelle: 40K minimum market cap!)
        * Sells >= 2 (Tyrelle: at least 2 sells so it's not a honeypot!)
        * Optional Pump.fun Only on Solana (Anti-Vampire rule!)
    """
    npx = get_native_prices_usd()
    all_tokens, latest_by_cid = [], {}
    for d_url in ["https://api.dexscreener.com/token-profiles/latest/v1", "https://api.dexscreener.com/token-boosts/latest/v1"]:
        try:
            r = requests.get(d_url, headers=HEADERS, timeout=6)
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

        addresses = addresses[:40]
        if addresses:
            fetched = fetch_tokens_by_chain_and_addresses(chain_name, addresses, npx)
            fresh = []
            for t in fetched:
                if t["age_hours"] > max_age_hours:
                    continue
                if t["liquidity_usd"] < 10_000 or not (min_mc_usd <= t["market_cap"] <= 25_000_000):
                    continue
                if t["sells_24h"] < 2:
                    continue
                if pump_only_sol and chain_name == "Solana" and not t["is_pumpfun"]:
                    continue
                fresh.append(t)
            fresh.sort(key=lambda x: (x["est_fees_native"], x["vol_5m"]), reverse=True)
            all_tokens.extend(fresh[:limit_per_chain])
    return _dedupe_and_clean_tokens(all_tokens, set(blacklist))


@st.cache_data(ttl=90, show_spinner=False)
def _search_multi_chain_cached(q_clean: str, allowed_cids_tuple: tuple[str, ...]) -> list[dict]:
    if not q_clean:
        return []
    npx = get_native_prices_usd()
    allowed_cids = set(allowed_cids_tuple)

    # 1. Exact CA lookup (Solana base58 or EVM 0x)
    if (" " not in q_clean) and ((q_clean.startswith("0x") and len(q_clean) == 42) or (32 <= len(q_clean) <= 46)):
        try:
            r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{q_clean}", headers=HEADERS, timeout=6)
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
                        norm = _normalize_dexscreener_pair(p, earliest_created_ms=earliest.get(k_e), native_px=npx)
                        if norm:
                            k = (norm["chain"], norm["ca"].lower())
                            if k not in best or norm["liquidity_usd"] > best[k]["liquidity_usd"]:
                                best[k] = norm
                if best:
                    return sorted(best.values(), key=lambda x: x["liquidity_usd"], reverse=True)
        except Exception:
            pass

    # 2. Keyword / Ticker lookup via DexScreener
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/search?q={urllib.parse.quote(q_clean)}", headers=HEADERS, timeout=6)
        if r.status_code == 200:
            best = {}
            for p in (r.json().get("pairs") or []):
                if p.get("chainId") in allowed_cids:
                    norm = _normalize_dexscreener_pair(p, native_px=npx)
                    if norm and norm["market_cap"] >= 10_000 and norm["liquidity_usd"] >= 3_000:
                        k = (norm["chain"], norm["ca"].lower())
                        if k not in best or norm["liquidity_usd"] > best[k]["liquidity_usd"]:
                            best[k] = norm
            if best:
                return sorted(best.values(), key=lambda x: (x["vol_24h"], x["market_cap"]), reverse=True)[:15]
    except Exception:
        pass
    return []


def search_multi_chain_token(query: str, selected_chains: list[str] | None = None) -> list[dict]:
    # Strip leading $ (e.g. "$WIF" -> "WIF") and extra spaces
    q_clean = query.strip().lstrip("$").strip()
    if not q_clean:
        return []
    allowed = tuple(sorted({CHAINS[c]["dexscreener_id"] for c in (selected_chains or ["Solana"]) if c in CHAINS}))
    return _search_multi_chain_cached(q_clean, allowed)


# ==============================================================================
# NEWS & NARRATIVE ENGINE (RSS + KEYWORD EXTRACTION -> ALPHA/BETA MEMECOINS!)
# ==============================================================================
def build_google_news_rss_url(topic_query: str, target_date: datetime.date | None = None) -> str:
    base_q = (topic_query or "crypto memecoin viral").strip()
    if target_date is not None:
        d_after = (target_date - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        d_before = (target_date + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        full_q = f"{base_q} after:{d_after} before:{d_before}"
    else:
        full_q = f"{base_q} when:2d"
    return f"https://news.google.com/rss/search?q={urllib.parse.quote(full_q)}&hl=en-US&gl=US&ceid=US:en"


@st.cache_data(ttl=180, show_spinner=False)
def fetch_live_news_headlines(topic_query: str = "crypto OR memecoin OR Elon OR Trump OR AI OR viral", max_items: int = 18, target_date: datetime.date | None = None) -> list[dict]:
    """Pulls live OR historical date-specific headlines via Google News RSS (free, zero API key)."""
    urls = [build_google_news_rss_url(topic_query, target_date)]
    if target_date is None:
        urls.append("https://cointelegraph.com/rss")
    items = []
    seen_titles = set()
    for url in urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=8)
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.content)
            for it in root.findall(".//item")[:max_items]:
                title = (it.findtext("title") or "").strip()
                link = (it.findtext("link") or "").strip()
                pub = (it.findtext("pubDate") or "").strip()
                if title and title not in seen_titles:
                    seen_titles.add(title)
                    items.append({"title": title, "link": link, "pubDate": pub})
            if len(items) >= max_items:
                break
        except Exception:
            continue
    return items[:max_items]


def extract_narrative_keywords_from_headlines(headlines: list[dict], top_n: int = 12) -> list[str]:
    """Extracts high-signal capitalized entities & viral nouns from live news headlines."""
    freq: dict[str, int] = {}
    for h in headlines:
        title = h.get("title", "").split(" - ")[0]
        words = re.findall(r"\b[A-Za-z][A-Za-z0-9]{2,14}\b", title)
        for w in words:
            wl = w.lower()
            if wl in NEWS_STOPWORDS or wl.isdigit():
                continue
            weight = 2 if w[0].isupper() else 1
            freq[w.upper()] = freq.get(w.upper(), 0) + weight
    ranked = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    return [k for k, _ in ranked[:top_n]]


def classify_alpha_vs_beta(tokens: list[dict]) -> list[dict]:
    """
    Tyrelle's Alpha vs Beta Rule from the video:
      - Highest MC coin ($5M+ or #1 leader in that narrative) = 👑 ALPHA RUNNER (Hold dips / Fib 0.786)
      - Smaller related coins riding the same narrative = ⚡ BETA PLAY (In & Out fast! Never hold forever!)
    """
    if not tokens:
        return []
    ordered = sorted(tokens, key=lambda x: x["market_cap"], reverse=True)
    leader_mc = ordered[0]["market_cap"]
    for idx, tk in enumerate(ordered):
        if idx == 0 and leader_mc >= 1_000_000:
            tk["role_badge"] = "👑 ALPHA RUNNER (Κύριο)"
        elif idx == 0:
            tk["role_badge"] = "🟡 EARLY LEADER"
        else:
            tk["role_badge"] = "⚡ BETA PLAY (Μπες-Βγες γρήγορα!)"
    return ordered


def fetch_ohlcv_geckoterminal(gecko_network: str, pair_address: str, timeframe: str = "hour", aggregate: int = 1, limit: int = 200, before_timestamp: int | None = None, deep_history_2022: bool = False) -> pd.DataFrame:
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


@st.cache_data(ttl=60, show_spinner=False)
def fetch_pool_trades_geckoterminal(gecko_network: str, pair_address: str, min_usd: float = 0.0) -> pd.DataFrame:
    if not pair_address or not gecko_network:
        return pd.DataFrame()
    url = f"https://api.geckoterminal.com/api/v2/networks/{gecko_network}/pools/{pair_address}/trades?trade_volume_in_usd_greater_than={min_usd}"
    payload = _gecko_get(url)
    if not payload:
        return pd.DataFrame()
    rows = []
    for it in payload.get("data", []):
        a = it.get("attributes", {})
        vol_usd = float(a.get("volume_in_usd") or 0.0)
        kind = str(a.get("kind") or "").lower()
        if kind in ("buy", "sell") and vol_usd > 0:
            rows.append({"time": pd.to_datetime(a.get("block_timestamp"), utc=True).tz_convert(None), "kind": kind, "volume_usd": vol_usd, "signed_usd": vol_usd if kind == "buy" else -vol_usd, "wallet": a.get("tx_from_address") or ""})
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
            r = requests.get(f"https://api.rugcheck.xyz/v1/tokens/{ca}/report", headers=HEADERS, timeout=8)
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
            return {"ok": True, "source": "RugCheck (SOL)", "top10_pct": round(top10_pct, 2), "insiders_pct": round(insiders_pct, 2), "lp_locked_pct": round(lp_locked_pct, 1), "safe_flag_1_lbl": "Mint Revoked", "safe_flag_1": mint_auth is None, "safe_flag_2_lbl": "Freeze Revoked", "safe_flag_2": freeze_auth is None, "risks": risks}
        except Exception:
            return {"ok": False}
    if chain_name == "Binance (BSC)":
        try:
            r = requests.get(f"https://api.gopluslabs.io/api/v1/token_security/56?contract_addresses={ca.lower()}", headers=HEADERS, timeout=8)
            if r.status_code != 200:
                return {"ok": False}
            info = (r.json().get("result") or {}).get(ca.lower())
            if not info:
                return {"ok": False}
            holders = info.get("holders") or []
            top10_pct = sum(float(h.get("percent") or 0.0) * 100.0 for h in holders[:10])
            lp_holders = info.get("lp_holders") or []
            lp_locked_pct = sum(float(h.get("percent") or 0.0) * 100.0 for h in lp_holders if str(h.get("is_locked")) == "1")
            is_hp, is_mt = str(info.get("is_honeypot")) == "1", str(info.get("is_mintable")) == "1"
            return {"ok": True, "source": "GoPlus (BSC)", "top10_pct": round(top10_pct, 2), "insiders_pct": round(float(info.get("creator_percent") or 0.0) * 100.0, 2), "lp_locked_pct": round(lp_locked_pct, 1), "safe_flag_1_lbl": "Not Honeypot", "safe_flag_1": not is_hp, "safe_flag_2_lbl": "Not Mintable", "safe_flag_2": not is_mt, "risks": ["HONEYPOT"] if is_hp else []}
        except Exception:
            return {"ok": False}
    return {"ok": False}


def analyze_order_flow(trades_df: pd.DataFrame, whale_threshold_usd: float = 1000.0) -> dict:
    if trades_df is None or trades_df.empty:
        return {"has_data": False, "verdict": "Χωρίς live trades", "buy_pressure_pct": 50.0, "whale_net_delta_usd": 0.0, "unique_buyers": 0, "unique_sellers": 0}
    buys, sells = trades_df[trades_df["kind"] == "buy"], trades_df[trades_df["kind"] == "sell"]
    tb, ts = float(buys["volume_usd"].sum()), float(sells["volume_usd"].sum())
    whales = trades_df[trades_df["volume_usd"] >= whale_threshold_usd]
    w_net = float(whales[whales["kind"] == "buy"]["volume_usd"].sum()) - float(whales[whales["kind"] == "sell"]["volume_usd"].sum())
    ub = int(buys["wallet"].nunique()) if "wallet" in buys.columns else len(buys)
    us = int(sells["wallet"].nunique()) if "wallet" in sells.columns else len(sells)
    bp = (tb / (tb + ts) * 100.0) if (tb + ts) > 0 else 50.0
    v = "🟢 WHALE BUYING" if w_net > whale_threshold_usd * 2 else ("🔴 WHALE SELLING" if w_net < -whale_threshold_usd * 2 else "⚪ BALANCED")
    return {"has_data": True, "verdict": v, "buy_pressure_pct": bp, "whale_net_delta_usd": w_net, "unique_buyers": ub, "unique_sellers": us}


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
        "fib_950": swing_high - 0.950 * rng,
        "sl_below_95": max(swing_low * 0.5, swing_high - 0.960 * rng),
        "ext_100": swing_high,
        "ext_1618": swing_low + 1.618 * rng,
        "ext_2618": swing_low + 2.618 * rng,
    }


def compute_ohlcv_orderflow_metrics(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    rng = (d["high"] - d["low"]).replace(0, np.nan)
    bp = ((d["close"] - d["low"]) / rng).fillna(0.5).clip(0.0, 1.0)
    lwick = ((np.minimum(d["open"], d["close"]) - d["low"]) / rng).fillna(0.0).clip(0.0, 1.0)
    uwick = ((d["high"] - np.maximum(d["open"], d["close"])) / rng).fillna(0.0).clip(0.0, 1.0)
    d["buy_pressure"] = bp
    d["lower_wick_ratio"] = lwick
    d["upper_wick_ratio"] = uwick
    d["bar_delta"] = d["volume"] * (2.0 * bp - 1.0)
    return d


def analyze_candles_and_wyckoff(df: pd.DataFrame, current_mc: float, current_price: float, ignore_mev_wicks: bool = True) -> dict:
    """
    Computes true ATH & Swing Low Market Cap matching GMGN charts:
    - Uses true candle highs for ATH, only filtering extreme >2.5x single-tick MEV glitches
      (so real intraday ATHs like $441K on 15m/1h charts are NEVER cut off!).
    """
    if df is None or df.empty or current_price <= 0 or current_mc <= 0:
        return {
            "valid": False, "ath_mc": current_mc, "low_mc": current_mc * 0.1,
            "drawdown_pct": 0.0, "vol_compression_ratio": 1.0, "of_absorbed": False,
            "fibs_mc": compute_fib_levels(current_mc * 0.05, current_mc),
        }
    d = compute_ohlcv_orderflow_metrics(df)
    supply_est = current_mc / current_price

    highs_arr = np.sort(d["high"].astype(float).values)
    raw_max_h = float(highs_arr[-1])
    if ignore_mev_wicks and len(highs_arr) >= 4:
        second_h = float(highs_arr[-2])
        # Only filter single-bar MEV glitch spikes (>2.5x above 2nd highest candle)
        ath_price = second_h if raw_max_h > second_h * 2.5 else raw_max_h
    else:
        ath_price = raw_max_h
    ath_price = max(ath_price, current_price)
    ath_idx = int(np.argmax(d["high"].astype(float).values))

    pre = d.iloc[: ath_idx + 1]
    swing_low = float(pre["low"].min()) if not pre.empty else float(d["low"].min())
    if swing_low >= ath_price * 0.85:
        swing_low = min(float(d["low"].min()), ath_price * 0.05)

    ath_mc, low_mc = ath_price * supply_est, swing_low * supply_est
    dd = max(0.0, ((ath_price - current_price) / ath_price) * 100.0) if ath_price > 0 else 0.0
    vols = d["volume"].astype(float).values
    peak_v = float(np.percentile(vols, 95)) if len(vols) >= 5 else float(np.max(vols))
    rec_n = max(3, min(12, len(vols) // 5))
    vr = (float(np.mean(vols[-rec_n:])) / peak_v) if peak_v > 0 else 1.0
    of_abs = (float(d["buy_pressure"].iloc[-1]) >= 0.55 and float(d["bar_delta"].iloc[-1]) > 0) or (
        float(d["lower_wick_ratio"].iloc[-1]) >= 0.35 and float(d["close"].iloc[-1]) >= float(d["open"].iloc[-1])
    )
    return {
        "valid": True, "ath_mc": ath_mc, "low_mc": low_mc,
        "drawdown_pct": dd, "vol_compression_ratio": vr, "of_absorbed": of_abs,
        "fibs_mc": compute_fib_levels(low_mc, ath_mc),
    }


def build_memecoin_order_plan(
    tk: dict,
    fibs_mc: dict,
    portfolio_usd: float,
    risk_usd: float,
    native_px: dict,
    entry_choice: str = "Fib 0.786 (Limit)",
    sl_choice: str = "Κάτω από Fib 0.95 (~54% βάσει MC)",
    oflow: dict | None = None,
    custom_entry_mc: float = 0.0,
    custom_pos_native: float = 0.0,
) -> dict:
    """
    Flexible Trade Execution & Profit Calculator:
    - Supports BUY NOW (Current MC), Fib 0.618, Fib 0.786, Fib 0.886, or ANY Custom Entry MC typed by the user!
    - Supports sizing either automatically by Risk ($) OR by typing an exact SOL/BNB amount!
    - Computes exact Stop-Loss MC, TP1 (2x - 50%), TP2 (Fib 1.618 - 25%), TP3/Moonbag (Fib 2.618 - 25%),
      plus exact profit in BOTH `$` and `SOL/BNB` at each target and in total!
    """
    cur_mc = float(tk.get("market_cap") or 0.0)
    if not fibs_mc or cur_mc <= 0:
        return {}

    if custom_entry_mc > 0:
        entry_mc = float(custom_entry_mc)
        order_cmd = f"CUSTOM ENTRY @ {fmt_usd(entry_mc)} MC"
    elif "Τρέχον" in entry_choice or "BUY ΤΩΡΑ" in entry_choice:
        entry_mc = cur_mc
        order_cmd = "🟢 BUY ΤΩΡΑ (Market @ Τρέχον MC)"
    elif "0.618" in entry_choice:
        entry_mc = fibs_mc["fib_618"]
        order_cmd = "🟢 BUY ΤΩΡΑ (Στη Ζώνη 0.618)" if cur_mc <= entry_mc * 1.05 else "🟡 BUY LIMIT @ Fib 0.618"
    elif "0.886" in entry_choice:
        entry_mc = fibs_mc["fib_886"]
        order_cmd = "🟢 BUY ΤΩΡΑ (Στη Ζώνη 0.886)" if cur_mc <= entry_mc * 1.05 else "🟡 BUY LIMIT @ Fib 0.886"
    else:
        entry_mc = fibs_mc["fib_786"]
        if fibs_mc["fib_886"] <= cur_mc <= fibs_mc["fib_618"] * 1.05:
            order_cmd = "🟢 BUY ΤΩΡΑ (Μέσα στη Ζώνη 0.618–0.786!)"
        else:
            order_cmd = "🟡 BUY LIMIT @ Fib 0.786"

    no_sl = "Χωρίς SL" in sl_choice
    if no_sl:
        sl_mc, stop_pct = 0.0, 100.0
    elif "0.95" in sl_choice:
        sl_mc = fibs_mc["sl_below_95"]
        if sl_mc >= entry_mc * 0.92:
            sl_mc = entry_mc * 0.46
        stop_pct = max(5.0, min(85.0, ((entry_mc - sl_mc) / entry_mc) * 100.0))
    elif "0.886" in sl_choice:
        sl_mc = fibs_mc["fib_886"] * 0.95
        if sl_mc >= entry_mc * 0.92:
            sl_mc = entry_mc * 0.55
        stop_pct = max(5.0, min(80.0, ((entry_mc - sl_mc) / entry_mc) * 100.0))
    else:
        stop_pct = 20.0 if "20%" in sl_choice else (35.0 if "35%" in sl_choice else 40.0)
        sl_mc = entry_mc * (1.0 - stop_pct / 100.0)

    nat_sym = tk.get("nat_sym", "SOL")
    nat_p = float(native_px.get(nat_sym, 180.0))

    if custom_pos_native > 0 and nat_p > 0:
        pos_native = float(custom_pos_native)
        pos_usd = pos_native * nat_p
    else:
        pos_usd = min(risk_usd / (stop_pct / 100.0), portfolio_usd * 0.25)
        pos_native = pos_usd / nat_p if nat_p > 0 else 0.0

    actual_risk_usd = pos_usd * (stop_pct / 100.0)
    actual_risk_nat = actual_risk_usd / nat_p if nat_p > 0 else 0.0

    # Targets in Market Cap: TP1 = 2x (50%), TP2 = Fib 1.618 (25%), TP3/Moonbag = Fib 2.618 (25%)
    tp1_mc = entry_mc * 2.0
    tp2_mc = max(fibs_mc["ext_1618"], entry_mc * 3.0)
    tp3_mc = max(fibs_mc["ext_2618"], entry_mc * 5.0)

    # Exact Profit Calculations in $ and SOL/BNB for each leg!
    # TP1 (50% sold at 2.0x -> returns 100% of initial cost = +50% net profit on that half, 0 net risk left!)
    tp1_mult = tp1_mc / entry_mc
    tp2_mult = tp2_mc / entry_mc
    tp3_mult = tp3_mc / entry_mc

    tp1_profit_usd = (pos_usd * 0.50) * (tp1_mult - 1.0)
    tp2_profit_usd = (pos_usd * 0.25) * (tp2_mult - 1.0)
    tp3_profit_usd = (pos_usd * 0.25) * (tp3_mult - 1.0)
    total_profit_usd = tp1_profit_usd + tp2_profit_usd + tp3_profit_usd

    tp1_profit_nat = tp1_profit_usd / nat_p if nat_p > 0 else 0.0
    tp2_profit_nat = tp2_profit_usd / nat_p if nat_p > 0 else 0.0
    tp3_profit_nat = tp3_profit_usd / nat_p if nat_p > 0 else 0.0
    total_profit_nat = total_profit_usd / nat_p if nat_p > 0 else 0.0
    total_roi_pct = (total_profit_usd / pos_usd * 100.0) if pos_usd > 0 else 0.0

    b1, s1 = int(tk.get("buys_1h") or 0), int(tk.get("sells_1h") or 0)
    b24, s24 = int(tk.get("buys_24h") or 0), int(tk.get("sells_24h") or 0)
    br = (b1 / (b1 + s1) * 100.0) if (b1 + s1) > 0 else ((b24 / (b24 + s24) * 100.0) if (b24 + s24) > 0 else 50.0)
    if oflow and oflow.get("has_data"):
        bp = oflow["buy_pressure_pct"]
        mb_status = f"🟢 ΚΡΑΤΑ MOONBAG (Buyers {bp:.0f}%, {oflow['unique_buyers']} αγοραστές vs {oflow['unique_sellers']} πωλητές)" if bp >= 53 else (f"🟡 ΣΦΙΞΕ TRAIL (Buyers {bp:.0f}%)" if bp >= 45 else f"🔴 ΚΛΕΙΣΕ MOONBAG (Φεύγουν αγοραστές: {bp:.0f}%)")
    else:
        mb_status = f"🟢 ΚΡΑΤΑ MOONBAG (1h Buys/Sells: {b1}/{s1} = {br:.0f}%)" if br >= 54 else (f"🟡 TRAIL (1h: {b1}/{s1})" if br >= 46 else f"🔴 ΚΛΕΙΣΕ MOONBAG (1h: {b1}/{s1})")

    rr = total_profit_usd / actual_risk_usd if actual_risk_usd > 0 else 0.0
    return {
        "order_cmd": order_cmd,
        "entry_mc": entry_mc,
        "sl_mc": sl_mc,
        "no_sl": no_sl,
        "stop_pct": stop_pct,
        "pos_usd": pos_usd,
        "pos_native": pos_native,
        "nat_sym": nat_sym,
        "nat_p": nat_p,
        "actual_risk": actual_risk_usd,
        "actual_risk_nat": actual_risk_nat,
        "tp1_mc": tp1_mc,
        "tp1_mult": tp1_mult,
        "tp1_profit_usd": tp1_profit_usd,
        "tp1_profit_nat": tp1_profit_nat,
        "tp2_mc": tp2_mc,
        "tp2_mult": tp2_mult,
        "tp2_profit_usd": tp2_profit_usd,
        "tp2_profit_nat": tp2_profit_nat,
        "tp3_mc": tp3_mc,
        "tp3_mult": tp3_mult,
        "tp3_profit_usd": tp3_profit_usd,
        "tp3_profit_nat": tp3_profit_nat,
        "total_profit_usd": total_profit_usd,
        "total_profit_nat": total_profit_nat,
        "total_roi_pct": total_roi_pct,
        "moonbag_status": mb_status,
        "rr": rr,
        "zone_low_mc": fibs_mc["fib_786"],
        "zone_high_mc": fibs_mc["fib_618"],
    }


def classify_tyrelle_actionability(
    tk: dict,
    df_candles: pd.DataFrame,
    wy: dict,
    plan: dict,
    max_above_limit_pct: float = 45.0,
) -> dict:
    """
    Zone/Range-based Actionability (NOT rigid 'to the point'):
      - Tyrelle's Buy Zone is the entire Fib 0.618 – 0.786/0.886 support range!
      - If Current MC is anywhere inside [SL * 1.05 .. Fib 0.618 * 1.05]:
          -> 🟢 BUY ΤΩΡΑ (Μέσα στη Ζώνη 0.618–0.786!)
      - If Current MC is above Fib 0.618 * 1.05 up to +max_above_limit_pct%:
          -> 🟡 ΒΑΛΕ LIMIT (Κοντά στη Ζώνη)
      - If Current MC is > +max_above_limit_pct% above Fib 0.618:
          -> ⛔ ΠΟΛΥ ΨΗΛΑ / ΕΓΙΝΕ ΗΔΗ
      - If Current MC <= SL * 1.05 or DD > 90%:
          -> ⛔ ΑΚΥΡΟ (Έσπασε SL)
    """
    cur_mc = float(tk.get("market_cap") or 0.0)
    fibs = wy.get("fibs_mc") or {}
    f618 = float(fibs.get("fib_618") or plan.get("entry_mc") or 0.0)
    f786 = float(fibs.get("fib_786") or plan.get("entry_mc") or 0.0)
    sl_mc = float(plan.get("sl_mc") or 0.0)
    dd = float(wy.get("drawdown_pct") or 0.0)

    if cur_mc <= 0 or f618 <= 0:
        return {"actionable": False, "status": "⛔ Χωρίς Δεδομένα", "dist_pct": 999.0, "is_buy_now": False}

    if (sl_mc > 0 and cur_mc <= sl_mc * 1.04) or dd > 90.0:
        return {"actionable": False, "status": "⛔ ΑΚΥΡΟ (Έσπασε SL)", "dist_pct": -99.0, "is_buy_now": False}

    # Inside the Fib 0.618 – 0.886 Buy Zone (with 5% buffer above 0.618) -> BUY NOW!
    if cur_mc <= f618 * 1.05:
        pos_in_zone = "0.618–0.786" if cur_mc >= f786 * 0.97 else "0.786–0.886 (Deep)"
        return {
            "actionable": True,
            "status": f"🟢 BUY ΤΩΡΑ (Ζώνη {pos_in_zone})",
            "dist_pct": 0.0,
            "is_buy_now": True,
        }

    # Above Fib 0.618 -> distance to the top of the Buy Zone (Fib 0.618)
    dist_to_zone_pct = ((cur_mc - f618) / f618) * 100.0
    if dist_to_zone_pct <= max_above_limit_pct:
        return {
            "actionable": True,
            "status": f"🟡 ΒΑΛΕ LIMIT (+{dist_to_zone_pct:.0f}% πάνω από Ζώνη)",
            "dist_pct": round(dist_to_zone_pct, 1),
            "is_buy_now": False,
        }
    return {
        "actionable": False,
        "status": f"⛔ ΠΟΛΥ ΨΗΛΑ / ΕΓΙΝΕ ΗΔΗ (+{dist_to_zone_pct:.0f}%)",
        "dist_pct": round(dist_to_zone_pct, 1),
        "is_buy_now": False,
    }


def score_early_migrated_setup(ath_mc: float, current_mc: float, drawdown_pct: float, vol_compression_ratio: float, liquidity_usd: float, age_hours: float, buys_24h: int, sells_24h: int, vol_24h: float, est_fees_native: float = 0.0) -> dict:
    score, reasons = 0, []
    if current_mc >= 40_000 and liquidity_usd >= 20_000:
        score += 25
        reasons.append(f"✅ Tyrelle Migrated Filter: MC {fmt_usd(current_mc)} (≥$40K) & Ρευστότητα {fmt_usd(liquidity_usd)}.")
    else:
        score += 10
    if est_fees_native >= 5.0:
        score += 15
        reasons.append(f"✅ Υψηλά Fees (~{est_fees_native:.1f} SOL/BNB — ≥5 SOL κριτήριο Tyrelle, όχι rug!).")
    elif est_fees_native >= 2.0:
        score += 8
    if 38 <= drawdown_pct <= 82:
        score += 25
        stage = "🎯 FIB DIP ZONE (0.618–0.786)"
        reasons.append(f"✅ Dip -{drawdown_pct:.1f}% από ATH — ιδανική ζώνη εισόδου.")
    elif 15 <= drawdown_pct < 38:
        score += 16
        stage = "⏳ WATCHLIST (Βάλε Limit 0.786)"
    else:
        score += 6
        stage = "🔥 BREAKOUT / EDGE"
    if sells_24h >= 10 and buys_24h >= 12:
        score += 20
        reasons.append(f"✅ Οργανικό trading: {buys_24h} buys / {sells_24h} sells.")
    elif sells_24h >= 2:
        score += 12
    score += 15 if age_hours <= 48 else 6
    return {"score": max(0, min(100, score)), "stage": stage, "reasons": reasons}


def evaluate_early_diamond(eh_sc: dict, safety: dict, max_top10_pct: float = 35.0, max_insiders_pct: float = 10.0, min_early_score: int = 50) -> dict:
    reasons, score, fail = list(eh_sc.get("reasons", [])), int(eh_sc.get("score", 0)), []
    if not safety or not safety.get("ok"):
        fail.append("❌ RugCheck/GoPlus: Δεν επαληθεύτηκε.")
        return {"is_diamond": False, "diamond_score": max(0, score - 20), "safety_badge": "⚠️ UNVERIFIED", "reasons": reasons + fail}
    if not safety.get("safe_flag_1", False):
        fail.append(f"❌ {safety.get('safe_flag_1_lbl')}: FAIL")
    if not safety.get("safe_flag_2", False):
        fail.append(f"❌ {safety.get('safe_flag_2_lbl')}: FAIL")
    t10, ins = float(safety.get("top10_pct", 100.0)), float(safety.get("insiders_pct", 100.0))
    if t10 > max_top10_pct:
        fail.append(f"❌ Top10 = {t10:.1f}% (> {max_top10_pct:.0f}%)")
    if ins > max_insiders_pct:
        fail.append(f"❌ Insiders = {ins:.1f}% (> {max_insiders_pct:.0f}%)")
    if score < min_early_score:
        fail.append(f"❌ Score = {score}/100 (< {min_early_score})")
    if not fail:
        reasons.append(f"💎 RUGCHECK PASS: Top10={t10:.1f}%, LP Lock={safety.get('lp_locked_pct', 0):.0f}%.")
        return {"is_diamond": True, "diamond_score": min(100, score + 10), "safety_badge": f"💎 SAFE (Top10 {t10:.0f}%)", "reasons": reasons}
    return {"is_diamond": False, "diamond_score": max(0, score - 25), "safety_badge": "🚫 REJECTED", "reasons": reasons + fail}


def score_apex_setup(ath_mc: float, current_mc: float, drawdown_pct: float, vol_compression_ratio: float, liquidity_usd: float, age_days: float, vol_5m: float = 0.0, est_fees_native: float = 0.0, of_absorbed: bool = False) -> dict:
    score = 0
    score += 25 if ath_mc >= 5_000_000 else (18 if ath_mc >= 1_000_000 else 10)
    score += 25 if 40 <= drawdown_pct <= 82 else (15 if 20 <= drawdown_pct < 40 else 8)
    score += 20 if vol_5m >= 9_000 else (12 if vol_5m >= 3_000 else 5)
    score += 15 if est_fees_native >= 10.0 else (10 if est_fees_native >= 5.0 else 4)
    score += 15 if (vol_compression_ratio <= 0.55 or of_absorbed) else 6
    has_sig = (40 <= drawdown_pct <= 82) and of_absorbed and (score >= 68)
    verdict = "🎯 ACTIVE SIGNAL (WAVE 2)" if has_sig else ("🟢 SNIPER 0.786" if score >= 70 else ("⏳ WATCHLIST (LIMIT 0.786)" if score >= 52 else "🚫 PASS"))
    return {"total_score": min(100, score), "verdict": verdict, "has_active_signal": has_sig}


def _empty_metrics(initial_usd: float) -> dict:
    return {"total_trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "net_pnl_usd": 0.0, "net_roi_pct": 0.0, "final_equity_usd": initial_usd, "profit_factor": 0.0, "max_dd_pct": 0.0}


def compute_backtest_metrics(trades: list[dict], initial_usd: float, max_dd_pct: float) -> dict:
    if not trades:
        return _empty_metrics(initial_usd)
    pnls = [t["PnL ($)"] for t in trades]
    wins, losses = [p for p in pnls if p > 0], [p for p in pnls if p <= 0]
    gp, gl = sum(wins), abs(sum(losses))
    net = sum(pnls)
    return {"total_trades": len(trades), "wins": len(wins), "losses": len(losses), "win_rate": len(wins) / len(trades) * 100.0, "net_pnl_usd": net, "net_roi_pct": net / initial_usd * 100.0 if initial_usd > 0 else 0.0, "final_equity_usd": initial_usd + net, "profit_factor": (gp / gl) if gl > 0 else (99.0 if gp > 0 else 0.0), "max_dd_pct": max_dd_pct}


def run_memecoin_backtest_zero_lookahead(df: pd.DataFrame, symbol: str, current_mc: float, current_price: float, initial_portfolio_usd: float = 5000.0, risk_per_trade_usd: float = 100.0, sl_mode: str = "Κάτω από Fib 0.95 (~54%)", min_ath_mc: float = 100_000.0, ignore_mev_wicks: bool = True, start_date=None, end_date=None, entry_fib: str = "0.786") -> dict:
    if df is None or df.empty or current_price <= 0 or current_mc <= 0:
        return {"trades": [], "events": [], "equity_curve": pd.DataFrame(), "metrics": _empty_metrics(initial_portfolio_usd), "era_snapshot": {"existed": False, "reason": "Χωρίς κεριά."}}
    df = compute_ohlcv_orderflow_metrics(df.sort_values("time").reset_index(drop=True).copy())
    supply_est = current_mc / current_price
    start_ts = pd.Timestamp(start_date) if start_date is not None else None
    end_ts = (pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)) if end_date is not None else None
    first_ts, last_ts = pd.Timestamp(df["time"].iloc[0]), pd.Timestamp(df["time"].iloc[-1])
    if end_ts is not None and first_ts > end_ts:
        return {"trades": [], "events": [], "equity_curve": pd.DataFrame(), "metrics": _empty_metrics(initial_portfolio_usd), "era_snapshot": {"existed": False, "reason": f"Δεν υπήρχε τότε (1ο κερί: {first_ts.strftime('%Y-%m-%d')})."}}
    if start_ts is not None and last_ts < start_ts:
        return {"trades": [], "events": [], "equity_curve": pd.DataFrame(), "metrics": _empty_metrics(initial_portfolio_usd), "era_snapshot": {"existed": False, "reason": f"Τελευταίο κερί: {last_ts.strftime('%Y-%m-%d')}."}}

    no_sl = "Χωρίς SL" in sl_mode
    fee_r, slip_r = 0.01, 0.02
    equity, peak_eq, max_dd = initial_portfolio_usd, initial_portfolio_usd, 0.0
    in_pos, pos, last_exit, traded_ath = False, None, -999, -1.0
    trades, events, eq_pts, era_snap = [], [], [], None

    opens, highs, lows, closes, bps, times = [df[c].astype(float).values for c in ("open", "high", "low", "close", "buy_pressure")] + [df["time"].values]
    eff_warm = min(6, max(3, len(df) // 8))

    for t in range(eff_warm, len(df)):
        cur_ts = pd.Timestamp(times[t])
        if in_pos:
            pos["peak_price"] = max(pos["peak_price"], highs[t])
            peak_mult = pos["peak_price"] / pos["exec_entry_price"]
            if (pos["sl_price"] > 0.0) and (lows[t] <= pos["sl_price"]):
                ex_px = pos["sl_price"] * (1.0 - slip_r)
                pnl = pos["pos_usd"] * pos["remaining_frac"] * ((ex_px / pos["exec_entry_price"]) * (1.0 - fee_r) - 1.0)
                pos["realized_pnl_usd"] += pnl
                equity += pnl
                reason = "STOP LOSS (BE)" if pos["sl_at_be"] else "STOP LOSS (<0.95)"
                events.append({"time": cur_ts, "mc": ex_px * supply_est, "type": "SL", "label": reason})
                trades.append({"Symbol": symbol, "Entry Time": pos["entry_time"], "Exit Time": cur_ts, "Entry MC ($)": pos["entry_mc"], "SL MC ($)": pos["sl_mc"], "Peak MC ($)": pos["peak_price"] * supply_est, "Exit MC ($)": ex_px * supply_est, "Max Mult": round(peak_mult, 2), "PnL ($)": round(pos["realized_pnl_usd"], 2), "Outcome": reason, "_fibs_mc": pos["fibs_mc"]})
                in_pos, pos, last_exit = False, None, t
            else:
                for tp in pos["tps"]:
                    if not tp["hit"] and highs[t] >= tp["price"]:
                        ex_px = tp["price"] * (1.0 - slip_r)
                        pnl = pos["pos_usd"] * tp["frac"] * ((ex_px / pos["exec_entry_price"]) * (1.0 - fee_r) - 1.0)
                        pos["realized_pnl_usd"] += pnl
                        pos["remaining_frac"] = max(0.0, pos["remaining_frac"] - tp["frac"])
                        tp["hit"] = True
                        equity += pnl
                        events.append({"time": cur_ts, "mc": ex_px * supply_est, "type": "TP", "label": tp["name"]})
                        if not no_sl and tp["name"].startswith("TP1"):
                            pos["sl_price"], pos["sl_at_be"] = pos["exec_entry_price"] * 1.02, True
                if in_pos and pos["remaining_frac"] > 0.001 and pos["tps"][-1]["hit"]:
                    trail_px = pos["peak_price"] * 0.60
                    if lows[t] <= trail_px or (t >= 3 and float(np.mean(bps[t - 3 : t])) < 0.32 and closes[t] < pos["peak_price"] * 0.72):
                        ex_px = (trail_px if lows[t] <= trail_px else closes[t]) * (1.0 - slip_r)
                        gm = ex_px / pos["exec_entry_price"]
                        pnl = pos["pos_usd"] * pos["remaining_frac"] * (gm * (1.0 - fee_r) - 1.0)
                        pos["realized_pnl_usd"] += pnl
                        equity += pnl
                        out_lbl = f"💎 MOONBAG ({gm:.1f}x)"
                        events.append({"time": cur_ts, "mc": ex_px * supply_est, "type": "MOON", "label": out_lbl})
                        trades.append({"Symbol": symbol, "Entry Time": pos["entry_time"], "Exit Time": cur_ts, "Entry MC ($)": pos["entry_mc"], "SL MC ($)": pos["sl_mc"], "Peak MC ($)": pos["peak_price"] * supply_est, "Exit MC ($)": ex_px * supply_est, "Max Mult": round(peak_mult, 2), "PnL ($)": round(pos["realized_pnl_usd"], 2), "Outcome": out_lbl, "_fibs_mc": pos["fibs_mc"]})
                        in_pos, pos, last_exit = False, None, t

        if (start_ts is None or cur_ts >= start_ts) and (end_ts is None or cur_ts <= end_ts):
            past_o, past_h, past_l, past_c = opens[:t], highs[:t], lows[:t], closes[:t]
            ath_idx = int(np.argmax(np.maximum(past_o, past_c))) if ignore_mev_wicks else int(np.argmax(past_h))
            run_ath = float(np.maximum(past_o, past_c)[ath_idx]) if ignore_mev_wicks else float(past_h[ath_idx])
            run_ath_mc = run_ath * supply_est
            sw_low = float(np.min(past_l[: ath_idx + 1]))
            if sw_low >= run_ath * 0.90:
                sw_low = float(np.min(past_l))
            fibs = compute_fib_levels(sw_low, run_ath)
            fibs_mc = {k: v * supply_est for k, v in fibs.items()} if fibs else {}
            fib_key = "fib_618" if "0.618" in entry_fib else ("fib_886" if "0.886" in entry_fib else "fib_786")
            fib_lbl = "0.618" if "0.618" in entry_fib else ("0.886" if "0.886" in entry_fib else "0.786")
            dd_now = max(0.0, ((run_ath - float(past_c[-1])) / run_ath) * 100.0) if run_ath > 0 else 0.0
            if era_snap is None:
                era_snap = {"existed": True, "fibs_mc": fibs_mc, "max_dd_seen": dd_now, "running_ath_mc": run_ath_mc, "reason": f"Δεν έφτασε στο Fib {fib_lbl} (Running ATH {fmt_usd(run_ath_mc)}, max dip -{dd_now:.0f}%)"}
            else:
                era_snap["max_dd_seen"] = max(era_snap.get("max_dd_seen", 0.0), dd_now)
                era_snap["running_ath_mc"] = max(era_snap.get("running_ath_mc", 0.0), run_ath_mc)
                if not trades:
                    era_snap["fibs_mc"] = fibs_mc
                    era_snap["reason"] = f"Δεν ενεργοποιήθηκε το Fib {fib_lbl} (ATH {fmt_usd(era_snap['running_ath_mc'])}, max dip -{era_snap['max_dd_seen']:.0f}%)"
            if not in_pos and (t - last_exit) >= 3 and run_ath_mc >= min_ath_mc and (t - 1) > ath_idx and (run_ath > traded_ath * 1.15 or traded_ath < 0) and fibs:
                tgt = fibs[fib_key]
                if float(past_c[-1]) > tgt * 0.95 and lows[t] <= tgt:
                    raw_f = min(opens[t], tgt) if opens[t] < tgt else tgt
                    ex_entry = raw_f * (1.0 + slip_r)
                    sl_px = 0.0 if no_sl else (fibs["sl_below_95"] if fibs["sl_below_95"] < raw_f * 0.92 else raw_f * 0.46)
                    stop_p = 1.0 if no_sl else max(0.05, min(0.85, (ex_entry - sl_px) / ex_entry))
                    pos_usd = min(risk_per_trade_usd / stop_p, equity * 0.25)
                    equity -= pos_usd * fee_r
                    events.append({"time": cur_ts, "mc": ex_entry * supply_est, "type": "ENTRY", "label": f"🎯 BUY {fib_lbl}"})
                    era_snap["reason"] = f"✅ Ενεργοποιήθηκε στο Fib {fib_lbl} στις {cur_ts.strftime('%Y-%m-%d')}"
                    pos = {"entry_time": cur_ts, "exec_entry_price": ex_entry, "entry_mc": ex_entry * supply_est, "peak_price": max(ex_entry, highs[t]), "sl_price": sl_px, "sl_mc": sl_px * supply_est if sl_px > 0 else 0.0, "sl_at_be": False, "pos_usd": pos_usd, "remaining_frac": 1.0, "realized_pnl_usd": -(pos_usd * fee_r), "fibs_mc": fibs_mc, "tps": [{"name": "TP1 (2x Fast — 50%)", "price": ex_entry * 2.0, "frac": 0.50, "hit": False}, {"name": "TP2 (1.618 — 25%)", "price": max(fibs["ext_1618"], ex_entry * 3.5), "frac": 0.25, "hit": False}]}
                    in_pos, traded_ath = True, run_ath

        mtm = equity + (pos["pos_usd"] * pos["remaining_frac"] * ((closes[t] / pos["exec_entry_price"]) - 1.0) if in_pos else 0.0)
        peak_eq = max(peak_eq, mtm)
        max_dd = max(max_dd, ((peak_eq - mtm) / peak_eq * 100.0) if peak_eq > 0 else 0.0)
        eq_pts.append({"time": cur_ts, "equity_usd": mtm})

    if in_pos and pos is not None:
        last_c = closes[-1] * (1.0 - slip_r)
        gm = last_c / pos["exec_entry_price"]
        pnl = pos["pos_usd"] * pos["remaining_frac"] * (gm * (1.0 - fee_r) - 1.0)
        pos["realized_pnl_usd"] += pnl
        equity += pnl
        out_lbl = f"💎 MOONBAG LIVE ({gm:.1f}x)" if pos["tps"][-1]["hit"] else "OPEN (MTM)"
        trades.append({"Symbol": symbol, "Entry Time": pos["entry_time"], "Exit Time": last_ts, "Entry MC ($)": pos["entry_mc"], "SL MC ($)": pos["sl_mc"], "Peak MC ($)": pos["peak_price"] * supply_est, "Exit MC ($)": last_c * supply_est, "Max Mult": round(pos["peak_price"] / pos["exec_entry_price"], 2), "PnL ($)": round(pos["realized_pnl_usd"], 2), "Outcome": out_lbl, "_fibs_mc": pos["fibs_mc"]})
    return {"trades": trades, "events": events, "equity_curve": pd.DataFrame(eq_pts), "metrics": compute_backtest_metrics(trades, initial_portfolio_usd, max_dd), "era_snapshot": era_snap or {"existed": False, "reason": "Χωρίς κεριά."}}


# ==============================================================================
# TAB 6 ENGINE: HYPERLIQUID/KRAKEN LIVE + PLAIN GREEK BUY/SELL STOP PLANS + ZERO LOOK-AHEAD DAY BACKTEST
# ==============================================================================
@st.cache_data(ttl=45, show_spinner=False)
def fetch_live_majors_radar() -> tuple[pd.DataFrame, dict, str]:
    target = ["BTC", "ETH", "SOL", "BNB", "HYPE", "PUMP", "DOGE", "XRP", "LINK", "NEAR", "SUI"]
    try:
        r = requests.post("https://api.hyperliquid.xyz/info", json={"type": "metaAndAssetCtxs"}, headers={**HEADERS, "Content-Type": "application/json"}, timeout=8)
        if r.status_code == 200:
            payload = r.json()
            if isinstance(payload, list) and len(payload) >= 2:
                uni, ctxs = payload[0].get("universe", []), payload[1]
                cmap = {m.get("name", ""): ctxs[i] for i, m in enumerate(uni) if i < len(ctxs)}
                rows, raw = [], {}
                for sym in target:
                    c = cmap.get(sym)
                    if not c:
                        continue
                    mark = float(c.get("markPx") or 0.0)
                    oracle = float(c.get("oraclePx") or mark)
                    prev = float(c.get("prevDayPx") or mark)
                    if mark <= 0:
                        continue
                    chg24 = ((mark - prev) / prev * 100.0) if prev > 0 else 0.0
                    f8 = float(c.get("funding") or 0.0) * 8.0 * 100.0
                    basis = ((mark - oracle) / oracle * 100.0) if oracle > 0 else 0.0
                    oi = float(c.get("openInterest") or 0.0) * mark
                    if f8 <= -0.002 and chg24 <= -2.0:
                        sig = "🟢 ΕΥΚΑΙΡΙΑ ΑΓΟΡΑΣ (Long Flush + Αρνητικό Funding)"
                    elif chg24 <= -2.5 and basis <= 0.02:
                        sig = "🟡 ΕΤΟΙΜΟ ΓΙΑ BUY LIMIT (Dip)"
                    elif f8 >= 0.025 and chg24 >= 4.0:
                        sig = "🔴 ΥΠΕΡΘΕΡΜΑΝΣΗ — ΠΡΟΣΟΧΗ ΓΙΑ SHORT"
                    else:
                        sig = "⚪ ΑΝΑΜΟΝΗ — Βάλε Buy Stop / Sell Stop"
                    raw[sym] = {"symbol": sym, "mark": mark, "oracle": oracle, "chg24": chg24, "f8": f8, "basis": basis, "oi": oi, "signal": sig}
                    rows.append({"Asset": sym, "Τιμή ($)": fmt_px(mark), "24h %": round(chg24, 2), "Funding 8h": f"{f8:+.4f}%", "Perp-Spot": f"{basis:+.3f}%", "Open Interest": fmt_usd(oi), "Κατάσταση": sig})
                if rows:
                    return pd.DataFrame(rows), raw, "Hyperliquid Live API"
    except Exception:
        pass
    return pd.DataFrame(), {}, "Offline"


@st.cache_data(ttl=90, show_spinner=False)
def fetch_hyperliquid_candles(symbol: str, interval: str = "15m", start_ms: int = 0, end_ms: int = 0) -> pd.DataFrame:
    """Fetches real OHLCV candles from Hyperliquid for ANY historical date (zero geo-block)."""
    try:
        r = requests.post(
            "https://api.hyperliquid.xyz/info",
            json={"type": "candleSnapshot", "req": {"coin": symbol, "interval": interval, "startTime": int(start_ms), "endTime": int(end_ms)}},
            headers={**HEADERS, "Content-Type": "application/json"},
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            if data:
                rows = [{"time": pd.to_datetime(int(c["t"]), unit="ms"), "open": float(c["o"]), "high": float(c["h"]), "low": float(c["l"]), "close": float(c["c"]), "volume": float(c["v"])} for c in data]
                return pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
    except Exception:
        pass
    return pd.DataFrame()


def build_plain_greek_long_short_plans(asset_info: dict, df_recent: pd.DataFrame, account_usd: float, risk_pct: float, leverage: float) -> dict:
    """
    Produces crystal-clear plain-Greek LONG (Buy Stop / Buy Limit) and SHORT (Sell Stop / Sell Limit)
    trading plans with exact Entry, Stop-Loss, TP1/TP2/TP3, Position Size, Margin, Own Liq & WHY!
    """
    mark = float(asset_info["mark"])
    if df_recent is not None and not df_recent.empty:
        hi_24 = float(df_recent["high"].tail(24).max())
        lo_24 = float(df_recent["low"].tail(24).min())
        hi_72 = float(df_recent["high"].max())
        lo_72 = float(df_recent["low"].min())
    else:
        hi_24, lo_24, hi_72, lo_72 = mark * 1.035, mark * 0.965, mark * 1.07, mark * 0.93

    risk_usd = account_usd * (risk_pct / 100.0)

    def _calc_side(side: str, entry: float, sl: float, tp1: float, tp2: float, tp3: float, order_kind: str, why: str) -> dict:
        dist = max(0.004, abs(entry - sl) / entry)
        notional = min(risk_usd / dist, account_usd * leverage)
        actual_risk = notional * dist
        margin = notional / leverage
        qty = notional / entry if entry > 0 else 0.0
        if leverage <= 1.0:
            own_liq, liq_warn = 0.0, False
        elif side == "LONG":
            own_liq = entry * (1.0 - 0.95 / leverage)
            liq_warn = own_liq >= sl
        else:
            own_liq = entry * (1.0 + 0.95 / leverage)
            liq_warn = own_liq <= sl
        rr = abs(0.5 * (tp1 - entry) + 0.3 * (tp2 - entry) + 0.2 * (tp3 - entry)) / abs(entry - sl) if abs(entry - sl) > 0 else 0.0
        return {"side": side, "order_kind": order_kind, "entry": entry, "sl": sl, "stop_pct": dist * 100.0, "tp1": tp1, "tp2": tp2, "tp3": tp3, "notional": notional, "margin": margin, "qty": qty, "risk_usd": actual_risk, "own_liq": own_liq, "liq_warn": liq_warn, "rr": rr, "why": why}

    # 1. LONG BUY STOP (Breakout / Squeeze above 24h High where Shorts get liquidated!)
    bs_entry = max(hi_24 * 1.002, mark * 1.012)
    bs_sl = min(bs_entry * 0.972, mark * 0.992)
    long_buystop = _calc_side(
        "LONG", bs_entry, bs_sl,
        bs_entry + (bs_entry - bs_sl) * 1.5,
        max(hi_72 * 1.01, bs_entry + (bs_entry - bs_sl) * 2.8),
        bs_entry + (bs_entry - bs_sl) * 4.5,
        "BUY STOP (Σπάσιμο προς τα πάνω)",
        f"Πάνω από το {fmt_px(hi_24)} (24ωρο υψηλό) κάθονται τα stop-loss των Shorts. Αν η τιμή περάσει το {fmt_px(bs_entry)}, οι Shorts κλείνουν αναγκαστικά (Short Squeeze) και σπρώχνουν την τιμή γρήγορα στους στόχους. Αν γυρίσει κάτω από {fmt_px(bs_sl)}, ήταν fakeout και φεύγουμε με max ζημιά {fmt_usd(risk_usd)}.",
    )

    # 2. LONG BUY LIMIT (Dip Sweep below 24h Low where Longs get flushed -> Spot Buy!)
    bl_entry = min(lo_24 * 0.996, mark * 0.972)
    bl_sl = min(lo_72 * 0.985, bl_entry * 0.962)
    long_buylimit = _calc_side(
        "LONG", bl_entry, bl_sl,
        max(mark, bl_entry + (bl_entry - bl_sl) * 1.5),
        max(hi_24, bl_entry + (bl_entry - bl_sl) * 3.0),
        max(hi_72, bl_entry + (bl_entry - bl_sl) * 4.5),
        "BUY LIMIT (Αγορά στο Καθάρισμα / Flush)",
        f"Κάτω από το {fmt_px(lo_24)} καθαρίζουν τα υπερμοχλευμένα Longs (25x). Βάζουμε εντολή αγοράς στο {fmt_px(bl_entry)} για να αγοράσουμε τον πανικό τους. Κάτω από το {fmt_px(bl_sl)} σπάει η μεγάλη στήριξη και κινδυνεύουμε με ντόμινο πτώσης, οπότε εκεί είναι το Stop-Loss μας.",
    )

    # 3. SHORT SELL STOP (Breakdown below 24h Low -> Cascade Short!)
    ss_entry = min(lo_24 * 0.997, mark * 0.986)
    ss_sl = max(ss_entry * 1.028, mark * 1.008)
    short_sellstop = _calc_side(
        "SHORT", ss_entry, ss_sl,
        ss_entry - (ss_sl - ss_entry) * 1.5,
        min(lo_72 * 0.99, ss_entry - (ss_sl - ss_entry) * 2.8),
        ss_entry - (ss_sl - ss_entry) * 4.5,
        "SELL STOP (Σπάσιμο προς τα κάτω / Cascade)",
        f"Αν σπάσει καθαρά το {fmt_px(lo_24)} (24ωρο χαμηλό) και χτυπήσει το {fmt_px(ss_entry)}, ενεργοποιούνται αλυσιδωτές ρευστοποιήσεις Longs που ρίχνουν απότομα την τιμή. Το Stop-Loss στο {fmt_px(ss_sl)} μας προστατεύει αν η τιμή γυρίσει πίσω μέσα στο range.",
    )

    return {"buystop": long_buystop, "buylimit": long_buylimit, "sellstop": short_sellstop}




def select_primary_major_scenario(asset_info: dict, plans: dict, aggr_tape_bias: str = "Αυτόματο (από Live Data)", covered_ok: bool = True) -> tuple[str, dict, str, list[tuple[str, dict]]]:
    """
    Picks ONE clear Primary Scenario ('buylimit', 'buystop', or 'sellstop') so the user never gets confused
    or places conflicting orders!
    Uses live Funding, 24h %, Perp-vs-Spot Basis, plus optional live confirmation from Aggr.trade & Liquidate.fun.
    """
    chg24 = float(asset_info.get("chg24") or 0.0)
    f8 = float(asset_info.get("f8") or 0.0)
    basis = float(asset_info.get("basis") or 0.0)

    # User explicitly read Aggr.trade / Liquidate.fun live board
    if "Πανικός / Κόκκινο" in aggr_tape_bias or not covered_ok:
        chosen_key = "sellstop"
        why_pick = "Στο Liquidate.fun το book είναι κόκκινο (<0.95x) ή στο Aggr.trade σκάνε μαζικές κόκκινες πωλήσεις χωρίς απορρόφηση → ΜΗΝ πιάνεις το μαχαίρι! Πάμε μόνο με το σπάσιμο προς τα κάτω (SELL STOP)."
    elif "Πράσινες Αγορές / Breakout" in aggr_tape_bias:
        chosen_key = "buystop"
        why_pick = "Στο Aggr.trade μπαίνουν δυνατές πράσινες αγορές (market buys) → επιλέγουμε BUY STOP πάνω από το υψηλό για να πιάσουμε το Short Squeeze."
    elif "Καθάρισμα Longs + Απορρόφηση" in aggr_tape_bias:
        chosen_key = "buylimit"
        why_pick = "Το book κάτω απορροφά (πράσινο Covered ≥1.05x) και στο Aggr.trade φαίνονται αγοραστές στη βουτιά → επιλέγουμε BUY LIMIT στο Long Liquidation level."
    else:
        # Fully automatic selection from live Hyperliquid/Kraken data
        if f8 <= -0.001 or (chg24 <= -2.0 and basis <= 0.02):
            chosen_key = "buylimit"
            why_pick = f"Αυτόματη Επιλογή: 24h {chg24:+.1f}%, Funding {f8:+.4f}% & Spot ≥ Perp ({basis:+.3f}%). Η αγορά έχει ήδη πιέσει τους Longs — το πιο καθαρό setup είναι BUY LIMIT στη βουτιά (Flush)."
        elif chg24 >= 2.5 and f8 < 0.025:
            chosen_key = "buystop"
            why_pick = f"Αυτόματη Επιλογή: Δυνατό ανοδικό momentum ({chg24:+.1f}%) χωρίς υπερθέρμανση στο Funding ({f8:+.4f}%) → το πιο καθαρό setup είναι BUY STOP στο σπάσιμο προς τα πάνω (Short Squeeze)."
        elif chg24 <= -3.5 and f8 > 0.01:
            chosen_key = "sellstop"
            why_pick = f"Αυτόματη Επιλογή: Πτώση ({chg24:+.1f}%) ενώ οι Longs πληρώνουν ακόμα θετικό Funding ({f8:+.4f}%) → κίνδυνος cascade προς τα κάτω, οπότε το κύριο σενάριο είναι SELL STOP."
        else:
            chosen_key = "buylimit"
            why_pick = f"Αυτόματη Επιλογή (Range / Ισορροπία): Το {asset_info['symbol']} είναι μέσα στο εύρος του. Το ασφαλέστερο και πιο +EV πλάνο είναι να περιμένεις με BUY LIMIT στο κάτω καθάρισμα (αντί να κυνηγάς στη μέση)."

    labels = {
        "buylimit": "🟢 ΚΥΡΙΟ ΣΕΝΑΡΙΟ ΤΩΡΑ: ΑΓΟΡΑ ΣΕ ΠΤΩΣΗ (BUY LIMIT)",
        "buystop": "🟢 ΚΥΡΙΟ ΣΕΝΑΡΙΟ ΤΩΡΑ: ΑΓΟΡΑ ΣΕ ΣΠΑΣΙΜΟ ΠΡΟΣ ΤΑ ΠΑΝΩ (BUY STOP)",
        "sellstop": "🔴 ΚΥΡΙΟ ΣΕΝΑΡΙΟ ΤΩΡΑ: SHORT ΣΕ ΣΠΑΣΙΜΟ ΠΡΟΣ ΤΑ ΚΑΤΩ (SELL STOP)",
    }
    backups = [(k, plans[k]) for k in ("buylimit", "buystop", "sellstop") if k != chosen_key]
    return labels[chosen_key], plans[chosen_key], why_pick, backups


def run_majors_liquidation_backtest_zero_lookahead(df: pd.DataFrame, symbol: str, account_usd: float, risk_pct: float, leverage: float, target_date: datetime.date, window_days: int = 0) -> dict:
    """
    100% Zero Look-Ahead Backtest for Liquidate.fun / Majors Liquidity Sweeps on a chosen day:
      - Rolling 24-bar High/Low computed STRICTLY on [t-24 .. t-1] (never uses bar t or future!).
      - 🟢 LONG SIGNAL: Bar t-1 sweeps below rolling Low AND closes back inside with lower wick >= 30% -> Buy at open[t], SL below sweep low, TP1 1.5R (50%), TP2 3.0R (50%).
      - 🔴 SHORT SIGNAL: Bar t-1 sweeps above rolling High AND closes back inside with upper wick >= 30% -> Short at open[t], SL above sweep high, TP1 1.5R (50%), TP2 3.0R (50%).
      - Only opens signals inside [target_date - window_days .. target_date + window_days], then walks forward to verify if they WON or LOST!
    """
    if df is None or len(df) < 35:
        return {"trades": [], "events": [], "metrics": _empty_metrics(account_usd)}
    d = compute_ohlcv_orderflow_metrics(df.sort_values("time").reset_index(drop=True))
    start_ts = pd.Timestamp(target_date - datetime.timedelta(days=window_days))
    end_ts = pd.Timestamp(target_date + datetime.timedelta(days=window_days)) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)

    opens, highs, lows, closes = [d[c].values for c in ("open", "high", "low", "close")]
    lwicks, uwicks, times = d["lower_wick_ratio"].values, d["upper_wick_ratio"].values, d["time"].values
    risk_usd = account_usd * (risk_pct / 100.0)
    fee_r = 0.0005  # 0.05% taker fee per side

    trades, events = [], []
    in_pos, pos = False, None
    equity, peak_eq, max_dd = account_usd, account_usd, 0.0

    for t in range(26, len(d)):
        cur_ts = pd.Timestamp(times[t])
        # 1. Manage open trade (SL-first conservative!)
        if in_pos:
            if pos["side"] == "LONG":
                if lows[t] <= pos["sl"]:
                    pnl = -pos["rem"] * pos["notional"] * ((pos["entry"] - pos["sl"]) / pos["entry"] + fee_r)
                    pos["pnl"] += pnl
                    equity += pnl
                    res_lbl = "✅ ΚΕΡΔΟΣ (TP1 + BE)" if pos["tp1_hit"] else "❌ STOP LOSS"
                    events.append({"time": cur_ts, "px": pos["sl"], "type": "SL", "label": res_lbl})
                    trades.append({**pos["row"], "Έξοδος": cur_ts, "Τιμή Εξόδου": fmt_px(pos["sl"]), "Δούλεψε;": res_lbl, "PnL ($)": round(pos["pnl"], 2)})
                    in_pos, pos = False, None
                else:
                    if not pos["tp1_hit"] and highs[t] >= pos["tp1"]:
                        pnl = 0.5 * pos["notional"] * ((pos["tp1"] - pos["entry"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        pos["rem"] = 0.5
                        pos["tp1_hit"] = True
                        pos["sl"] = pos["entry"] * 1.001
                        equity += pnl
                        events.append({"time": cur_ts, "px": pos["tp1"], "type": "TP", "label": "💰 TP1 (1.5R)"})
                    if highs[t] >= pos["tp2"]:
                        pnl = pos["rem"] * pos["notional"] * ((pos["tp2"] - pos["entry"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        equity += pnl
                        events.append({"time": cur_ts, "px": pos["tp2"], "type": "TP", "label": "🏆 TP2 (3R)"})
                        trades.append({**pos["row"], "Έξοδος": cur_ts, "Τιμή Εξόδου": fmt_px(pos["tp2"]), "Δούλεψε;": "✅ ΚΕΡΔΟΣ (FULL TP2)", "PnL ($)": round(pos["pnl"], 2)})
                        in_pos, pos = False, None
            else:  # SHORT
                if highs[t] >= pos["sl"]:
                    pnl = -pos["rem"] * pos["notional"] * ((pos["sl"] - pos["entry"]) / pos["entry"] + fee_r)
                    pos["pnl"] += pnl
                    equity += pnl
                    res_lbl = "✅ ΚΕΡΔΟΣ (TP1 + BE)" if pos["tp1_hit"] else "❌ STOP LOSS"
                    events.append({"time": cur_ts, "px": pos["sl"], "type": "SL", "label": res_lbl})
                    trades.append({**pos["row"], "Έξοδος": cur_ts, "Τιμή Εξόδου": fmt_px(pos["sl"]), "Δούλεψε;": res_lbl, "PnL ($)": round(pos["pnl"], 2)})
                    in_pos, pos = False, None
                else:
                    if not pos["tp1_hit"] and lows[t] <= pos["tp1"]:
                        pnl = 0.5 * pos["notional"] * ((pos["entry"] - pos["tp1"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        pos["rem"] = 0.5
                        pos["tp1_hit"] = True
                        pos["sl"] = pos["entry"] * 0.999
                        equity += pnl
                        events.append({"time": cur_ts, "px": pos["tp1"], "type": "TP", "label": "💰 TP1 (1.5R)"})
                    if lows[t] <= pos["tp2"]:
                        pnl = pos["rem"] * pos["notional"] * ((pos["entry"] - pos["tp2"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        equity += pnl
                        events.append({"time": cur_ts, "px": pos["tp2"], "type": "TP", "label": "🏆 TP2 (3R)"})
                        trades.append({**pos["row"], "Έξοδος": cur_ts, "Τιμή Εξόδου": fmt_px(pos["tp2"]), "Δούλεψε;": "✅ ΚΕΡΔΟΣ (FULL TP2)", "PnL ($)": round(pos["pnl"], 2)})
                        in_pos, pos = False, None

        # 2. Check ZERO LOOK-AHEAD signal on bar t-1 inside chosen date window
        if not in_pos and start_ts <= cur_ts <= end_ts:
            roll_lo = float(np.min(lows[t - 25 : t - 1]))
            roll_hi = float(np.max(highs[t - 25 : t - 1]))

            # Long Sweep & Reclaim on bar t-1
            if lows[t - 1] < roll_lo and closes[t - 1] > roll_lo and lwicks[t - 1] >= 0.25:
                entry = opens[t]
                sl = min(lows[t - 1] * 0.997, entry * 0.992)
                dist = (entry - sl) / entry
                if 0.003 <= dist <= 0.08:
                    notional = min(risk_usd / dist, account_usd * leverage)
                    tp1, tp2 = entry + (entry - sl) * 1.5, entry + (entry - sl) * 3.0
                    events.append({"time": cur_ts, "px": entry, "type": "LONG", "label": "🟢 LONG"})
                    pos = {"side": "LONG", "entry": entry, "sl": sl, "tp1": tp1, "tp2": tp2, "notional": notional, "rem": 1.0, "tp1_hit": False, "pnl": -(notional * fee_r), "row": {"Ώρα Σήματος": cur_ts, "Κατεύθυνση": "🟢 LONG (Buy)", "Είσοδος": fmt_px(entry), "Stop-Loss": fmt_px(sl), "TP1 / TP2": f"{fmt_px(tp1)} / {fmt_px(tp2)}", "Θέση ($)": fmt_usd(notional), "Γιατί δόθηκε": f"Καθάρισε Longs κάτω από {fmt_px(roll_lo)} & έκλεισε πίσω με απορρόφηση"}}
                    in_pos = True

            # Short Sweep & Rejection on bar t-1
            elif highs[t - 1] > roll_hi and closes[t - 1] < roll_hi and uwicks[t - 1] >= 0.25:
                entry = opens[t]
                sl = max(highs[t - 1] * 1.003, entry * 1.008)
                dist = (sl - entry) / entry
                if 0.003 <= dist <= 0.08:
                    notional = min(risk_usd / dist, account_usd * leverage)
                    tp1, tp2 = entry - (sl - entry) * 1.5, entry - (sl - entry) * 3.0
                    events.append({"time": cur_ts, "px": entry, "type": "SHORT", "label": "🔴 SHORT"})
                    pos = {"side": "SHORT", "entry": entry, "sl": sl, "tp1": tp1, "tp2": tp2, "notional": notional, "rem": 1.0, "tp1_hit": False, "pnl": -(notional * fee_r), "row": {"Ώρα Σήματος": cur_ts, "Κατεύθυνση": "🔴 SHORT (Sell)", "Είσοδος": fmt_px(entry), "Stop-Loss": fmt_px(sl), "TP1 / TP2": f"{fmt_px(tp1)} / {fmt_px(tp2)}", "Θέση ($)": fmt_usd(notional), "Γιατί δόθηκε": f"Καθάρισε Shorts πάνω από {fmt_px(roll_hi)} & έφαγε απόρριψη"}}
                    in_pos = True

        peak_eq = max(peak_eq, equity)
        max_dd = max(max_dd, ((peak_eq - equity) / peak_eq * 100.0) if peak_eq > 0 else 0.0)

    if in_pos and pos is not None:
        last_c = closes[-1]
        raw_p = ((last_c - pos["entry"]) / pos["entry"]) if pos["side"] == "LONG" else ((pos["entry"] - last_c) / pos["entry"])
        pos["pnl"] += pos["rem"] * pos["notional"] * (raw_p - fee_r)
        trades.append({**pos["row"], "Έξοδος": pd.Timestamp(times[-1]), "Τιμή Εξόδου": fmt_px(last_c), "Δούλεψε;": "📌 OPEN (MTM)", "PnL ($)": round(pos["pnl"], 2)})

    return {"trades": trades, "events": events, "metrics": compute_backtest_metrics(trades, account_usd, max_dd)}




# ==============================================================================
# PREVIOUS DAY VOLUME PROFILE (pVAH / pPOC / pVAL) + 02:00-06:00 BIAS + SESSION HOURS ENGINE
# ==============================================================================
ATHENS_TZ = ZoneInfo("Europe/Athens")


def to_athens_series(ts_series: pd.Series) -> pd.Series:
    """Converts naive UTC timestamps from Hyperliquid into Europe/Athens local time (handles EET/EEST automatically)."""
    s = pd.to_datetime(ts_series)
    if s.dt.tz is None:
        s = s.dt.tz_localize("UTC")
    return s.dt.tz_convert(ATHENS_TZ)


def is_in_allowed_trading_hours(dt_athens: pd.Timestamp) -> bool:
    """
    Strict user trading windows (Europe/Athens local time):
      - Morning Session:   08:00 – 13:00 (inclusive of 08:00 up to 13:00)
      - Afternoon Session: 16:10 – 22:00 (inclusive of 16:10 up to 22:00)
    """
    mins = dt_athens.hour * 60 + dt_athens.minute
    in_morning = (8 * 60) <= mins <= (13 * 60)
    in_afternoon = (16 * 60 + 10) <= mins <= (22 * 60)
    return in_morning or in_afternoon


def compute_session_volume_profile(df_session: pd.DataFrame, bins: int = 48, va_pct: float = 0.70) -> dict:
    """Computes exact Yesterday Session Volume Profile (pVAH, pPOC, pVAL, pHigh, pLow) — zero look-ahead."""
    if df_session is None or df_session.empty:
        return {"ok": False}
    lo_all = float(df_session["low"].min())
    hi_all = float(df_session["high"].max())
    if hi_all <= lo_all or lo_all <= 0:
        return {"ok": False}

    edges = np.linspace(lo_all, hi_all, bins + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    vol_hist = np.zeros(bins, dtype=float)

    for _, row in df_session.iterrows():
        lo, hi, v = float(row["low"]), float(row["high"]), float(row["volume"])
        if v <= 0:
            continue
        i0 = max(0, min(bins - 1, int(np.searchsorted(edges, lo, side="right") - 1)))
        i1 = max(0, min(bins - 1, int(np.searchsorted(edges, hi, side="right") - 1)))
        n_touched = max(1, i1 - i0 + 1)
        vol_hist[i0 : i1 + 1] += v / n_touched

    tot_vol = float(vol_hist.sum())
    if tot_vol <= 0:
        return {"ok": False}

    poc_idx = int(np.argmax(vol_hist))
    poc_px = float(centers[poc_idx])

    target_vol = tot_vol * va_pct
    acc_vol = float(vol_hist[poc_idx])
    left, right = poc_idx, poc_idx
    while acc_vol < target_vol and (left > 0 or right < bins - 1):
        v_left = vol_hist[left - 1] if left > 0 else -1.0
        v_right = vol_hist[right + 1] if right < bins - 1 else -1.0
        if v_right >= v_left and right < bins - 1:
            right += 1
            acc_vol += float(vol_hist[right])
        elif left > 0:
            left -= 1
            acc_vol += float(vol_hist[left])
        else:
            break

    return {
        "ok": True,
        "pVAH": float(edges[right + 1]),
        "pPOC": poc_px,
        "pVAL": float(edges[left]),
        "pHigh": hi_all,
        "pLow": lo_all,
        "tot_vol": tot_vol,
    }


def classify_02_06_session_bias(df_02_06: pd.DataFrame, vp: dict) -> dict:
    """
    Exact User Rule:
      Evaluates where the market opens & trades between 02:00 and 06:00 (Europe/Athens) relative to Yesterday's Value Area:
        - Opens/closes in 02:00–06:00 BELOW pVAL -> 🔴 BEARISH (ψάχνουμε ΜΟΝΟ SHORT σε Απορρόφηση ή Breakdown)
        - Opens/closes in 02:00–06:00 ABOVE pVAH -> 🟢 BULLISH (ψάχνουμε ΜΟΝΟ LONG σε Απορρόφηση ή Breakout Up)
        - Inside pVAL–pVAH -> 🟡 BALANCED (περιμένουμε Breakout Up/Down με Liquidation confluence ή Sweep στα άκρα)
      Note: pPOC is STRICTLY for Targets (TP), NEVER for Entry!
    """
    if not vp or not vp.get("ok") or df_02_06 is None or df_02_06.empty:
        return {
            "bias": "NEUTRAL",
            "badge": "⚪ Χωρίς δεδομένα 02:00–06:00",
            "allow_long": True,
            "allow_short": True,
            "ref_open": 0.0,
            "ref_close": 0.0,
            "desc": "Δεν βρέθηκαν κεριά για το παράθυρο 02:00–06:00.",
        }

    pvah, ppoc, pval = vp["pVAH"], vp["pPOC"], vp["pVAL"]
    win_open = float(df_02_06["open"].iloc[0])
    win_close = float(df_02_06["close"].iloc[-1])
    win_mid = 0.5 * (win_open + win_close)

    if win_open < pval and win_close < pval:
        return {
            "bias": "BEARISH",
            "badge": "🔴 ΠΤΩΤΙΚΗ ΤΑΣΗ (02:00–06:00 ΚΑΤΩ από χθεσινή αξία pVAL)",
            "allow_long": False,
            "allow_short": True,
            "ref_open": win_open,
            "ref_close": win_close,
            "desc": f"Στο παράθυρο 02:00–06:00 η αγορά άνοιξε ({fmt_px(win_open)}) και έμεινε ({fmt_px(win_close)}) ΚΑΤΩ από το χθεσινό pVAL ({fmt_px(pval)}). Ψάχνουμε ΜΟΝΟ SHORT (Απορρόφηση/Απόρριψη στο pVAL ή Breakdown σε Liquidation level). Το pPOC ({fmt_px(ppoc)}) χρησιμοποιείται μόνο ως στόχος, ΠΟΤΕ ως entry.",
        }
    elif win_open > pvah and win_close > pvah:
        return {
            "bias": "BULLISH",
            "badge": "🟢 ΑΝΟΔΙΚΗ ΤΑΣΗ (02:00–06:00 ΠΑΝΩ από χθεσινή αξία pVAH)",
            "allow_long": True,
            "allow_short": False,
            "ref_open": win_open,
            "ref_close": win_close,
            "desc": f"Στο παράθυρο 02:00–06:00 η αγορά άνοιξε ({fmt_px(win_open)}) και έμεινε ({fmt_px(win_close)}) ΠΑΝΩ από το χθεσινό pVAH ({fmt_px(pvah)}). Ψάχνουμε ΜΟΝΟ LONG (Απορρόφηση στο pVAH ή Breakout Up σε Liquidation level). Το pPOC ({fmt_px(ppoc)}) χρησιμοποιείται μόνο ως στόχος, ΠΟΤΕ ως entry.",
        }
    elif win_mid < pval:
        return {
            "bias": "BEARISH",
            "badge": "🔴 ΠΤΩΤΙΚΗ ΚΛΙΣΗ (02:00–06:00 μέσος όρος ΚΑΤΩ από pVAL)",
            "allow_long": False,
            "allow_short": True,
            "ref_open": win_open,
            "ref_close": win_close,
            "desc": f"Στο 02:00–06:00 η τιμή κινήθηκε κυρίως κάτω από το pVAL ({fmt_px(pval)}). Εστιάζουμε σε SHORT setups σε Απορρόφηση ή Breakdown.",
        }
    elif win_mid > pvah:
        return {
            "bias": "BULLISH",
            "badge": "🟢 ΑΝΟΔΙΚΗ ΚΛΙΣΗ (02:00–06:00 μέσος όρος ΠΑΝΩ από pVAH)",
            "allow_long": True,
            "allow_short": False,
            "ref_open": win_open,
            "ref_close": win_close,
            "desc": f"Στο 02:00–06:00 η τιμή κινήθηκε κυρίως πάνω από το pVAH ({fmt_px(pvah)}). Εστιάζουμε σε LONG setups σε Απορρόφηση ή Breakout Up.",
        }
    else:
        return {
            "bias": "BALANCED",
            "badge": "🟡 ΙΣΟΡΡΟΠΙΑ (02:00–06:00 ΜΕΣΑ στη χθεσινή αξία pVAL–pVAH)",
            "allow_long": True,
            "allow_short": True,
            "ref_open": win_open,
            "ref_close": win_close,
            "desc": f"Στο 02:00–06:00 η αγορά έμεινε μέσα στην αξία ({fmt_px(pval)} – {fmt_px(pvah)}). ΔΕΝ μπαίνουμε στο pPOC ({fmt_px(ppoc)})! Περιμένουμε είτε Απορρόφηση στα άκρα (pVAL / pVAH) είτε καθαρό Breakout Up / Breakdown με Liquidation level.",
        }


def build_vp_confluence_major_plan(asset_info: dict, df_72h: pd.DataFrame, account_usd: float, risk_pct: float, leverage: float, aggr_bias: str = "Αυτόματο", covered_ok: bool = True) -> dict:
    """
    Live Desk Planner following exact user rules:
      1. Bias computed strictly from 02:00–06:00 (Athens) vs Yesterday's pVAH/pVAL.
      2. pPOC is strictly used as a TARGET (TP), NEVER as Entry!
      3. Supports BOTH Absorption (Limit at pVAH/pVAL/Heavy Liq) AND Breakout Up / Breakdown (Stop at Heavy Liq + pHigh/pLow).
      4. Trading Hours status (08:00–13:00 & 16:10–22:00 Athens).
    """
    mark = float(asset_info["mark"])
    vp = {"ok": False}
    bias_info = classify_02_06_session_bias(pd.DataFrame(), vp)

    if df_72h is not None and not df_72h.empty:
        df_s = df_72h.sort_values("time").copy()
        df_s["time_ath"] = to_athens_series(df_s["time"])
        df_s["day_ath"] = df_s["time_ath"].dt.date
        days = sorted(df_s["day_ath"].unique())
        if len(days) >= 2:
            yest_df = df_s[df_s["day_ath"] == days[-2]]
            today_df = df_s[df_s["day_ath"] == days[-1]]
            vp = compute_session_volume_profile(yest_df)
            df_02_06 = today_df[(today_df["time_ath"].dt.hour >= 2) & (today_df["time_ath"].dt.hour < 6)]
            if df_02_06.empty:
                df_02_06 = today_df.head(8)
            bias_info = classify_02_06_session_bias(df_02_06, vp)
        elif len(days) == 1:
            vp = compute_session_volume_profile(df_s)

    now_ath = pd.Timestamp.now(tz=ATHENS_TZ)
    in_hours = is_in_allowed_trading_hours(now_ath)

    risk_usd = account_usd * (risk_pct / 100.0)
    pvah = vp["pVAH"] if vp.get("ok") else mark * 1.025
    ppoc = vp["pPOC"] if vp.get("ok") else mark
    pval = vp["pVAL"] if vp.get("ok") else mark * 0.975
    phi = vp["pHigh"] if vp.get("ok") else mark * 1.04
    plo = vp["pLow"] if vp.get("ok") else mark * 0.96

    heavy_long_liq = min(plo * 0.996, mark * 0.968)
    heavy_short_liq = max(phi * 1.004, mark * 1.032)

    def _mk(side: str, kind: str, entry: float, sl: float, tp1: float, tp2: float, tp3: float, why: str) -> dict:
        dist = max(0.004, abs(entry - sl) / entry)
        notional = min(risk_usd / dist, account_usd * leverage)
        actual_risk = notional * dist
        margin = notional / leverage
        qty = notional / entry if entry > 0 else 0.0
        own_liq = 0.0 if leverage <= 1.0 else (entry * (1.0 - 0.95 / leverage) if side == "LONG" else entry * (1.0 + 0.95 / leverage))
        liq_warn = (own_liq >= sl) if (side == "LONG" and leverage > 1.0) else ((own_liq <= sl) if (side == "SHORT" and leverage > 1.0) else False)
        rr = abs(0.5 * (tp1 - entry) + 0.3 * (tp2 - entry) + 0.2 * (tp3 - entry)) / abs(entry - sl) if abs(entry - sl) > 0 else 0.0
        return {"side": side, "order_kind": kind, "entry": entry, "sl": sl, "stop_pct": dist * 100.0, "tp1": tp1, "tp2": tp2, "tp3": tp3, "notional": notional, "margin": margin, "qty": qty, "risk_usd": actual_risk, "own_liq": own_liq, "liq_warn": liq_warn, "rr": rr, "why": why}

    # LONG Absorption (at pVAH if Bullish, or pVAL/Heavy Long Liq if Balanced — NEVER at pPOC!)
    if bias_info["bias"] == "BULLISH":
        la_entry = pvah  # STRICTLY pVAH, never pPOC
        la_sl = min(pval * 0.995, la_entry * 0.972)
        la_tp1 = max(phi, la_entry + (la_entry - la_sl) * 1.5)
        la_tp2 = max(heavy_short_liq * 1.02, la_entry + (la_entry - la_sl) * 2.8)
        la_tp3 = la_entry + (la_entry - la_sl) * 4.2
        la_why = f"02:00–06:00 άνοιξε ΠΑΝΩ από την αξία → ψάχνουμε ΜΟΝΟ Long. Περιμένουμε Απορρόφηση στο χθεσινό pVAH ({fmt_px(pvah)}) με SL κάτω από pVAL ({fmt_px(la_sl)}) και στόχο τα πάνω Short Liquidations ({fmt_px(la_tp1)} / {fmt_px(la_tp2)})."
    else:
        la_entry = min(pval, heavy_long_liq) if mark > pval else heavy_long_liq
        la_sl = min(plo * 0.985, la_entry * 0.968)
        # pPOC is strictly a TARGET!
        la_tp1 = ppoc if ppoc > la_entry * 1.008 else (la_entry + (la_entry - la_sl) * 1.5)
        la_tp2 = pvah if pvah > la_tp1 * 1.005 else (la_entry + (la_entry - la_sl) * 2.8)
        la_tp3 = max(heavy_short_liq, la_entry + (la_entry - la_sl) * 4.2)
        la_why = f"Απορρόφηση στο κάτω άκρο pVAL / Heavy Long Liq ({fmt_px(la_entry)}) με SL κάτω από το pLow ({fmt_px(la_sl)}). Πρώτος στόχος το χθεσινό pPOC ({fmt_px(la_tp1)}) και δεύτερος το pVAH ({fmt_px(la_tp2)})."

    long_abs = _mk("LONG", "BUY LIMIT — Απορρόφηση (pVAH / pVAL + Liq)", la_entry, la_sl, la_tp1, la_tp2, la_tp3, la_why)

    # LONG Breakout Up (above pHigh / Heavy Short Liq when Liq level agrees!)
    lb_entry = max(phi * 1.002, mark * 1.008)
    lb_sl = min(pvah * 0.996, lb_entry * 0.975)
    long_brk = _mk(
        "LONG", "BUY STOP — Breakout Up (Σπάσιμο pHigh + Short Liq Squeeze)", lb_entry, lb_sl,
        max(heavy_short_liq, lb_entry + (lb_entry - lb_sl) * 1.5),
        lb_entry + (lb_entry - lb_sl) * 2.8,
        lb_entry + (lb_entry - lb_sl) * 4.2,
        f"Breakout Up πάνω από το χθεσινό υψηλό ({fmt_px(phi)}) όπου συμφωνεί το Short Liquidation cluster ({fmt_px(heavy_short_liq)}). Αν σπάσει με όγκο στο Aggr.trade (08:00–13:00 ή 16:10–22:00), παίρνουμε το Short Squeeze με SL κάτω από pVAH ({fmt_px(lb_sl)}).",
    )

    # SHORT Absorption (at pVAL if Bearish, or pVAH/Heavy Short Liq if Balanced — NEVER at pPOC!)
    if bias_info["bias"] == "BEARISH":
        sa_entry = pval  # STRICTLY pVAL, never pPOC
        sa_sl = max(pvah * 1.005, sa_entry * 1.028)
        sa_tp1 = min(plo, sa_entry - (sa_sl - sa_entry) * 1.5)
        sa_tp2 = min(heavy_long_liq * 0.98, sa_entry - (sa_sl - sa_entry) * 2.8)
        sa_tp3 = sa_entry - (sa_sl - sa_entry) * 4.2
        sa_why = f"02:00–06:00 άνοιξε ΚΑΤΩ από την αξία → ψάχνουμε ΜΟΝΟ Short. Περιμένουμε Απορρόφηση/Απόρριψη στο χθεσινό pVAL ({fmt_px(pval)}) με SL πάνω από pVAH ({fmt_px(sa_sl)}) και στόχο τα κάτω Long Liquidations ({fmt_px(sa_tp1)} / {fmt_px(sa_tp2)})."
    else:
        sa_entry = max(pvah, heavy_short_liq) if mark < pvah else heavy_short_liq
        sa_sl = max(phi * 1.015, sa_entry * 1.032)
        # pPOC is strictly a TARGET!
        sa_tp1 = ppoc if ppoc < sa_entry * 0.992 else (sa_entry - (sa_sl - sa_entry) * 1.5)
        sa_tp2 = pval if pval < sa_tp1 * 0.995 else (sa_entry - (sa_sl - sa_entry) * 2.8)
        sa_tp3 = min(heavy_long_liq, sa_entry - (sa_sl - sa_entry) * 4.2)
        sa_why = f"Απόρριψη στο πάνω άκρο pVAH / Heavy Short Liq ({fmt_px(sa_entry)}) με SL πάνω από το pHigh ({fmt_px(sa_sl)}). Πρώτος στόχος το χθεσινό pPOC ({fmt_px(sa_tp1)}) και δεύτερος το pVAL ({fmt_px(sa_tp2)})."

    short_abs = _mk("SHORT", "SELL LIMIT — Απορρόφηση/Απόρριψη (pVAL / pVAH + Liq)", sa_entry, sa_sl, sa_tp1, sa_tp2, sa_tp3, sa_why)

    # SHORT Breakdown (below pLow / Heavy Long Liq when Liq level agrees!)
    sb_entry = min(plo * 0.998, mark * 0.992)
    sb_sl = max(pval * 1.004, sb_entry * 1.025)
    short_brk = _mk(
        "SHORT", "SELL STOP — Breakdown (Σπάσιμο pLow + Long Liq Cascade)", sb_entry, sb_sl,
        min(heavy_long_liq, sb_entry - (sb_sl - sb_entry) * 1.5),
        sb_entry - (sb_sl - sb_entry) * 2.8,
        sb_entry - (sb_sl - sb_entry) * 4.2,
        f"Breakdown κάτω από το χθεσινό χαμηλό ({fmt_px(plo)}) όπου συμφωνεί το Long Liquidation cluster ({fmt_px(heavy_long_liq)}). Αν σπάσει με κόκκινο Covered (<1.0x) και όγκο στο Aggr.trade, παίρνουμε το cascade με SL πάνω από pVAL ({fmt_px(sb_sl)}).",
    )

    # Pick THE SINGLE Primary Scenario
    if "Πανικός / Κόκκινο" in aggr_bias or not covered_ok:
        primary, backups = short_brk, [short_abs, long_abs]
        pick_reason = "Κόκκινο Book (<1.0x) ή μαζικές πωλήσεις στο Aggr.trade → Κύριο Σενάριο: Breakdown SHORT."
    elif "Πράσινες Αγορές" in aggr_bias:
        primary, backups = long_brk, [long_abs, short_abs]
        pick_reason = "Δυνατές πράσινες αγορές στο Aggr.trade → Κύριο Σενάριο: Breakout Up LONG."
    elif bias_info["bias"] == "BEARISH":
        primary = short_brk if mark <= plo * 1.006 else short_abs
        backups = [short_abs if primary is short_brk else short_brk]
        pick_reason = f"02:00–06:00 ΚΑΤΩ από pVAL → ΜΟΝΟ SHORT! {'Η τιμή πιέζει το pLow, πάμε για Breakdown.' if primary is short_brk else 'Περιμένουμε Απορρόφηση/Απόρριψη στο pVAL.'}"
    elif bias_info["bias"] == "BULLISH":
        primary = long_brk if mark >= phi * 0.994 else long_abs
        backups = [long_abs if primary is long_brk else long_brk]
        pick_reason = f"02:00–06:00 ΠΑΝΩ από pVAH → ΜΟΝΟ LONG! {'Η τιμή πιέζει το pHigh, πάμε για Breakout Up.' if primary is long_brk else 'Περιμένουμε Απορρόφηση στο pVAH.'}"
    else:
        if abs(mark - pval) <= abs(pvah - mark):
            primary, backups = long_abs, [short_abs, long_brk, short_brk]
            pick_reason = f"Ισορροπία 02:00–06:00 μέσα στην αξία. Πιο κοντά στο pVAL ({fmt_px(pval)}) → περιμένουμε LONG Απορρόφηση με TP1 το pPOC ({fmt_px(ppoc)})."
        else:
            primary, backups = short_abs, [long_abs, short_brk, long_brk]
            pick_reason = f"Ισορροπία 02:00–06:00 μέσα στην αξία. Πιο κοντά στο pVAH ({fmt_px(pvah)}) → περιμένουμε SHORT Απόρριψη με TP1 το pPOC ({fmt_px(ppoc)})."

    return {
        "vp": vp,
        "bias_info": bias_info,
        "now_ath": now_ath,
        "in_hours": in_hours,
        "heavy_long_liq": heavy_long_liq,
        "heavy_short_liq": heavy_short_liq,
        "primary": primary,
        "backups": backups,
        "pick_reason": pick_reason,
    }


def run_vp_liquidation_confluence_backtest(
    df: pd.DataFrame,
    symbol: str,
    account_usd: float,
    risk_pct: float,
    leverage: float,
    target_date: datetime.date,
    window_days: int = 0,
    min_vol_mult: float = 1.4,
    strict_trend_only: bool = True,
    max_trades_per_day: int = 2,
    enforce_hours: bool = True,
) -> dict:
    """
    100% ZERO LOOK-AHEAD BACKTEST matching ALL user rules:
      1. Timezone: Europe/Athens local time.
      2. Yesterday's Volume Profile (pVAH, pPOC, pVAL, pHigh, pLow) computed strictly from day D-1.
      3. Daily Bias computed strictly from 02:00–06:00 (Athens) of day D vs Yesterday's pVAL/pVAH:
         - 02:00–06:00 < pVAL -> ONLY SHORTS
         - 02:00–06:00 > pVAH -> ONLY LONGS
         - Inside -> Extremes / Breakouts
      4. Trading Hours: ONLY opens new trades during 08:00–13:00 and 16:10–22:00 (Athens).
      5. Entries (NEVER at pPOC!):
         - Absorption / Sweep at pVAH / pVAL / pHigh / pLow with volume spike
         - Breakout Up (above pHigh & 24-bar high) / Breakdown (below pLow & 24-bar low) with strong volume & directional close
      6. Targets: Uses pPOC as TP1 when favorable (otherwise 1.5R), TP2 at opposite VA / 3.0R!
    """
    if df is None or len(df) < 40:
        return {"trades": [], "events": [], "vp_lines": {}, "bias_target": {}, "metrics": _empty_metrics(account_usd)}

    d = compute_ohlcv_orderflow_metrics(df.sort_values("time").reset_index(drop=True))
    d["time_ath"] = to_athens_series(d["time"])
    d["day_ath"] = d["time_ath"].dt.date
    d["vol_ma20"] = d["volume"].rolling(20, min_periods=5).mean().shift(1)

    unique_days = sorted(d["day_ath"].unique())
    vp_by_day: dict[datetime.date, dict] = {}
    bias_by_day: dict[datetime.date, dict] = {}
    for idx_d, day_d in enumerate(unique_days):
        if idx_d > 0:
            prev_day = unique_days[idx_d - 1]
            vp_d = compute_session_volume_profile(d[d["day_ath"] == prev_day])
            vp_by_day[day_d] = vp_d
            sub_02_06 = d[(d["day_ath"] == day_d) & (d["time_ath"].dt.hour >= 2) & (d["time_ath"].dt.hour < 6)]
            bias_by_day[day_d] = classify_02_06_session_bias(sub_02_06, vp_d)

    start_day = target_date - datetime.timedelta(days=window_days)
    end_day = target_date + datetime.timedelta(days=window_days)

    opens, highs, lows, closes, vols = [d[c].values for c in ("open", "high", "low", "close", "volume")]
    vma20 = d["vol_ma20"].fillna(0.0).values
    bps, lwicks, uwicks = d["buy_pressure"].values, d["lower_wick_ratio"].values, d["upper_wick_ratio"].values
    times_ath = d["time_ath"].tolist()
    days_arr = d["day_ath"].values

    risk_usd = account_usd * (risk_pct / 100.0)
    fee_r = 0.0005

    trades, events = [], []
    in_pos, pos = False, None
    last_exit_t = -999
    trades_today_cnt: dict[datetime.date, int] = {}
    equity, peak_eq, max_dd = account_usd, account_usd, 0.0

    for t in range(26, len(d)):
        cur_ts = times_ath[t]
        cur_day = days_arr[t]

        # 1. Manage open position (runs 24/7 so stops/targets always execute accurately)
        if in_pos:
            if pos["side"] == "LONG":
                if lows[t] <= pos["sl"]:
                    pnl = -pos["rem"] * pos["notional"] * ((pos["entry"] - pos["sl"]) / pos["entry"] + fee_r)
                    pos["pnl"] += pnl
                    equity += pnl
                    lbl = "✅ ΚΕΡΔΟΣ (TP1 + BE)" if pos["tp1_hit"] else "❌ STOP LOSS"
                    events.append({"time": cur_ts.tz_localize(None), "px": pos["sl"], "type": "SL", "label": lbl})
                    trades.append({**pos["row"], "Έξοδος (Ελλάδα)": cur_ts.strftime("%Y-%m-%d %H:%M"), "Τιμή Εξόδου": fmt_px(pos["sl"]), "Δούλεψε;": lbl, "PnL ($)": round(pos["pnl"], 2)})
                    in_pos, pos, last_exit_t = False, None, t
                else:
                    if not pos["tp1_hit"] and highs[t] >= pos["tp1"]:
                        pnl = 0.5 * pos["notional"] * ((pos["tp1"] - pos["entry"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        pos["rem"] = 0.5
                        pos["tp1_hit"] = True
                        pos["sl"] = pos["entry"] * 1.001
                        equity += pnl
                        events.append({"time": cur_ts.tz_localize(None), "px": pos["tp1"], "type": "TP", "label": f"💰 {pos['tp1_lbl']}"})
                    if highs[t] >= pos["tp2"]:
                        pnl = pos["rem"] * pos["notional"] * ((pos["tp2"] - pos["entry"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        equity += pnl
                        events.append({"time": cur_ts.tz_localize(None), "px": pos["tp2"], "type": "TP", "label": "🏆 TP2"})
                        trades.append({**pos["row"], "Έξοδος (Ελλάδα)": cur_ts.strftime("%Y-%m-%d %H:%M"), "Τιμή Εξόδου": fmt_px(pos["tp2"]), "Δούλεψε;": "✅ ΚΕΡΔΟΣ (FULL TP2)", "PnL ($)": round(pos["pnl"], 2)})
                        in_pos, pos, last_exit_t = False, None, t
            else:
                if highs[t] >= pos["sl"]:
                    pnl = -pos["rem"] * pos["notional"] * ((pos["sl"] - pos["entry"]) / pos["entry"] + fee_r)
                    pos["pnl"] += pnl
                    equity += pnl
                    lbl = "✅ ΚΕΡΔΟΣ (TP1 + BE)" if pos["tp1_hit"] else "❌ STOP LOSS"
                    events.append({"time": cur_ts.tz_localize(None), "px": pos["sl"], "type": "SL", "label": lbl})
                    trades.append({**pos["row"], "Έξοδος (Ελλάδα)": cur_ts.strftime("%Y-%m-%d %H:%M"), "Τιμή Εξόδου": fmt_px(pos["sl"]), "Δούλεψε;": lbl, "PnL ($)": round(pos["pnl"], 2)})
                    in_pos, pos, last_exit_t = False, None, t
                else:
                    if not pos["tp1_hit"] and lows[t] <= pos["tp1"]:
                        pnl = 0.5 * pos["notional"] * ((pos["entry"] - pos["tp1"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        pos["rem"] = 0.5
                        pos["tp1_hit"] = True
                        pos["sl"] = pos["entry"] * 0.999
                        equity += pnl
                        events.append({"time": cur_ts.tz_localize(None), "px": pos["tp1"], "type": "TP", "label": f"💰 {pos['tp1_lbl']}"})
                    if lows[t] <= pos["tp2"]:
                        pnl = pos["rem"] * pos["notional"] * ((pos["entry"] - pos["tp2"]) / pos["entry"] - fee_r)
                        pos["pnl"] += pnl
                        equity += pnl
                        events.append({"time": cur_ts.tz_localize(None), "px": pos["tp2"], "type": "TP", "label": "🏆 TP2"})
                        trades.append({**pos["row"], "Έξοδος (Ελλάδα)": cur_ts.strftime("%Y-%m-%d %H:%M"), "Τιμή Εξόδου": fmt_px(pos["tp2"]), "Δούλεψε;": "✅ ΚΕΡΔΟΣ (FULL TP2)", "PnL ($)": round(pos["pnl"], 2)})
                        in_pos, pos, last_exit_t = False, None, t

        # 2. Evaluate NEW entries STRICTLY inside allowed trading hours (08:00-13:00 & 16:10-22:00 Athens)
        in_date_win = (start_day <= cur_day <= end_day)
        hours_ok = (not enforce_hours) or is_in_allowed_trading_hours(cur_ts)

        if not in_pos and in_date_win and hours_ok and (t - last_exit_t) >= 4 and trades_today_cnt.get(cur_day, 0) < max_trades_per_day:
            vp = vp_by_day.get(cur_day)
            b_day = bias_by_day.get(cur_day)
            if not vp or not vp.get("ok") or not b_day:
                continue

            pvah, ppoc, pval, phi, plo = vp["pVAH"], vp["pPOC"], vp["pVAL"], vp["pHigh"], vp["pLow"]
            vol_ok = (vma20[t - 1] > 0) and (vols[t - 1] >= vma20[t - 1] * min_vol_mult)
            if not vol_ok:
                continue

            # Strictly exclude entries right on pPOC (user rule: pPOC is for targets ONLY, not entry!)
            near_poc = abs(opens[t] - ppoc) / ppoc < 0.0025 if ppoc > 0 else False
            if near_poc:
                continue

            roll_lo = float(np.min(lows[t - 25 : t - 1]))
            roll_hi = float(np.max(highs[t - 25 : t - 1]))

            allow_l = b_day["allow_long"] if strict_trend_only else True
            allow_s = b_day["allow_short"] if strict_trend_only else True

            # 🟢 LONG SETUPS: (1) Absorption at pVAH/pVAL/pLow  OR  (2) Breakout Up above pHigh/roll_hi (Short Liq Sweep!)
            l_abs_pvah = (b_day["bias"] == "BULLISH" and lows[t - 1] <= pvah * 1.004 and closes[t - 1] > pvah and (lwicks[t - 1] >= 0.28 or bps[t - 1] >= 0.62))
            l_abs_pval = (b_day["bias"] == "BALANCED" and lows[t - 1] <= pval * 1.003 and closes[t - 1] > pval and (lwicks[t - 1] >= 0.30 or bps[t - 1] >= 0.62))
            l_break_up = (closes[t - 1] > max(phi, roll_hi) and opens[t - 1] <= max(phi, roll_hi) * 1.002 and bps[t - 1] >= 0.68)

            # 🔴 SHORT SETUPS: (1) Absorption/Reject at pVAL/pVAH/pHigh  OR  (2) Breakdown below pLow/roll_lo (Long Liq Cascade!)
            s_abs_pval = (b_day["bias"] == "BEARISH" and highs[t - 1] >= pval * 0.996 and closes[t - 1] < pval and (uwicks[t - 1] >= 0.28 or bps[t - 1] <= 0.38))
            s_abs_pvah = (b_day["bias"] == "BALANCED" and highs[t - 1] >= pvah * 0.997 and closes[t - 1] < pvah and (uwicks[t - 1] >= 0.30 or bps[t - 1] <= 0.38))
            s_break_dn = (closes[t - 1] < min(plo, roll_lo) and opens[t - 1] >= min(plo, roll_lo) * 0.998 and bps[t - 1] <= 0.32)

            if allow_l and (l_abs_pvah or l_abs_pval or l_break_up):
                entry = opens[t]
                sl = min(lows[t - 1] * 0.996, entry * 0.990)
                dist = (entry - sl) / entry
                if 0.004 <= dist <= 0.06:
                    notional = min(risk_usd / dist, account_usd * leverage)
                    # Use pPOC as TP1 if pPOC is cleanly above entry (>= 1.1R), else 1.5R
                    r_dist = entry - sl
                    if ppoc >= entry + r_dist * 1.1:
                        tp1, tp1_lbl = ppoc, "TP1 (pPOC)"
                    else:
                        tp1, tp1_lbl = entry + r_dist * 1.5, "TP1 (1.5R)"
                    tp2 = max(tp1 + r_dist * 1.2, entry + r_dist * 3.0)
                    setup_name = "Breakout Up (pHigh + Short Liq)" if l_break_up else ("Απορρόφηση pVAH (Bullish 02-06)" if l_abs_pvah else "Απορρόφηση pVAL (Balanced)")
                    events.append({"time": cur_ts.tz_localize(None), "px": entry, "type": "LONG", "label": "🟢 LONG"})
                    pos = {"side": "LONG", "entry": entry, "sl": sl, "tp1": tp1, "tp1_lbl": tp1_lbl, "tp2": tp2, "notional": notional, "rem": 1.0, "tp1_hit": False, "pnl": -(notional * fee_r), "row": {"Ώρα (Ελλάδα)": cur_ts.strftime("%Y-%m-%d %H:%M"), "Κατεύθυνση": "🟢 LONG", "02-06 Τάση": b_day["bias"], "Είσοδος": fmt_px(entry), "SL": fmt_px(sl), "TP1 / TP2": f"{fmt_px(tp1)} ({tp1_lbl}) / {fmt_px(tp2)}", "Θέση ($)": fmt_usd(notional), "Setup (Γιατί)": f"{setup_name} • Vol {vols[t-1]/vma20[t-1]:.1f}x"}}
                    in_pos = True
                    trades_today_cnt[cur_day] = trades_today_cnt.get(cur_day, 0) + 1

            elif allow_s and (s_abs_pval or s_abs_pvah or s_break_dn):
                entry = opens[t]
                sl = max(highs[t - 1] * 1.004, entry * 1.010)
                dist = (sl - entry) / entry
                if 0.004 <= dist <= 0.06:
                    notional = min(risk_usd / dist, account_usd * leverage)
                    r_dist = sl - entry
                    if ppoc <= entry - r_dist * 1.1:
                        tp1, tp1_lbl = ppoc, "TP1 (pPOC)"
                    else:
                        tp1, tp1_lbl = entry - r_dist * 1.5, "TP1 (1.5R)"
                    tp2 = min(tp1 - r_dist * 1.2, entry - r_dist * 3.0)
                    setup_name = "Breakdown (pLow + Long Liq)" if s_break_dn else ("Απόρριψη pVAL (Bearish 02-06)" if s_abs_pval else "Απόρριψη pVAH (Balanced)")
                    events.append({"time": cur_ts.tz_localize(None), "px": entry, "type": "SHORT", "label": "🔴 SHORT"})
                    pos = {"side": "SHORT", "entry": entry, "sl": sl, "tp1": tp1, "tp1_lbl": tp1_lbl, "tp2": tp2, "notional": notional, "rem": 1.0, "tp1_hit": False, "pnl": -(notional * fee_r), "row": {"Ώρα (Ελλάδα)": cur_ts.strftime("%Y-%m-%d %H:%M"), "Κατεύθυνση": "🔴 SHORT", "02-06 Τάση": b_day["bias"], "Είσοδος": fmt_px(entry), "SL": fmt_px(sl), "TP1 / TP2": f"{fmt_px(tp1)} ({tp1_lbl}) / {fmt_px(tp2)}", "Θέση ($)": fmt_usd(notional), "Setup (Γιατί)": f"{setup_name} • Vol {vols[t-1]/vma20[t-1]:.1f}x"}}
                    in_pos = True
                    trades_today_cnt[cur_day] = trades_today_cnt.get(cur_day, 0) + 1

        peak_eq = max(peak_eq, equity)
        max_dd = max(max_dd, ((peak_eq - equity) / peak_eq * 100.0) if peak_eq > 0 else 0.0)

    if in_pos and pos is not None:
        last_c = closes[-1]
        raw_p = ((last_c - pos["entry"]) / pos["entry"]) if pos["side"] == "LONG" else ((pos["entry"] - last_c) / pos["entry"])
        pos["pnl"] += pos["rem"] * pos["notional"] * (raw_p - fee_r)
        trades.append({**pos["row"], "Έξοδος (Ελλάδα)": times_ath[-1].strftime("%Y-%m-%d %H:%M"), "Τιμή Εξόδου": fmt_px(last_c), "Δούλεψε;": "📌 OPEN (MTM)", "PnL ($)": round(pos["pnl"], 2)})

    vp_target = vp_by_day.get(target_date) or (list(vp_by_day.values())[-1] if vp_by_day else {})
    bias_target = bias_by_day.get(target_date) or (list(bias_by_day.values())[-1] if bias_by_day else {})
    return {"trades": trades, "events": events, "vp_lines": vp_target, "bias_target": bias_target, "metrics": compute_backtest_metrics(trades, account_usd, max_dd)}




def plot_memecoin_backtest_chart(df_hist: pd.DataFrame, tk: dict, res: dict, chart_key: str, entry_fib_lbl: str = "0.786"):
    if df_hist is None or df_hist.empty or tk.get("price_usd", 0) <= 0:
        st.info("Δεν υπάρχουν αρκετά ιστορικά κεριά για γράφημα.")
        return
    supply_est = float(tk["market_cap"]) / float(tk["price_usd"])
    df_p = df_hist.sort_values("time").copy()
    for c in ("open", "high", "low", "close"):
        df_p[c] = df_p[c] * supply_est

    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.58, 0.18, 0.24])
    fig.add_trace(
        go.Candlestick(x=df_p["time"], open=df_p["open"], high=df_p["high"], low=df_p["low"], close=df_p["close"], name="Market Cap ($)"),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(x=df_p["time"], y=df_p["volume"], name="Volume ($)", marker_color="#388bfd", opacity=0.55),
        row=2, col=1,
    )

    snap = res["trades"][-1].get("_fibs_mc") if res.get("trades") else res.get("era_snapshot", {}).get("fibs_mc")
    if snap:
        fk = "fib_618" if "0.618" in entry_fib_lbl else ("fib_886" if "0.886" in entry_fib_lbl else "fib_786")
        for lbl, k, col, dsh in [
            ("ATH", "ath", "#f0883e", "dot"),
            (f"BUY Fib {entry_fib_lbl}", fk, "#00e676", "solid"),
            ("SL (<0.95)", "sl_below_95", "#f85149", "dash"),
            ("TP2 (Fib 1.618)", "ext_1618", "#d2a8ff", "dash"),
        ]:
            if k in snap and snap[k] > 0:
                fig.add_hline(y=snap[k], line_color=col, line_dash=dsh, annotation_text=f"{lbl}: {fmt_usd(snap[k])}", annotation_position="top right", row=1, col=1)

    ev_df = pd.DataFrame(res.get("events", []))
    if not ev_df.empty:
        for t_ev, sym, col, name in [
            ("ENTRY", "triangle-up", "#00e676", "🎯 BUY SIGNAL"),
            ("TP", "star", "#ffd700", "💰 TAKE PROFIT"),
            ("MOON", "diamond", "#d2a8ff", "💎 MOONBAG"),
            ("SL", "x", "#f85149", "🛑 STOP LOSS"),
        ]:
            sub = ev_df[ev_df["type"] == t_ev]
            if not sub.empty:
                fig.add_trace(
                    go.Scatter(x=sub["time"], y=sub["mc"], mode="markers+text", text=sub["label"], textposition="top center", marker=dict(symbol=sym, size=14, color=col), name=name),
                    row=1, col=1,
                )

    eq_df = res.get("equity_curve", pd.DataFrame())
    if not eq_df.empty:
        fig.add_trace(
            go.Scatter(x=eq_df["time"], y=eq_df["equity_usd"], mode="lines", name="Equity ($)", line=dict(color="#3fb950", width=2.2)),
            row=3, col=1,
        )

    fig.update_layout(
        template="plotly_dark", height=620, xaxis_rangeslider_visible=False,
        margin=dict(l=10, r=10, t=35, b=10),
        title=f"📈 {tk['chain_badge']} {tk['symbol']} — Chart, Σήματα Tyrelle (Fib {entry_fib_lbl} → 2x → 1.618) & Equity",
    )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)


def render_copy_ca_bar(tk: dict):
    st.markdown(f"**📋 1-Click Copy CA — {tk['chain_badge']} `{tk['symbol']}` ({tk['name']}) • {tk.get('launchpad_tag', '')}:**")
    c1, c2, c3, c4 = st.columns([3.2, 0.9, 0.9, 0.9])
    with c1:
        st.code(tk["ca"], language=None)
    with c2:
        st.link_button("🟢 GMGN", tk["gmgn_url"], use_container_width=True)
    with c3:
        st.link_button("🔵 Nansen", tk["nansen_url"], use_container_width=True)
    with c4:
        st.link_button("📊 DexScr", tk["dexscreener_url"], use_container_width=True)


def render_plain_greek_memecoin_order(
    tk: dict,
    plan: dict,
    btn_key: str,
    fibs_mc: dict | None = None,
    portfolio_usd: float = 5000.0,
    risk_usd: float = 100.0,
    native_px: dict | None = None,
    oflow: dict | None = None,
    is_buy_now: bool = False,
):
    """
    Interactive Trade Execution & Live Profit Calculator:
    - Lets the user type ANY custom Entry MC ($) or SOL amount at any time!
    - Defaults to Current MC when `is_buy_now=True` ("BUY ΤΩΡΑ"), or Fib 0.786 when waiting for Limit.
    - Immediately calculates SL MC, TP1 (2x), TP2 (1.618), TP3 (2.618), SOL size, and exact profit in `$` & `SOL`!
    """
    if not plan:
        return

    npx = native_px or {"SOL": 180.0, "BNB": 650.0, "ETH": 3200.0}
    nat_sym = tk.get("nat_sym", "SOL")
    cur_mc = float(tk.get("market_cap") or 0.0)

    # Interactive Controls so user can test any Entry MC & any SOL size on the spot!
    if fibs_mc and cur_mc > 0:
        st.markdown(f"#### 🧮 Διαδραστικός Υπολογιστής Εντολής & Κέρδους — `{tk['symbol']}` (Τρέχον MC: **{fmt_usd(cur_mc)}**)")
        ic1, ic2, ic3, ic4 = st.columns([1.2, 1.2, 1.1, 1.1])
        with ic1:
            default_preset = "🟢 BUY ΤΩΡΑ (Τρέχον MC)" if is_buy_now else "🟡 Fib 0.786 (Limit)"
            preset_options = ["🟢 BUY ΤΩΡΑ (Τρέχον MC)", "🟡 Fib 0.618 (Πάνω όριο Ζώνης)", "🟡 Fib 0.786 (Limit)", "🟠 Fib 0.886 (Deep)", "✏️ Custom Entry MC"]
            ent_preset = st.selectbox("Επιλογή Εισόδου", preset_options, index=preset_options.index(default_preset), key=f"ep_{btn_key}")
        with ic2:
            if ent_preset == "🟢 BUY ΤΩΡΑ (Τρέχον MC)":
                def_mc = cur_mc
            elif "0.618" in ent_preset:
                def_mc = float(fibs_mc.get("fib_618", cur_mc))
            elif "0.886" in ent_preset:
                def_mc = float(fibs_mc.get("fib_886", cur_mc))
            elif "0.786" in ent_preset:
                def_mc = float(fibs_mc.get("fib_786", cur_mc))
            else:
                def_mc = cur_mc
            user_entry_mc = st.number_input("📥 Entry MC ($ — άλλαξέ το)", min_value=1_000.0, value=float(round(def_mc, 2)), step=max(500.0, round(def_mc * 0.05, -2)), key=f"emc_{btn_key}")
        with ic3:
            sl_opt = st.selectbox("🛑 Stop-Loss", ["Κάτω από Fib 0.95 (~54% βάσει MC)", "Κάτω από Fib 0.886", "Tight 20%", "Wide 35%", "Χωρίς SL"], key=f"slc_{btn_key}")
        with ic4:
            auto_sol = round(plan.get("pos_native", 1.0), 2)
            user_sol = st.number_input(f"🪙 Ποσό ({nat_sym} — 0 = Auto Risk)", min_value=0.0, value=0.0, step=0.25, help=f"Άφησέ το 0 για αυτόματο υπολογισμό βάσει ρίσκου ({auto_sol:.2f} {nat_sym}), ή βάλε όσα {nat_sym} θες.", key=f"sol_{btn_key}")

        plan = build_memecoin_order_plan(
            tk, fibs_mc, portfolio_usd, risk_usd, npx,
            entry_choice=ent_preset, sl_choice=sl_opt, oflow=oflow,
            custom_entry_mc=user_entry_mc, custom_pos_native=user_sol,
        )

    # Top KPI Metrics: Entry, Stop-Loss, SOL Investment, Total Profit in $ & SOL
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("📥 Entry MC", fmt_usd(plan["entry_mc"]), f"Ζώνη: {fmt_usd(plan['zone_low_mc'])}–{fmt_usd(plan['zone_high_mc'])}")
    m2.metric("🛑 Stop-Loss MC", "ΧΩΡΙΣ SL" if plan["no_sl"] else fmt_usd(plan["sl_mc"]), f"-{plan['stop_pct']:.1f}% (Risk: {plan['actual_risk_nat']:.2f} {nat_sym})")
    m3.metric(f"🪙 Βάζεις ({nat_sym} / $)", f"{plan['pos_native']:.2f} {nat_sym}", fmt_usd(plan["pos_usd"]))
    m4.metric("⚡ TP1 (2x — 50%)", fmt_usd(plan["tp1_mc"]), f"+{plan['tp1_profit_nat']:.2f} {nat_sym} (+{fmt_usd(plan['tp1_profit_usd'])})")
    m5.metric("🏆 Σύνολο Κέρδους (TP1–3)", f"+{plan['total_profit_nat']:.2f} {nat_sym}", f"+{fmt_usd(plan['total_profit_usd'])} (+{plan['total_roi_pct']:.0f}%)")

    # Detailed Targets & Profit Breakdown Table
    df_targets = pd.DataFrame([
        {
            "Στόχος": "⚡ TP1 (Γρήγορο 2x — Βγάζεις αρχικό)",
            "Πουλάς": "50%",
            "Target MC ($)": fmt_usd(plan["tp1_mc"]),
            "Πολλαπλασιαστής": f"{plan['tp1_mult']:.1f}x",
            f"Κέρδος ({nat_sym})": f"+{plan['tp1_profit_nat']:.2f} {nat_sym}",
            "Κέρδος ($)": f"+{fmt_usd(plan['tp1_profit_usd'])}",
        },
        {
            "Στόχος": "🚀 TP2 (Fib 1.618 — Κύριο +EV Tyrelle)",
            "Πουλάς": "25%",
            "Target MC ($)": fmt_usd(plan["tp2_mc"]),
            "Πολλαπλασιαστής": f"{plan['tp2_mult']:.1f}x",
            f"Κέρδος ({nat_sym})": f"+{plan['tp2_profit_nat']:.2f} {nat_sym}",
            "Κέρδος ($)": f"+{fmt_usd(plan['tp2_profit_usd'])}",
        },
        {
            "Στόχος": "💎 TP3 / Moonbag (Fib 2.618 Runner)",
            "Πουλάς": "25% (Dynamic)",
            "Target MC ($)": fmt_usd(plan["tp3_mc"]),
            "Πολλαπλασιαστής": f"{plan['tp3_mult']:.1f}x",
            f"Κέρδος ({nat_sym})": f"+{plan['tp3_profit_nat']:.2f} {nat_sym}",
            "Κέρδος ($)": f"+{fmt_usd(plan['tp3_profit_usd'])}",
        },
        {
            "Στόχος": "🏆 ΣΥΝΟΛΟ (Αν πιάσει TP1 + TP2 + TP3)",
            "Πουλάς": "100%",
            "Target MC ($)": "-",
            "Πολλαπλασιαστής": f"R:R 1:{plan['rr']:.1f}",
            f"Κέρδος ({nat_sym})": f"+{plan['total_profit_nat']:.2f} {nat_sym}",
            "Κέρδος ($)": f"+{fmt_usd(plan['total_profit_usd'])}",
        },
    ])
    st.dataframe(df_targets, use_container_width=True, hide_index=True, key=f"tbl_tgt_{btn_key}")
    st.info(f"**💎 Moonbag Live Status:** {plan['moonbag_status']}")

    if st.button(f"📌 Αποθήκευση `{tk['symbol']}` στη Λίστα Εντολών", key=btn_key):
        wl = st.session_state.setdefault("watchlist_orders", {})
        wl[f"{tk['chain_short']}:{tk['ca']}"] = {
            "Chain": tk["chain_badge"],
            "Symbol": tk["symbol"],
            "Entry MC": fmt_usd(plan["entry_mc"]),
            "SL MC": "ΧΩΡΙΣ SL" if plan["no_sl"] else f"{fmt_usd(plan['sl_mc'])} (-{plan['stop_pct']:.0f}%)",
            f"Size ({nat_sym})": f"{plan['pos_native']:.2f} {nat_sym} ({fmt_usd(plan['pos_usd'])})",
            "TP1 (2x)": fmt_usd(plan["tp1_mc"]),
            "TP2 (1.618)": fmt_usd(plan["tp2_mc"]),
            "TP3 (2.618)": fmt_usd(plan["tp3_mc"]),
            "Σύνολο Κέρδος": f"+{plan['total_profit_nat']:.2f} {nat_sym} (+{fmt_usd(plan['total_profit_usd'])})",
            "GMGN": tk["gmgn_url"],
            "CA": tk["ca"],
        }
        st.success(f"✅ Αποθηκεύτηκε το `{tk['symbol']}` στο Tab 5 (Watchlist Queue)!")


# ==============================================================================
# SIDEBAR
# ==============================================================================
native_px = get_native_prices_usd()
with st.sidebar:
    st.title("💎 TYRELLE 1000x")
    st.caption(f"SOL ≈ ${native_px['SOL']:.0f} • BNB ≈ ${native_px['BNB']:.0f}")
    selected_chains = st.multiselect("Ενεργά Chains", list(CHAINS.keys()), default=["Solana"], key="sf_chains") or ["Solana"]
    selected_chains_tuple = tuple(selected_chains)

    st.divider()
    st.subheader("💼 Λογαριασμός & Ρίσκο")
    acct_p = st.selectbox("Λογαριασμός", ["$1,000", "$2,500", "$5,000", "$10,000", "$25,000", "Custom"], index=2, key="sb_ap")
    portfolio_usd = st.number_input("Κεφάλαιο ($)", 100.0, 1_000_000.0, 5000.0, 250.0, key="sf_p") if acct_p == "Custom" else float(acct_p.replace("$", "").replace(",", ""))
    risk_pct_global = st.slider("Ρίσκο ανά Trade (%)", 0.5, 10.0, 2.0, 0.5, key="sf_rp")
    risk_per_trade_usd = portfolio_usd * (risk_pct_global / 100.0)
    st.caption(f"Κεφάλαιο: **${portfolio_usd:,.0f}** • Max Ρίσκο: **${risk_per_trade_usd:,.0f}**")

    st.divider()
    blacklist_raw = st.text_input("🚫 Blacklist Tickers", value="CLAUDIA, CLAUDE", key="sf_bl")
    blacklist_tuple = tuple(sorted({x.strip().upper() for x in blacklist_raw.split(",") if x.strip()}))
    ignore_mev = st.checkbox("Φιλτράρισμα MEV Wicks", value=True, key="sf_mev")
    limit_per_chain = st.slider("Tokens / Chain (Γρήγορο = 8)", 4, 12, 8, key="sf_lim")

st.title("💎 TYRELLE CLONE • NEWS NARRATIVE • LIQUIDATE.FUN TERMINAL")
t1, t_live, t2, t3, t4, t5, t6 = st.tabs([
    "🎬 1. Tyrelle $60K (Μόνο Active / Κοντά σε Εντολή)",
    "📡 2. Live Scanner (Fresh + Wave 2)",
    "💎 3. Early Hunter (RugCheck Diamonds)",
    "📰 4. News & Narrative Hunter",
    "🔬 5. Inspector & Watchlist",
    "🧪 6. 1000x Backtest",
    "🔥 7. Liquidate.fun + Aggr.trade (pVAH/pVAL)",
])

# ==============================================================================
# TAB 1: 100% ISOLATED TYRELLE $60K VIDEO STRATEGY + MOST PROFITABLE GUIDE + FULL DATE BACKTEST
# ==============================================================================
with t1:
    st.subheader("🎬 Tyrelle $60K in 39 Days — Αποκλειστικό Tab (Live Active Σήματα + Πλήρες Backtest με Ημερομηνίες & Charts)")

    # Explicit Tyrelle Profitability Breakdown (directly from the video!)
    st.markdown(
        """
        <div class="cmd-info">
        <b>🏆 Ποιο είναι το ΠΙΟ ΚΕΡΔΟΦΟΡΟ setup κατά τον Tyrelle (από το βίντεο):</b><br>
        • <b>#1 ΠΙΟ ΚΕΡΔΟΦΟΡΟ (Μεγαλύτερο +EV & Μεγάλα X):</b> <b>🔥 Trending 5-Day Meta</b> (≤5d, MC ≥$100K, ≥10 SOL fees) σε <b>👑 Alpha Runners</b> ($5M–$40M+ ATH) με είσοδο <b>Fib 0.786 / 0.886</b> και <b>TP στο Fib 1.618</b> (εκεί έβγαλε τα $20K+ trades όπως World Cup, War, SPX, Useless).<br>
        • <b>#2 ΠΙΟ ΑΣΦΑΛΕΣ (για καθημερινό trading χωρίς rugs):</b> <b>💎 Migrated Only</b> (MC ≥$40K, ≥5 SOL fees, Pump.fun Only στο Solana) με είσοδο στο dip <b>0.618–0.786</b>.<br>
        • <b>#3 ΠΙΟ ΡΙΨΟΚΙΝΔΥΝΟ:</b> <b>🥚 Almost Bonded / New Pairs</b> & <b>⚡ Beta Plays</b> (μόνο γρήγορο μπες-βγες, ποτέ hold για πάντα).
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- SECTION A: LIVE ACTIVE / CLOSE-TO-LIMIT SCANNER ---
    st.markdown("### 📡 Μέρος Α: Live Tyrelle Scanner (Μόνο ΑΓΟΡΑ ΤΩΡΑ ή Κοντά σε Limit)")
    tc1, tc2, tc3, tc4, tc5 = st.columns([2.0, 0.9, 0.9, 1.0, 1.1])
    with tc1:
        tyr_filter = st.selectbox(
            "Φίλτρο Tyrelle",
            [
                "🏆 🔥 Trending 5-Day Meta [ΠΙΟ ΚΕΡΔΟΦΟΡΟ] (≤5d, MC ≥$100K, ≥10 SOL)",
                "🛡️ 💎 Migrated Only [ΠΙΟ ΑΣΦΑΛΕΣ] (MC ≥$40K, ≥5 SOL, ≥2 Sells)",
                "⚡ Trending 5m Momentum (Vol 5m ≥$9K, MC ≥$100K)",
                "🥚 Almost Bonded / Ultra-Fresh [ΥΨΗΛΟ ΡΙΣΚΟ] (MC ≥$8K, ≥2 Sells)",
            ],
            key="tyr_flt",
        )
    with tc2:
        tyr_pump_only = st.checkbox("💊 Pump.fun Only", value=True, help="Anti-Vampire κανόνας Tyrelle (SOL).", key="tyr_po")
    with tc3:
        tyr_ent_fib = st.selectbox("Fib Είσοδος", ["Fib 0.786 (Limit)", "Fib 0.618 (Limit)", "Fib 0.886 (Deep)"], key="tyr_fib")
    with tc4:
        tyr_max_dist = st.slider("Max Απόσταση %", 10, 60, 35, step=5, key="tyr_mdist")
    with tc5:
        st.write("")
        run_tyr = st.button("🎬 Σάρωση Active / Κοντά", type="primary", use_container_width=True, key="b_tyr")

    if run_tyr:
        st.session_state.pop("tyr_df", None)
        with st.spinner("Φιλτράρω ΜΟΝΟ τα σήματα που αγοράζεις ΤΩΡΑ ή είναι κοντά για Limit Order..."):
            if "Migrated" in tyr_filter:
                pool_cands = fetch_early_migrated_tokens(selected_chains_tuple, max(limit_per_chain, 10), max_age_hours=72.0, min_mc_usd=40_000.0, pump_only_sol=tyr_pump_only, blacklist=blacklist_tuple)
            elif "Almost Bonded" in tyr_filter:
                pool_cands = fetch_early_migrated_tokens(selected_chains_tuple, max(limit_per_chain, 10), max_age_hours=4.0, min_mc_usd=8_000.0, pump_only_sol=tyr_pump_only, blacklist=blacklist_tuple)
            else:
                raw_tr = fetch_tyrelle_trending_candidates(selected_chains_tuple, max(limit_per_chain, 10), blacklist_tuple)
                pool_cands = []
                for t in raw_tr:
                    if tyr_pump_only and t["chain"] == "Solana" and not t["is_pumpfun"]:
                        continue
                    if "5-Day Meta" in tyr_filter:
                        if t["age_days"] <= 5.5 and t["market_cap"] >= 100_000 and t["est_fees_native"] >= 5.0:
                            pool_cands.append(t)
                    else:
                        if t["vol_5m"] >= 9_000 and t["market_cap"] >= 100_000:
                            pool_cands.append(t)
                if not pool_cands:
                    pool_cands = [t for t in raw_tr if t["age_days"] <= 14.0 and t["market_cap"] >= 40_000 and (not tyr_pump_only or t["chain"] != "Solana" or t["is_pumpfun"])][:12]

            pool_cands = classify_alpha_vs_beta(pool_cands[:12])
            t_rows, t_store = [], {}
            for t in pool_cands:
                dfc = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "minute", 15, 250) if t["age_days"] <= 2.5 else fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "hour", 4, 150)
                wy = analyze_candles_and_wyckoff(dfc, t["market_cap"], t["price_usd"], ignore_mev)
                ap = score_apex_setup(wy["ath_mc"], t["market_cap"], wy["drawdown_pct"], wy["vol_compression_ratio"], t["liquidity_usd"], t["age_days"], t["vol_5m"], t["est_fees_native"], wy["of_absorbed"])
                pl = build_memecoin_order_plan(t, wy["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px, tyr_ent_fib, "Κάτω από Fib 0.95 (~54% βάσει MC)")
                act = classify_tyrelle_actionability(t, dfc, wy, pl, max_above_limit_pct=float(tyr_max_dist))
                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                t_store[key] = {"tk": t, "wy": wy, "pl": pl, "act": act}
                t_rows.append({
                    "Coin": key, "Ενέργεια Τώρα": act["status"], "Alpha / Beta": t.get("role_badge", ""),
                    "Score": ap["total_score"], "MC Τώρα": fmt_usd(t["market_cap"]),
                    "Buy Zone (0.618–0.786)": f"{fmt_usd(pl.get('zone_low_mc'))} – {fmt_usd(pl.get('zone_high_mc'))}",
                    "SL (<0.95 MC)": f"{fmt_usd(pl.get('sl_mc'))} (-{pl.get('stop_pct', 0):.0f}%)",
                    "TP1 (2x MC)": fmt_usd(pl.get("tp1_mc")), "TP2 (1.618 MC)": fmt_usd(pl.get("tp2_mc")),
                    "Fees": f"{t['est_fees_native']:.1f} {t['nat_sym']}",
                    "Age": f"{t['age_hours']:.0f}h" if t["age_days"] < 2 else f"{t['age_days']:.1f}d",
                    "GMGN": t["gmgn_url"], "_act": act["actionable"], "_dist": abs(act["dist_pct"]),
                })
            st.session_state["tyr_df"] = pd.DataFrame(t_rows)
            st.session_state["tyr_store"] = t_store
            st.session_state["tyr_n"] = st.session_state.get("tyr_n", 0) + 1

    tyr_df = st.session_state.get("tyr_df", pd.DataFrame())
    tyr_store = st.session_state.get("tyr_store", {})
    tyr_n = st.session_state.get("tyr_n", 0)
    if not tyr_df.empty:
        n_act = int(tyr_df["_act"].sum())
        n_sk = int((~tyr_df["_act"]).sum())
        only_act = st.checkbox(f"🎯 Μόνο ΑΓΟΡΑ ΤΩΡΑ / Κοντά σε Limit ({n_act} ενεργά • κρύφτηκαν {n_sk} που έγιναν ήδη ή έσπασαν)", value=True, key=f"tyr_oa_{tyr_n}")
        v_tyr = tyr_df[tyr_df["_act"]].copy() if only_act else tyr_df.copy()
        v_tyr = v_tyr.sort_values(by=["_act", "_dist", "Score"], ascending=[False, True, False]).reset_index(drop=True)
        if not v_tyr.empty:
            st.dataframe(v_tyr.drop(columns=["_act", "_dist"]), use_container_width=True, hide_index=True, key=f"tbl_tyr_{tyr_n}", column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d"), "GMGN": st.column_config.LinkColumn("GMGN", display_text="GMGN")})
            ch_tyr = st.selectbox("🎬 Επίλεξε Active Coin για Εντολή (MC Στόχοι) & 1-Click Copy CA:", v_tyr["Coin"].tolist(), key=f"sel_tyr_{tyr_n}")
            if ch_tyr in tyr_store:
                it = tyr_store[ch_tyr]
                render_copy_ca_bar(it["tk"])
                of_tyr = analyze_order_flow(fetch_pool_trades_geckoterminal(it["tk"]["gecko_network"], it["tk"]["pair_address"]))
                is_bn = it["act"].get("is_buy_now", False)
                pl_tyr = build_memecoin_order_plan(it["tk"], it["wy"]["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px, "🟢 BUY ΤΩΡΑ (Τρέχον MC)" if is_bn else tyr_ent_fib, "Κάτω από Fib 0.95 (~54% βάσει MC)", of_tyr)
                render_plain_greek_memecoin_order(it["tk"], pl_tyr, btn_key=f"wl_tyr_{tyr_n}_{ch_tyr}", fibs_mc=it["wy"]["fibs_mc"], portfolio_usd=portfolio_usd, risk_usd=risk_per_trade_usd, native_px=native_px, oflow=of_tyr, is_buy_now=is_bn)
        else:
            st.warning(f"Κανένα από τα {len(tyr_df)} coins δεν είναι στη ζώνη αγοράς/Limit τώρα. Ξετσέκαρε το κουτάκι πάνω για να τα δεις όλα.")

    # --- SECTION B: FULL TYRELLE DATE-RANGE BACKTEST (ACTIVATED VS NOT ACTIVATED + PEAK + CHARTS!) ---
    st.divider()
    st.markdown("### 🧪 Μέρος Β: Tyrelle Backtest με Ημερομηνίες — Ποια Ενεργοποιήθηκαν, Ποια Όχι, Πόσο Πήγαν & Τα Charts τους")
    tb1, tb2, tb3, tb4, tb5 = st.columns([1.1, 1.1, 1.0, 1.0, 1.2])
    with tb1:
        t1_bt_from = st.date_input("📅 Από Ημερομηνία", value=datetime.date(2024, 1, 1), min_value=datetime.date(2022, 1, 1), max_value=datetime.date.today(), key="t1_bt_from")
    with tb2:
        t1_bt_to = st.date_input("📅 Έως Ημερομηνία", value=datetime.date.today(), min_value=datetime.date(2022, 1, 1), max_value=datetime.date.today(), key="t1_bt_to")
    with tb3:
        t1_bt_tf = st.selectbox("Timeframe", ["1d (Πλήρες Ιστορικό)", "4h (~150 μέρες)", "1h (~40 μέρες)"], key="t1_bt_tf")
    with tb4:
        t1_bt_fib = st.selectbox("Fib Trigger", ["0.786 (Tyrelle #1)", "0.618 (Shallow)", "0.886 (Deep)"], key="t1_bt_fib")
    with tb5:
        t1_bt_sl = st.selectbox("Stop-Loss", ["Κάτω από Fib 0.95 (~54%)", "Χωρίς SL"], key="t1_bt_sl")

    tb_c1, tb_c2, tb_c3 = st.columns([1.3, 1.7, 1.0])
    with tb_c1:
        t1_bt_src = st.selectbox("Coins για Backtest", ["🏆 Tyrelle Swipe File + Trending (Solana/Chains)", "📡 Μόνο Τρέχοντα Trending Pools", "🏆 Μόνο $100M–$1B Swipe File Legends"], key="t1_bt_src")
    with tb_c2:
        t1_bt_extra = st.text_input("➕ Πρόσθεσε δικά σου Tickers / CAs (με κόμμα)", placeholder="π.χ. WIF, SPX, USELESS, BONK", key="t1_bt_ext")
    with tb_c3:
        st.write("")
        run_t1_bt = st.button("🚀 Τρέξε Tyrelle Backtest", type="primary", use_container_width=True, key="b_t1_bt")

    if run_t1_bt:
        with st.spinner(f"Τρέχω Zero Look-Ahead Tyrelle Backtest ({t1_bt_from} – {t1_bt_to})..."):
            bt_toks, seen_bt = [], set()
            if "Swipe File" in t1_bt_src:
                for tk in fetch_historic_billion_runners(selected_chains_tuple):
                    k = (tk["chain"], tk["ca"].lower())
                    if k not in seen_bt:
                        bt_toks.append(tk)
                        seen_bt.add(k)
            if "Trending" in t1_bt_src:
                for tk in fetch_tyrelle_trending_candidates(selected_chains_tuple, 6, blacklist_tuple):
                    k = (tk["chain"], tk["ca"].lower())
                    if k not in seen_bt:
                        bt_toks.append(tk)
                        seen_bt.add(k)
            if t1_bt_extra.strip():
                for qx in [x.strip() for x in t1_bt_extra.split(",") if x.strip()]:
                    found_x = search_multi_chain_token(qx, selected_chains)
                    if found_x:
                        tk0 = found_x[0]
                        k = (tk0["chain"], tk0["ca"].lower())
                        if k not in seen_bt:
                            bt_toks.insert(0, tk0)
                            seen_bt.add(k)

            u_bt, a_bt, l_bt, d22_bt = {"1d (Πλήρες Ιστορικό)": ("day", 1, 1000, True), "4h (~150 μέρες)": ("hour", 4, 1000, False), "1h (~40 μέρες)": ("hour", 1, 1000, False)}[t1_bt_tf]
            fib_clean = t1_bt_fib.split(" ")[0]
            bt_rows, bt_store, all_bt_trades = [], {}, []
            prog_bt = st.progress(0)
            for idx_b, tk in enumerate(bt_toks):
                df_h = fetch_ohlcv_geckoterminal(tk["gecko_network"], tk["pair_address"], u_bt, a_bt, l_bt, deep_history_2022=d22_bt)
                r_b = run_memecoin_backtest_zero_lookahead(
                    df_h, tk["symbol"], tk["market_cap"], tk["price_usd"],
                    portfolio_usd, risk_per_trade_usd, sl_mode=t1_bt_sl,
                    min_ath_mc=100_000.0, ignore_mev_wicks=ignore_mev,
                    start_date=t1_bt_from, end_date=t1_bt_to, entry_fib=fib_clean,
                )
                key = f"{tk['chain_badge']} {tk['symbol']} ({tk['ca'][:6]}…)"
                bt_store[key] = {"tk": tk, "df": df_h, "res": r_b, "fib_lbl": fib_clean}
                triggered = len(r_b["trades"]) > 0
                if triggered:
                    all_bt_trades.extend(r_b["trades"])
                    best_tr = max(r_b["trades"], key=lambda x: x["Max Mult"])
                    status_str = f"✅ ΕΝΕΡΓΟΠΟΙΗΘΗΚΕ ({len(r_b['trades'])} trade)"
                    entry_str = fmt_usd(best_tr["Entry MC ($)"])
                    peak_str = f"{fmt_usd(best_tr['Peak MC ($)'])} ({best_tr['Max Mult']:.1f}x)"
                    pnl_val = round(r_b["metrics"]["net_pnl_usd"], 2)
                    out_str = best_tr["Outcome"]
                elif r_b["era_snapshot"].get("existed"):
                    status_str = "⏳ ΔΕΝ ΕΝΕΡΓΟΠΟΙΗΘΗΚΕ"
                    entry_str = "-"
                    peak_str = "-"
                    pnl_val = 0.0
                    out_str = "-"
                else:
                    status_str = "❌ Δεν υπήρχε τότε"
                    entry_str = "-"
                    peak_str = "-"
                    pnl_val = 0.0
                    out_str = "-"

                bt_rows.append({
                    "Coin": key,
                    "Ενεργοποιήθηκε;": status_str,
                    "Entry MC": entry_str,
                    "Πόσο Πήγε (Peak)": peak_str,
                    "Net PnL ($)": pnl_val,
                    "Αποτέλεσμα": out_str,
                    "Λόγος / Κατάσταση": r_b["era_snapshot"].get("reason", ""),
                    "_trig": triggered,
                })
                prog_bt.progress((idx_b + 1) / max(1, len(bt_toks)))
            prog_bt.empty()
            st.session_state["t1_bt_df"] = pd.DataFrame(bt_rows)
            st.session_state["t1_bt_store"] = bt_store
            st.session_state["t1_bt_trades"] = all_bt_trades
            st.session_state["t1_bt_n"] = st.session_state.get("t1_bt_n", 0) + 1

    t1_bt_df = st.session_state.get("t1_bt_df", pd.DataFrame())
    t1_bt_store = st.session_state.get("t1_bt_store", {})
    t1_bt_trades = st.session_state.get("t1_bt_trades", [])
    t1_bt_n = st.session_state.get("t1_bt_n", 0)

    if not t1_bt_df.empty:
        n_trig = int(t1_bt_df["_trig"].sum())
        n_not = len(t1_bt_df) - n_trig
        bm_t1 = compute_backtest_metrics(t1_bt_trades, portfolio_usd, 0.0)
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Σύνολο Coins", len(t1_bt_df))
        k2.metric("✅ Ενεργοποιήθηκαν", n_trig, f"⏳ Όχι: {n_not}")
        k3.metric("Win Rate", f"{bm_t1['win_rate']:.1f}%", f"{bm_t1['wins']}W / {bm_t1['losses']}L")
        k4.metric("Συνολικό Net PnL", f"{bm_t1['net_pnl_usd']:+.2f}$", f"{bm_t1['net_roi_pct']:+.1f}%")
        k5.metric("Profit Factor", f"{bm_t1['profit_factor']:.2f}")

        bt_view_mode = st.radio("Προβολή Πίνακα:", ["Όλα (Ενεργοποιημένα + Όχι)", "✅ Μόνο όσα Ενεργοποιήθηκαν", "⏳ Μόνο όσα ΔΕΝ Ενεργοποιήθηκαν"], horizontal=True, key=f"t1_bt_vm_{t1_bt_n}")
        v_bt = t1_bt_df.copy()
        if bt_view_mode.startswith("✅"):
            v_bt = v_bt[v_bt["_trig"]]
        elif bt_view_mode.startswith("⏳"):
            v_bt = v_bt[~v_bt["_trig"]]
        v_bt = v_bt.sort_values(by=["_trig", "Net PnL ($)"], ascending=[False, False]).reset_index(drop=True)

        if not v_bt.empty:
            st.dataframe(v_bt.drop(columns=["_trig"]), use_container_width=True, hide_index=True, key=f"tbl_t1bt_{t1_bt_n}_{bt_view_mode}")
            ch_bt = st.selectbox("📈 Επίλεξε Coin για να δεις το Πλήρες Chart (MC + Fibs + Σήματα + Equity) & Trades:", v_bt["Coin"].tolist(), key=f"sel_t1bt_{t1_bt_n}_{bt_view_mode}")
            if ch_bt in t1_bt_store:
                it_b = t1_bt_store[ch_bt]
                render_copy_ca_bar(it_b["tk"])
                plot_memecoin_backtest_chart(it_b["df"], it_b["tk"], it_b["res"], chart_key=f"plt_t1bt_{t1_bt_n}_{ch_bt}", entry_fib_lbl=it_b["fib_lbl"])
                if it_b["res"]["trades"]:
                    t_log = pd.DataFrame(it_b["res"]["trades"]).drop(columns=["_fibs_mc"], errors="ignore")
                    for col in ["Entry MC ($)", "SL MC ($)", "Peak MC ($)", "Exit MC ($)"]:
                        if col in t_log.columns:
                            t_log[col] = t_log[col].apply(lambda v: "ΧΩΡΙΣ SL" if (col == "SL MC ($)" and v == 0) else fmt_usd(v))
                    st.dataframe(t_log, use_container_width=True, hide_index=True, key=f"log_t1bt_{t1_bt_n}_{ch_bt}")
                else:
                    st.info(f"ℹ️ **Γιατί δεν ενεργοποιήθηκε:** {it_b['res']['era_snapshot'].get('reason', '')}")

# ==============================================================================
# TAB 2: OLD LIVE SCANNER RESTORED (FRESH + ACTIVE WAVE-2 MULTI-CHAIN SCANNER)
# ==============================================================================
with t_live:
    st.subheader("📡 Live Scanner — Φρέσκα Trending & Ενεργά Wave-2 Setups (Όλα τα Chains)")
    ls1, ls2, ls3, ls4 = st.columns([1.2, 1.2, 1.5, 1.2])
    with ls1:
        ls_max_age_days = st.slider("Max Ηλικία (ημέρες)", 3, 60, 30, key="ls_age")
    with ls2:
        ls_max_ath_m = st.number_input("Max ATH ($M — Κόβει δεινόσαυρους)", 5.0, 500.0, 60.0, step=10.0, key="ls_maxath")
    with ls3:
        ls_allow_old_w2 = st.checkbox("Παλιά (>Max) ΜΟΝΟ με ενεργό Wave-2 Σήμα", value=True, key="ls_w2")
    with ls4:
        st.write("")
        run_ls = st.button("🔄 Σάρωση Live Scanner", type="primary", use_container_width=True, key="b_tlive")

    if run_ls:
        st.session_state.pop("ls_df", None)
        st.session_state.pop("ls_store", None)
        with st.spinner("Σαρώνω live pools σε όλα τα επιλεγμένα chains (χωρίς απαρχαιωμένα 200M coins)..."):
            toks_ls = fetch_tyrelle_trending_candidates(selected_chains_tuple, limit_per_chain, blacklist_tuple)
            rows_ls, store_ls = [], {}
            for t in toks_ls[:14]:
                dfc = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "hour", 4, 120)
                if dfc.empty:
                    dfc = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "hour", 1, 120)
                wy = analyze_candles_and_wyckoff(dfc, t["market_cap"], t["price_usd"], ignore_mev)
                ap = score_apex_setup(wy["ath_mc"], t["market_cap"], wy["drawdown_pct"], wy["vol_compression_ratio"], t["liquidity_usd"], t["age_days"], t["vol_5m"], t["est_fees_native"], wy["of_absorbed"])
                is_fresh = (t["age_days"] <= ls_max_age_days) and (wy["ath_mc"] <= ls_max_ath_m * 1_000_000.0)
                is_w2 = ls_allow_old_w2 and ap["has_active_signal"] and (wy["ath_mc"] <= 120_000_000.0)
                if not (is_fresh or is_w2):
                    continue
                pl_ls = build_memecoin_order_plan(t, wy["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px)
                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                store_ls[key] = {"tk": t, "wy": wy, "pl": pl_ls}
                rows_ls.append({
                    "Coin": key,
                    "APEX Score": ap["total_score"],
                    "Verdict": ap["verdict"],
                    "Τύπος": "🆕 Fresh" if is_fresh else "🌊 Old Wave-2",
                    "MC Τώρα": fmt_usd(t["market_cap"]),
                    "ATH MC": fmt_usd(wy["ath_mc"]),
                    "DD %": round(wy["drawdown_pct"], 1),
                    "Buy 0.786 MC": fmt_usd(pl_ls.get("entry_mc")),
                    "SL (<0.95 MC)": f"{fmt_usd(pl_ls.get('sl_mc'))} (-{pl_ls.get('stop_pct', 0):.0f}%)",
                    "TP1 (2x MC)": fmt_usd(pl_ls.get("tp1_mc")),
                    "TP2 (1.618 MC)": fmt_usd(pl_ls.get("tp2_mc")),
                    "Age (d)": round(t["age_days"], 1),
                    "GMGN": t["gmgn_url"],
                })
            st.session_state["ls_df"] = pd.DataFrame(rows_ls)
            st.session_state["ls_store"] = store_ls
            st.session_state["ls_n"] = st.session_state.get("ls_n", 0) + 1

    ls_df = st.session_state.get("ls_df", pd.DataFrame())
    ls_store = st.session_state.get("ls_store", {})
    ls_n = st.session_state.get("ls_n", 0)
    if not ls_df.empty:
        ls_df = ls_df.sort_values("APEX Score", ascending=False).reset_index(drop=True)
        st.dataframe(ls_df, use_container_width=True, hide_index=True, key=f"tbl_ls_{ls_n}", column_config={"APEX Score": st.column_config.ProgressColumn("APEX Score", min_value=0, max_value=100, format="%d"), "DD %": st.column_config.NumberColumn("DD %", format="-%.1f%%"), "GMGN": st.column_config.LinkColumn("GMGN", display_text="GMGN")})
        ch_ls = st.selectbox("📋 Επίλεξε Coin για 1-Click Copy CA & Έτοιμη Εντολή (MC Στόχοι):", ls_df["Coin"].tolist(), key=f"sel_ls_{ls_n}")
        if ch_ls in ls_store:
            it_ls = ls_store[ch_ls]
            render_copy_ca_bar(it_ls["tk"])
            of_ls = analyze_order_flow(fetch_pool_trades_geckoterminal(it_ls["tk"]["gecko_network"], it_ls["tk"]["pair_address"]))
            act_ls = classify_tyrelle_actionability(it_ls["tk"], pd.DataFrame(), it_ls["wy"], it_ls["pl"])
            is_bn_ls = act_ls.get("is_buy_now", False)
            pl_ls_live = build_memecoin_order_plan(it_ls["tk"], it_ls["wy"]["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px, "🟢 BUY ΤΩΡΑ (Τρέχον MC)" if is_bn_ls else "Fib 0.786 (Limit)", "Κάτω από Fib 0.95 (~54% βάσει MC)", of_ls)
            render_plain_greek_memecoin_order(it_ls["tk"], pl_ls_live, btn_key=f"wl_ls_{ls_n}_{ch_ls}", fibs_mc=it_ls["wy"]["fibs_mc"], portfolio_usd=portfolio_usd, risk_usd=risk_per_trade_usd, native_px=native_px, oflow=of_ls, is_buy_now=is_bn_ls)
    else:
        st.caption("Πάτα **🔄 Σάρωση Live Scanner** για γενική σάρωση όλων των chains (φρέσκα ≤30d ή παλιά μόνο με ενεργό Wave-2 σήμα).")

# ==============================================================================
# TAB 2: EARLY HUNTER (TYRELLE MIGRATED: MC >= $40K, FEES >= 5 SOL, PUMP.FUN + RUGCHECK)
# ==============================================================================
with t2:
    st.subheader("💎 Early Hunter — Tyrelle Migrated ($40K+ MC • ≥5 SOL Fees • RugCheck Diamonds • Στόχοι MC)")
    e1, e2, e3, e4 = st.columns(4)
    with e1:
        eh_age = st.slider("Max Ηλικία (h)", 4, 96, 48, 4, key="eh_a")
        eh_pump = st.checkbox("💊 Pump.fun Only (SOL — Όχι Vampires)", value=True, key="eh_po")
    with e2:
        eh_min_mc = st.number_input("Min MC ($ — Tyrelle = $40K)", 10_000.0, 500_000.0, 40_000.0, 10_000.0, key="eh_mc")
        eh_top10 = st.slider("Max Top10 % (RugCheck)", 15, 60, 35, key="eh_t")
    with e3:
        eh_sl_choice = st.selectbox("Stop-Loss", ["Κάτω από Fib 0.95 (~54% βάσει MC)", "Κάτω από Fib 0.886", "Tight 20%", "Χωρίς SL"], key="eh_s")
    with e4:
        st.write("")
        run_eh = st.button("💎 Γρήγορη Σάρωση Διαμαντιών", type="primary", use_container_width=True, key="b_t2")

    if run_eh:
        st.session_state.pop("e_df", None)
        with st.spinner("Σαρώνω Migrated ($40K+, ≥2 sells) + RugCheck + Υπολογισμό Στόχων MC..."):
            mtoks = fetch_early_migrated_tokens(selected_chains_tuple, limit_per_chain, float(eh_age), eh_min_mc, eh_pump, blacklist_tuple)
            erows, estore = [], {}
            for t in mtoks[:10]:
                saf = fetch_token_safety(t["chain"], t["ca"])
                dfe = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "minute", 15, 250)
                if dfe.empty:
                    dfe = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], "hour", 1, 120)
                wy = analyze_candles_and_wyckoff(dfe, t["market_cap"], t["price_usd"], ignore_mev)
                ehs = score_early_migrated_setup(wy["ath_mc"], t["market_cap"], wy["drawdown_pct"], wy["vol_compression_ratio"], t["liquidity_usd"], t["age_hours"], t["buys_24h"], t["sells_24h"], t["vol_24h"], t["est_fees_native"])
                dia = evaluate_early_diamond(ehs, saf, float(eh_top10), 10.0, 45)
                pl_e = build_memecoin_order_plan(t, wy["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px, "Fib 0.786 (Limit)", eh_sl_choice)
                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                estore[key] = {"tk": t, "df": dfe, "wy": wy, "dia": dia, "pl": pl_e}
                erows.append({
                    "Coin": key, "Launchpad": t["launchpad_tag"], "Diamond": "💎 YES" if dia["is_diamond"] else "🚫 NO",
                    "Score": dia["diamond_score"], "RugCheck": dia["safety_badge"],
                    "Est. Fees": f"{t['est_fees_native']:.1f} {t['nat_sym']}",
                    "MC Τώρα": fmt_usd(t["market_cap"]), "Buy 0.786 MC": fmt_usd(pl_e.get("entry_mc")),
                    "SL <0.95 MC": f"{fmt_usd(pl_e.get('sl_mc'))} (-{pl_e.get('stop_pct', 0):.0f}%)",
                    "TP1 (2x MC)": fmt_usd(pl_e.get("tp1_mc")), "TP2 (1.618 MC)": fmt_usd(pl_e.get("tp2_mc")),
                    "Age (h)": round(t["age_hours"], 1), "_d": dia["is_diamond"],
                })
            st.session_state["e_df"] = pd.DataFrame(erows)
            st.session_state["e_store"] = estore
            st.session_state["e_n"] = st.session_state.get("e_n", 0) + 1

    edf = st.session_state.get("e_df", pd.DataFrame())
    emap = st.session_state.get("e_store", {})
    en = st.session_state.get("e_n", 0)
    if not edf.empty:
        n_d = int(edf["_d"].sum())
        only_d = st.checkbox(f"💎 Μόνο τα Διαμάντια ({n_d} πέρασαν RugCheck)", value=(n_d > 0), key=f"ef_{en}")
        vdf = edf[edf["_d"]].copy() if only_d else edf.copy()
        vdf = vdf.sort_values(["_d", "Score"], ascending=[False, False]).reset_index(drop=True)
        if not vdf.empty:
            st.dataframe(vdf.drop(columns=["_d"]), use_container_width=True, hide_index=True, key=f"tble_{en}")
            che = st.selectbox("🔎 Επίλεξε Early Coin για Πλήρη Εντολή, Σήματα Ημέρας & Copy CA:", vdf["Coin"].tolist(), key=f"sele_{en}")
            if che in emap:
                ie = emap[che]
                render_copy_ca_bar(ie["tk"])
                of_e = analyze_order_flow(fetch_pool_trades_geckoterminal(ie["tk"]["gecko_network"], ie["tk"]["pair_address"]))
                act_e = classify_tyrelle_actionability(ie["tk"], pd.DataFrame(), ie["wy"], ie["pl"])
                is_bn_e = act_e.get("is_buy_now", False)
                pl_live = build_memecoin_order_plan(ie["tk"], ie["wy"]["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px, "🟢 BUY ΤΩΡΑ (Τρέχον MC)" if is_bn_e else "Fib 0.786 (Limit)", eh_sl_choice, of_e)
                render_plain_greek_memecoin_order(ie["tk"], pl_live, btn_key=f"wl2_{en}_{che}", fibs_mc=ie["wy"]["fibs_mc"], portfolio_usd=portfolio_usd, risk_usd=risk_per_trade_usd, native_px=native_px, oflow=of_e, is_buy_now=is_bn_e)
                with st.expander("📋 RugCheck & Tyrelle Breakdown"):
                    for rl in ie["dia"]["reasons"]:
                        st.write(rl)

# ==============================================================================
# TAB 3: NEWS & KEYWORD NARRATIVE MEMECOIN HUNTER (LIVE TODAY + HISTORICAL NEWS-DAY BACKTEST!)
# ==============================================================================
with t3:
    st.subheader("📰 News & Keyword Narrative Hunter — Ειδήσεις → Narrative Memecoins (Σήμερα & Backtest Προηγούμενων Ημερών)")
    st.caption(
        "Τραβάει ειδήσεις είτε **Σήμερα (Live)** είτε για **οποιαδήποτε Προηγούμενη Ημέρα**, εξάγει τα hot keywords, βρίσκει τα αντίστοιχα **👑 Alpha & ⚡ Beta Memecoins** "
        "και τρέχει **αυτόματο Zero Look-Ahead Backtest** από εκείνη τη μέρα για να δεις τι σήματα έδωσαν!"
    )

    nm_col1, nm_col2 = st.columns([1.4, 1.4])
    with nm_col1:
        news_mode = st.radio("Λειτουργία Ειδήσεων:", ["🟢 Σήμερα (Live Ειδήσεις & Εντολές)", "📅 Προηγούμενη Ημέρα (Backtest Ειδήσεων & Memes)"], horizontal=True, key="n_mode")
    with nm_col2:
        if news_mode.startswith("📅"):
            news_target_day = st.date_input("Επίλεξε Ημέρα Ειδήσεων (Backtest)", value=datetime.date.today() - datetime.timedelta(days=10), min_value=datetime.date(2023, 1, 1), max_value=datetime.date.today(), key="n_hday")
        else:
            news_target_day = None
            st.caption("Τραβάει τις τελευταίες 48 ώρες ειδήσεων σε πραγματικό χρόνο.")

    n_col1, n_col2, n_col3 = st.columns([2.0, 1.5, 1.1])
    with n_col1:
        news_topic = st.text_input("🔍 Θέμα Ειδήσεων (Google News RSS)", value="crypto OR memecoin OR AI OR Trump OR Elon", key="n_topic")
    with n_col2:
        custom_kw = st.text_input("🎯 Ή δικά σου Keywords (με κόμμα)", placeholder="π.χ. WORLD CUP, MCGREGOR, GROK, DOG", key="n_ckw")
    with n_col3:
        st.write("")
        btn_news = st.button("📰 Σάρωση & Εύρεση Memes", type="primary", use_container_width=True, key="b_news")

    if btn_news:
        with st.spinner("Διαβάζω ειδήσεις, εξάγω keywords, βρίσκω Alpha/Beta Memecoins & τρέχω Backtest..."):
            hls = fetch_live_news_headlines(news_topic, max_items=15, target_date=news_target_day)
            kws = extract_narrative_keywords_from_headlines(hls, top_n=10)
            st.session_state["news_hls"] = hls
            st.session_state["news_kws"] = kws
            st.session_state["news_day_used"] = news_target_day

            search_terms = [x.strip() for x in custom_kw.split(",") if x.strip()] if custom_kw.strip() else kws[:4]
            found_all = []
            for kw in search_terms[:4]:
                res_k = search_multi_chain_token(kw, selected_chains)
                for tk in res_k[:5]:
                    tk["matched_kw"] = kw
                    found_all.append(tk)
            clean_narr = classify_alpha_vs_beta(_dedupe_and_clean_tokens(found_all, set(blacklist_tuple)))

            # If Historical News Day selected, automatically run Zero Look-Ahead Backtest from that day on top 8 matches!
            narr_bt_summary = {}
            if news_target_day is not None:
                s_d = news_target_day - datetime.timedelta(days=2)
                e_d = min(datetime.date.today(), news_target_day + datetime.timedelta(days=14))
                for tk in clean_narr[:8]:
                    dfn_b = fetch_ohlcv_geckoterminal(tk["gecko_network"], tk["pair_address"], "day", 1, 365)
                    if dfn_b.empty:
                        dfn_b = fetch_ohlcv_geckoterminal(tk["gecko_network"], tk["pair_address"], "hour", 4, 200)
                    rb = run_memecoin_backtest_zero_lookahead(dfn_b, tk["symbol"], tk["market_cap"], tk["price_usd"], portfolio_usd, risk_per_trade_usd, min_ath_mc=50_000.0, ignore_mev_wicks=ignore_mev, start_date=s_d, end_date=e_d)
                    narr_bt_summary[tk["ca"]] = {"res": rb, "df": dfn_b}

            st.session_state["narr_tokens"] = clean_narr
            st.session_state["narr_bt_map"] = narr_bt_summary
            st.session_state["narr_n"] = st.session_state.get("narr_n", 0) + 1

    hls = st.session_state.get("news_hls", [])
    kws = st.session_state.get("news_kws", [])
    narr_toks = st.session_state.get("narr_tokens", [])
    narr_bt_map = st.session_state.get("narr_bt_map", {})
    n_day_used = st.session_state.get("news_day_used", None)
    nn = st.session_state.get("narr_n", 0)

    if kws:
        day_lbl = f"στις {n_day_used}" if n_day_used else "Σήμερα"
        st.markdown(f"**🔥 Hot Keywords από Ειδήσεις ({day_lbl}):** " + " • ".join([f"`{k}`" for k in kws]))
        with st.expander(f"🗞️ Δες τις {len(hls)} Ειδήσεις ({day_lbl})"):
            for h in hls:
                st.markdown(f"- [{h['title']}]({h['link']}) _{h['pubDate']}_")

    if narr_toks:
        nrows, nmap = [], {}
        for t in narr_toks[:12]:
            key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
            nmap[key] = t
            bt_info = narr_bt_map.get(t["ca"], {}).get("res")
            bt_sig_txt = "-"
            bt_pnl_val = 0.0
            if bt_info:
                if bt_info["trades"]:
                    mx = max(x["Max Mult"] for x in bt_info["trades"])
                    bt_sig_txt = f"🎯 ΝΑΙ (Peak {mx:.1f}x)"
                    bt_pnl_val = round(bt_info["metrics"]["net_pnl_usd"], 2)
                else:
                    bt_sig_txt = "⏳ ΟΧΙ" if bt_info["era_snapshot"].get("existed") else "❌ Δεν υπήρχε"
            row_n = {
                "Coin": key, "Keyword": t.get("matched_kw", ""), "Ρόλος (Alpha/Beta)": t.get("role_badge", ""),
                "MC Τώρα": fmt_usd(t["market_cap"]), "Vol 24h": fmt_usd(t["vol_24h"]),
                "24h %": round(t["chg_24h"], 1), "Age (d)": round(t["age_days"], 1),
            }
            if n_day_used is not None:
                row_n[f"Σήμα ({n_day_used})"] = bt_sig_txt
                row_n["BT PnL ($)"] = bt_pnl_val
            row_n["GMGN"] = t["gmgn_url"]
            nrows.append(row_n)

        st.dataframe(pd.DataFrame(nrows), use_container_width=True, hide_index=True, key=f"tbl_narr_{nn}", column_config={"GMGN": st.column_config.LinkColumn("GMGN", display_text="GMGN")})

        ch_n = st.selectbox("🎯 Επίλεξε Narrative Coin για Έτοιμη Εντολή (MC Στόχοι) + Backtest Ημέρας:", list(nmap.keys()), key=f"sel_narr_{nn}")
        if ch_n in nmap:
            tk_n = nmap[ch_n]
            render_copy_ca_bar(tk_n)
            cached_bt = narr_bt_map.get(tk_n["ca"])
            dfn = cached_bt["df"] if (cached_bt and not cached_bt["df"].empty) else fetch_ohlcv_geckoterminal(tk_n["gecko_network"], tk_n["pair_address"], "hour", 4, 200)
            if dfn.empty:
                dfn = fetch_ohlcv_geckoterminal(tk_n["gecko_network"], tk_n["pair_address"], "day", 1, 200)
            wyn = analyze_candles_and_wyckoff(dfn, tk_n["market_cap"], tk_n["price_usd"], ignore_mev)
            pln = build_memecoin_order_plan(tk_n, wyn["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px)
            render_plain_greek_memecoin_order(tk_n, pln, btn_key=f"wl_n_{nn}_{ch_n}", fibs_mc=wyn["fibs_mc"], portfolio_usd=portfolio_usd, risk_usd=risk_per_trade_usd, native_px=native_px, is_buy_now=True)

            st.divider()
            st.markdown("### 🧪 Backtest του Narrative Coin σε Προηγούμενη Ημέρα (Zero Look-Ahead)")
            nb1, nb2 = st.columns(2)
            with nb1:
                default_d = n_day_used if n_day_used else (datetime.date.today() - datetime.timedelta(days=7))
                n_bt_day = st.date_input("Ημέρα Είδησης / Ελέγχου", value=default_d, min_value=datetime.date(2022, 1, 1), max_value=datetime.date.today(), key=f"nbd_{nn}_{ch_n}")
            with nb2:
                n_bt_pad = st.selectbox("Παράθυρο", ["±3 ημέρες", "±7 ημέρες", "Όλο το ιστορικό"], key=f"nbp_{nn}_{ch_n}")
            s_d = None if "Όλο" in n_bt_pad else n_bt_day - datetime.timedelta(days=(3 if "±3" in n_bt_pad else 7))
            e_d = None if "Όλο" in n_bt_pad else n_bt_day + datetime.timedelta(days=(3 if "±3" in n_bt_pad else 7))
            r_nb = run_memecoin_backtest_zero_lookahead(dfn, tk_n["symbol"], tk_n["market_cap"], tk_n["price_usd"], portfolio_usd, risk_per_trade_usd, min_ath_mc=50_000.0, start_date=s_d, end_date=e_d)
            if r_nb["trades"]:
                st.success(f"🎯 Έδωσε {len(r_nb['trades'])} σήμα(τα) — Net PnL: **{r_nb['metrics']['net_pnl_usd']:+.2f}$**")
                t_df_n = pd.DataFrame(r_nb["trades"]).drop(columns=["_fibs_mc"], errors="ignore")
                for col in ["Entry MC ($)", "SL MC ($)", "Peak MC ($)", "Exit MC ($)"]:
                    if col in t_df_n.columns:
                        t_df_n[col] = t_df_n[col].apply(fmt_usd)
                st.dataframe(t_df_n, use_container_width=True, hide_index=True, key=f"nbt_{nn}_{ch_n}")
            else:
                st.info(f"⏳ Δεν έδωσε σήμα σε αυτό το διάστημα ({r_nb['era_snapshot'].get('reason', '')}). Δοκίμασε «Όλο το ιστορικό».")

# ==============================================================================
# TAB 4: INSPECTOR & WATCHLIST QUEUE
# ==============================================================================
with t4:
    st.subheader("📌 Αποθηκευμένες Εντολές Watchlist (Έτοιμες για GMGN)")
    wl_dict = st.session_state.get("watchlist_orders", {})
    if wl_dict:
        st.dataframe(pd.DataFrame(list(wl_dict.values())), use_container_width=True, hide_index=True, key="tbl_wl_q", column_config={"GMGN": st.column_config.LinkColumn("GMGN", display_text="GMGN")})
        if st.button("🗑️ Καθαρισμός Watchlist", key="clr_wl"):
            st.session_state["watchlist_orders"] = {}
            st.rerun()
    else:
        st.caption("Πάτα «📌 Αποθήκευση στη Λίστα Εντολών» από τα Tabs 1, 2 ή 3 για να μαζέψεις τις εντολές σου εδώ.")

    st.divider()
    st.subheader("🔬 Άμεση Αναζήτηση Οποιουδήποτε Coin (CA ή Ticker)")
    q4 = st.text_input("Βάλε Ticker ή CA", key="q4")
    if st.button("🔎 Ψάξε", type="primary", key="b_t4") and q4:
        st.session_state["m4"] = search_multi_chain_token(q4, selected_chains)
    m4 = st.session_state.get("m4", [])
    if m4:
        lbls4 = [f"{m['chain_badge']} {m['symbol']} — {m['name']} (MC: {fmt_usd(m['market_cap'])}, Liq: {fmt_usd(m['liquidity_usd'])}, Age: {m['age_days']:.1f}d)" for m in m4]
        i4 = st.selectbox("Αποτελέσματα Αναζήτησης:", range(len(lbls4)), format_func=lambda i: lbls4[i], key="sel_m4_idx")
        tok4 = m4[i4]
        render_copy_ca_bar(tok4)
        df4 = fetch_ohlcv_geckoterminal(tok4["gecko_network"], tok4["pair_address"], "minute", 15, 250) if tok4["age_days"] <= 2.5 else fetch_ohlcv_geckoterminal(tok4["gecko_network"], tok4["pair_address"], "hour", 4, 150)
        if df4.empty:
            df4 = fetch_ohlcv_geckoterminal(tok4["gecko_network"], tok4["pair_address"], "hour", 1, 150)
        wy4 = analyze_candles_and_wyckoff(df4, tok4["market_cap"], tok4["price_usd"], ignore_mev)
        of4 = analyze_order_flow(fetch_pool_trades_geckoterminal(tok4["gecko_network"], tok4["pair_address"]))
        saf4 = fetch_token_safety(tok4["chain"], tok4["ca"])
        pl4 = build_memecoin_order_plan(tok4, wy4["fibs_mc"], portfolio_usd, risk_per_trade_usd, native_px, "🟢 BUY ΤΩΡΑ (Τρέχον MC)", "Κάτω από Fib 0.95 (~54% βάσει MC)", of4)
        render_plain_greek_memecoin_order(tok4, pl4, btn_key=f"wl4_{tok4['ca'][:6]}", fibs_mc=wy4["fibs_mc"], portfolio_usd=portfolio_usd, risk_usd=risk_per_trade_usd, native_px=native_px, oflow=of4, is_buy_now=True)
        if saf4.get("ok"):
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Top 10 Holders", f"{saf4['top10_pct']:.1f}%", saf4["source"])
            s2.metric("LP Locked", f"{saf4['lp_locked_pct']:.1f}%")
            s3.metric(saf4["safe_flag_1_lbl"], "✅ YES" if saf4["safe_flag_1"] else "❌ NO")
            s4.metric(saf4["safe_flag_2_lbl"], "✅ YES" if saf4["safe_flag_2"] else "❌ NO")
        if not df4.empty:
            r4_bt = run_memecoin_backtest_zero_lookahead(df4, tok4["symbol"], tok4["market_cap"], tok4["price_usd"], portfolio_usd, risk_per_trade_usd, min_ath_mc=50_000.0, ignore_mev_wicks=ignore_mev)
            plot_memecoin_backtest_chart(df4, tok4, r4_bt, chart_key=f"plt_ins_{tok4['ca'][:8]}", entry_fib_lbl="0.786")

# ==============================================================================
# TAB 5: MEMECOIN 1000x BACKTEST (2022–2026)
# ==============================================================================
with t5:
    st.subheader("🧪 Memecoin 1000x Backtest (Fib 0.786 • SL <0.95 • TP1 2x • TP2 1.618 • Moonbag)")
    b1, b2, b3 = st.columns(3)
    with b1:
        d_from5 = st.date_input("Από", datetime.date(2022, 1, 1), datetime.date(2022, 1, 1), datetime.date.today(), key="df5")
    with b2:
        d_to5 = st.date_input("Έως", datetime.date.today(), datetime.date(2022, 1, 1), datetime.date.today(), key="dt5")
    with b3:
        sl5 = st.selectbox("Stop-Loss", ["Κάτω από Fib 0.95 (~54%)", "Χωρίς SL"], key="sl5")
    if st.button("🚀 Τρέξε Backtest ($100M–$1B Runners)", type="primary", use_container_width=True, key="b_t5"):
        with st.spinner("Τρέχω Zero Look-Ahead Backtest..."):
            runners = fetch_historic_billion_runners(selected_chains_tuple)
            brows = []
            for tk in runners:
                dfh = fetch_ohlcv_geckoterminal(tk["gecko_network"], tk["pair_address"], "day", 1, 1000, deep_history_2022=True)
                r5 = run_memecoin_backtest_zero_lookahead(dfh, tk["symbol"], tk["market_cap"], tk["price_usd"], portfolio_usd, risk_per_trade_usd, sl5, 500_000.0, ignore_mev, d_from5, d_to5)
                if r5["trades"]:
                    brows.append({"Coin": f"{tk['chain_badge']} {tk['symbol']}", "Trades": len(r5["trades"]), "Peak Mult": f"{max(x['Max Mult'] for x in r5['trades']):.1f}x", "Net PnL ($)": round(r5["metrics"]["net_pnl_usd"], 2), "Outcome": r5["trades"][-1]["Outcome"]})
            st.session_state["b5_df"] = pd.DataFrame(brows)
    if not st.session_state.get("b5_df", pd.DataFrame()).empty:
        st.dataframe(st.session_state["b5_df"], use_container_width=True, hide_index=True, key="tbl5_res")

# ==============================================================================
# TAB 7: LIQUIDATE.FUN + AGGR.TRADE + 02:00-06:00 BIAS + pVAH/pPOC/pVAL + TRADING HOURS
# ==============================================================================
with t6:
    st.subheader("🔥 Liquidate.fun + Aggr.trade — 02:00–06:00 Bias • pVAH/pVAL • pPOC Target Only • 08:00–13:00 & 16:10–22:00")
    st.caption(
        "**Ακριβείς Κανόνες:** (1) Ελέγχει αν **02:00–06:00 (ώρα Ελλάδας)** η αγορά άνοιξε κάτω από `pVAL` (μόνο SHORT) ή πάνω από `pVAH` (μόνο LONG) • "
        "(2) Το **`pPOC` είναι ΜΟΝΟ για Στόχους (TP)**, ΠΟΤΕ για Entry • "
        "(3) Παίρνει **Απορρόφηση** *ή* **Breakout Up / Breakdown** όταν συμφωνεί το Liquidation level • "
        "(4) Νέα trades **ΜΟΝΟ 08:00–13:00 & 16:10–22:00 (ώρα Ελλάδας)**."
    )

    c_b1, c_b2, c_b3 = st.columns([1.2, 1, 1])
    with c_b1:
        if st.button("🔄 Ανανέωση Live Τιμών & Volume Profile", type="primary", use_container_width=True, key="b_t6_scan"):
            fetch_live_majors_radar.clear()
            fetch_hyperliquid_candles.clear()
    with c_b2:
        st.link_button("↗️ Άνοιγμα Liquidate.fun", "https://liquidate.fun/", use_container_width=True)
    with c_b3:
        st.link_button("↗️ Άνοιγμα Aggr.trade", "https://aggr.trade/nr6i", use_container_width=True)

    df_ls, raw_ls, src_ls = fetch_live_majors_radar()
    if not df_ls.empty:
        st.dataframe(df_ls, use_container_width=True, hide_index=True, key="tbl_t6_live")

        st.divider()
        st.markdown("### 🎯 1. 02:00–06:00 Bias (vs Χθεσινή Αξία) + 1 Κύριο Σενάριο Τώρα")
        p1, p2, p3, p4 = st.columns(4)
        with p1:
            sel_asset = st.selectbox("Νόμισμα", list(raw_ls.keys()), index=0, key="t6_asset")
        with p2:
            t6_acct_sel = st.selectbox("Λογαριασμός ($)", [f"Sidebar (${portfolio_usd:,.0f})", "$1,000", "$2,500", "$5,000", "$10,000", "$25,000", "Custom"], key="t6_ac")
            t6_acct = st.number_input("Ποσό ($)", 100.0, 1_000_000.0, 5000.0, 500.0, key="t6_acc") if t6_acct_sel == "Custom" else (portfolio_usd if t6_acct_sel.startswith("Sidebar") else float(t6_acct_sel.replace("$", "").replace(",", "")))
        with p3:
            t6_rpct = st.number_input("Ρίσκο (%)", 0.25, 10.0, 2.0, 0.25, key="t6_rp")
        with p4:
            t6_lev = st.slider("Leverage (1x = Spot)", 1, 20, 3, key="t6_lv")

        ag1, ag2 = st.columns([2.2, 1.2])
        with ag1:
            aggr_bias = st.selectbox(
                "⚡ Επιβεβαίωση από Aggr.trade / Liquidate.fun:",
                [
                    "Αυτόματο (02:00–06:00 Τάση + Χθεσινή Αξία)",
                    "🟢 Πράσινες Αγορές / Breakout στο Aggr.trade",
                    "🔴 Πανικός / Κόκκινο Covered (<0.95x) + Κόκκινο Tape",
                ],
                key="t6_aggr_bias",
            )
        with ag2:
            cov_ok = st.checkbox("✅ Book Πράσινο (Covered ≥ 1.0x)", value=True, key="t6_cov_ok")

        now_ms = int(time.time() * 1000)
        df_72h = fetch_hyperliquid_candles(sel_asset, "15m", now_ms - 72 * 3600 * 1000, now_ms)
        vp_plan = build_vp_confluence_major_plan(raw_ls[sel_asset], df_72h, t6_acct, t6_rpct, float(t6_lev), aggr_bias, cov_ok)

        now_str = vp_plan["now_ath"].strftime("%H:%M")
        if vp_plan["in_hours"]:
            st.success(f"🟢 **ΕΝΤΟΣ ΩΡΑΡΙΟΥ TRADING** ({now_str} ώρα Ελλάδας — Ενεργές ώρες: 08:00–13:00 & 16:10–22:00)")
        else:
            st.warning(f"⏸️ **ΕΚΤΟΣ ΩΡΑΡΙΟΥ TRADING** ({now_str} ώρα Ελλάδας — ΔΕΝ ανοίγουμε νέα trades εκτός 08:00–13:00 & 16:10–22:00!)")

        vp = vp_plan["vp"]
        bi = vp_plan["bias_info"]
        if vp.get("ok"):
            v1, v2, v3, v4, v5 = st.columns(5)
            v1.metric("🕑 02:00–06:00 Open / Close", fmt_px(bi.get("ref_open")), f"06:00: {fmt_px(bi.get('ref_close'))}")
            v2.metric("🔴 Χθεσινό pVAH", fmt_px(vp["pVAH"]), f"pHigh: {fmt_px(vp['pHigh'])}")
            v3.metric("🎯 pPOC (ΜΟΝΟ ΣΤΟΧΟΣ!)", fmt_px(vp["pPOC"]))
            v4.metric("🟢 Χθεσινό pVAL", fmt_px(vp["pVAL"]), f"pLow: {fmt_px(vp['pLow'])}")
            v5.metric("🧲 Heavy Liqs (L / S)", f"{fmt_px(vp_plan['heavy_long_liq'])}", f"Short: {fmt_px(vp_plan['heavy_short_liq'])}")

        st.info(f"**{bi['badge']}**\n\n{bi['desc']}\n\n**🧠 Επιλογή Σημερινού Σεναρίου:** {vp_plan['pick_reason']}")

        def _render_major_card(pl: dict, css_cls: str, icon: str):
            warn_html = f"<br><b style='color:#ff7b72;'>⚠️ ΠΡΟΣΟΧΗ: Με {t6_lev}x Leverage, το Liquidation σου ({fmt_px(pl['own_liq'])}) είναι πιο κοντά από το Stop-Loss! Χαμήλωσε το Leverage!</b>" if pl["liq_warn"] else ""
            liq_txt = "Κανένα (Spot 1x)" if t6_lev == 1 else f"{fmt_px(pl['own_liq'])}"
            st.markdown(
                f"""
                <div class="{css_cls}">
                <h4>{icon} {sel_asset} — {pl['order_kind']}</h4>
                <ul>
                  <li><b>📥 Βάλε εντολή στο:</b> <b>{fmt_px(pl['entry'])}</b> • Ποσό Θέσης: <b>{fmt_usd(pl['notional'])}</b> (Margin: <b>{fmt_usd(pl['margin'])}</b> με {t6_lev}x • Qty: <b>{pl['qty']:.4f} {sel_asset}</b>)</li>
                  <li><b>🛑 Stop-Loss στο:</b> <b>{fmt_px(pl['sl'])}</b> (απόσταση <code>{pl['stop_pct']:.2f}%</code> — max ζημιά <b>{fmt_usd(pl['risk_usd'])}</b> • Own Liq: <b>{liq_txt}</b>)</li>
                  <li><b>🎯 Στόχοι (Take Profits):</b> <b>TP1 (50%):</b> {fmt_px(pl['tp1'])} | <b>TP2 (30%):</b> {fmt_px(pl['tp2'])} | <b>TP3 (20%):</b> {fmt_px(pl['tp3'])} (R:R ≈ <b>1:{pl['rr']:.1f}</b>)</li>
                  <li><b>🧠 ΓΙΑΤΙ:</b> {pl['why']}{warn_html}</li>
                </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )

        prim = vp_plan["primary"]
        _render_major_card(prim, "cmd-long" if prim["side"] == "LONG" else "cmd-short", "🎯 ΚΥΡΙΟ ΣΕΝΑΡΙΟ ΤΩΡΑ:")

        with st.expander("🔄 Εναλλακτικά Setups (Απορρόφηση / Breakout — ΜΟΝΟ αν επιβεβαιωθεί, ΠΟΤΕ μαζί!)"):
            for bk in vp_plan["backups"]:
                _render_major_card(bk, "cmd-long" if bk["side"] == "LONG" else "cmd-short", "🔄 ΕΝΑΛΛΑΚΤΙΚΟ:")

        # --- STRICT CONFLUENCE ZERO LOOK-AHEAD BACKTEST (02-06 BIAS + 08-13 & 16:10-22:00 + pPOC TARGET ONLY) ---
        st.divider()
        st.markdown(f"### 🧪 2. Backtest για `{sel_asset}` (02:00–06:00 Bias • 08:00–13:00 & 16:10–22:00 • Απορρόφηση + Breakout)")
        bt1, bt2, bt3, bt4, bt5 = st.columns([1.2, 1.0, 1.2, 1.0, 1.2])
        with bt1:
            t6_bt_day = st.date_input("📅 Ημέρα Ελέγχου", value=datetime.date.today() - datetime.timedelta(days=2), min_value=datetime.date.today() - datetime.timedelta(days=45), max_value=datetime.date.today(), key="t6_bday")
        with bt2:
            t6_bt_tf = st.selectbox("Κεριά", ["15m (Sniper)", "1h (Swing)"], key="t6_btf")
        with bt3:
            t6_bt_win = st.selectbox("Εύρος Ελέγχου", ["Μόνο εκείνη τη μέρα (±0d)", "±1 ημέρα (3 μέρες)", "±3 ημέρες (Εβδομάδα)", "±7 ημέρες (15 μέρες)"], index=2, key="t6_bwin")
        with bt4:
            t6_vol_mult = st.slider("Όγκος (Aggr)", 1.0, 2.5, 1.3, 0.1, key="t6_vm")
        with bt5:
            t6_strict_hrs = st.checkbox("Μόνο 08-13 & 16:10-22:00", value=True, key="t6_shrs")
            run_t6_bt = st.button("▶️ Τρέξε Backtest", type="primary", use_container_width=True, key="b_t6_bt")

        if run_t6_bt:
            wd = 0 if "±0d" in t6_bt_win else (1 if "±1" in t6_bt_win else (3 if "±3" in t6_bt_win else 7))
            iv = "15m" if "15m" in t6_bt_tf else "1h"
            s_ms = int(pd.Timestamp(t6_bt_day - datetime.timedelta(days=wd + 3)).timestamp() * 1000)
            e_ms = int(min(time.time(), pd.Timestamp(t6_bt_day + datetime.timedelta(days=wd + 3)).timestamp()) * 1000)
            with st.spinner(f"Τρέχω Zero Look-Ahead Backtest (02:00–06:00 Bias + 08:00–13:00 & 16:10–22:00) για {sel_asset}..."):
                df_bt6 = fetch_hyperliquid_candles(sel_asset, iv, s_ms, e_ms)
                res6 = run_vp_liquidation_confluence_backtest(df_bt6, sel_asset, t6_acct, t6_rpct, float(t6_lev), t6_bt_day, wd, t6_vol_mult, True, max_trades_per_day=2, enforce_hours=t6_strict_hrs)
                st.session_state["t6_bt_res"] = res6
                st.session_state["t6_bt_df"] = df_bt6
                st.session_state["t6_bt_sym"] = sel_asset

        if st.session_state.get("t6_bt_res") is not None:
            r6 = st.session_state["t6_bt_res"]
            m6 = r6["metrics"]
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Καθαρά Σήματα", m6["total_trades"])
            k2.metric("Win Rate", f"{m6['win_rate']:.1f}%", f"{m6['wins']}W / {m6['losses']}L")
            k3.metric("Net PnL ($)", f"{m6['net_pnl_usd']:+.2f}$", f"{m6['net_roi_pct']:+.2f}%")
            k4.metric("Profit Factor", f"{m6['profit_factor']:.2f}")

            if r6["trades"]:
                st.dataframe(pd.DataFrame(r6["trades"]), use_container_width=True, hide_index=True, key="tbl_t6_bt")
            else:
                st.info("Δεν υπήρξε σήμα που να περνάει όλα τα φίλτρα (02:00–06:00 Τάση + 08:00–13:00 / 16:10–22:00 + Όγκος) σε αυτό το διάστημα — δοκίμασε «±3 ημέρες» ή «±7 ημέρες».")

            df_p6 = st.session_state["t6_bt_df"]
            if not df_p6.empty:
                df_plot6 = df_p6.copy()
                df_plot6["time_ath_naive"] = to_athens_series(df_plot6["time"]).dt.tz_localize(None)
                fig6 = go.Figure(data=[go.Candlestick(x=df_plot6["time_ath_naive"], open=df_plot6["open"], high=df_plot6["high"], low=df_plot6["low"], close=df_plot6["close"], name=st.session_state["t6_bt_sym"])])
                vpl = r6.get("vp_lines") or {}
                if vpl.get("ok"):
                    fig6.add_hline(y=vpl["pVAH"], line_color="#f85149", line_dash="dash", annotation_text=f"pVAH: {fmt_px(vpl['pVAH'])}", annotation_position="top right")
                    fig6.add_hline(y=vpl["pPOC"], line_color="#ffd700", line_dash="dot", annotation_text=f"pPOC (TARGET ONLY): {fmt_px(vpl['pPOC'])}", annotation_position="top right")
                    fig6.add_hline(y=vpl["pVAL"], line_color="#00e676", line_dash="dash", annotation_text=f"pVAL: {fmt_px(vpl['pVAL'])}", annotation_position="top right")
                ev6 = pd.DataFrame(r6["events"])
                if not ev6.empty:
                    for et, sym, col in [("LONG", "triangle-up", "#00e676"), ("SHORT", "triangle-down", "#f85149"), ("TP", "star", "#ffd700"), ("SL", "x", "#ff7b72")]:
                        sub = ev6[ev6["type"] == et]
                        if not sub.empty:
                            fig6.add_trace(go.Scatter(x=sub["time"], y=sub["px"], mode="markers+text", text=sub["label"], textposition="top center", marker=dict(symbol=sym, size=14, color=col), name=et))
                fig6.update_layout(template="plotly_dark", height=500, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=35, b=10), title=f"📈 {st.session_state['t6_bt_sym']} (Ώρα Ελλάδας) — pVAH / pPOC / pVAL + Σήματα")
                st.plotly_chart(fig6, use_container_width=True, key="plt_t6_bt")

    st.divider()
    btab1, btab2 = st.tabs(["🔥 Liquidate.fun Live Board", "⚡ Aggr.trade Live Tape (nr6i)"])
    with btab1:
        components.iframe("https://liquidate.fun/", height=740, scrolling=True)
    with btab2:
        components.iframe("https://aggr.trade/nr6i", height=740, scrolling=True)
