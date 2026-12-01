import time
import requests
import pandas as pd
import streamlit as st

HEADERS = {"User-Agent": "Mozilla/5.0 (TyrelleApexTerminal/3.0)"}


@st.cache_data(ttl=120, show_spinner=False)
def get_sol_price_usd() -> float:
    try:
        r = requests.get(
            "https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112",
            headers=HEADERS,
            timeout=8,
        )
        if r.status_code == 200:
            pairs = r.json().get("pairs") or []
            for p in pairs:
                if p.get("chainId") == "solana" and p.get("quoteToken", {}).get("symbol") in ("USDC", "USDT"):
                    return float(p.get("priceUsd", 180.0))
    except Exception:
        pass
    return 180.0


@st.cache_data(ttl=90, show_spinner=False)
def fetch_solana_trending_tokens(limit: int = 30) -> list[dict]:
    addresses = []
    seen = set()

    for endpoint in [
        "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page=1",
        "https://api.geckoterminal.com/api/v2/networks/solana/pools?page=1&sort=h24_volume_usd_desc",
        "https://api.geckoterminal.com/api/v2/networks/solana/pools?page=2&sort=h24_volume_usd_desc",
    ]:
        try:
            r = requests.get(endpoint, headers=HEADERS, timeout=10)
            if r.status_code == 200:
                data = r.json().get("data", [])
                for item in data:
                    rel = item.get("relationships", {}).get("base_token", {}).get("data", {})
                    tid = rel.get("id", "")
                    if tid.startswith("solana_"):
                        ca = tid.replace("solana_", "")
                        if ca not in seen and ca != "So11111111111111111111111111111111111111112":
                            seen.add(ca)
                            addresses.append(ca)
        except Exception:
            continue

    try:
        r = requests.get("https://api.dexscreener.com/token-boosts/top/v1", headers=HEADERS, timeout=8)
        if r.status_code == 200:
            for item in r.json():
                if item.get("chainId") == "solana":
                    ca = item.get("tokenAddress")
                    if ca and ca not in seen:
                        seen.add(ca)
                        addresses.append(ca)
    except Exception:
        pass

    addresses = addresses[:limit]
    if not addresses:
        return []
    return fetch_tokens_by_addresses(addresses)


@st.cache_data(ttl=60, show_spinner=False)
def fetch_tokens_by_addresses(addresses: list[str]) -> list[dict]:
    results = []
    for i in range(0, len(addresses), 25):
        chunk = addresses[i : i + 25]
        url = f"https://api.dexscreener.com/latest/dex/tokens/{','.join(chunk)}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            if r.status_code != 200:
                continue
            pairs = r.json().get("pairs") or []
            best_by_ca = {}
            for p in pairs:
                if p.get("chainId") != "solana":
                    continue
                ca = p.get("baseToken", {}).get("address")
                if not ca:
                    continue
                liq = float(p.get("liquidity", {}).get("usd", 0) or 0)
                if ca not in best_by_ca or liq > best_by_ca[ca]["liquidity_usd"]:
                    mc = float(p.get("marketCap") or p.get("fdv") or 0)
                    created_ms = p.get("pairCreatedAt")
                    age_days = ((time.time() * 1000 - created_ms) / 86_400_000) if created_ms else 99.0
                    tx24 = p.get("txns", {}).get("h24", {})
                    best_by_ca[ca] = {
                        "ca": ca,
                        "pair_address": p.get("pairAddress", ""),
                        "symbol": p.get("baseToken", {}).get("symbol", "UNKNOWN"),
                        "name": p.get("baseToken", {}).get("name", "Unknown"),
                        "dex": p.get("dexId", "raydium"),
                        "price_usd": float(p.get("priceUsd") or 0),
                        "market_cap": mc,
                        "liquidity_usd": liq,
                        "vol_24h": float(p.get("volume", {}).get("h24") or 0),
                        "vol_6h": float(p.get("volume", {}).get("h6") or 0),
                        "vol_1h": float(p.get("volume", {}).get("h1") or 0),
                        "chg_24h": float(p.get("priceChange", {}).get("h24") or 0),
                        "chg_6h": float(p.get("priceChange", {}).get("h6") or 0),
                        "chg_1h": float(p.get("priceChange", {}).get("h1") or 0),
                        "buys_24h": int(tx24.get("buys") or 0),
                        "sells_24h": int(tx24.get("sells") or 0),
                        "age_days": max(0.01, age_days),
                        "gmgn_url": f"https://gmgn.ai/sol/token/{ca}",
                        "nansen_url": f"https://app.nansen.ai/token-god-mode?tokenAddress={ca}&chain=solana",
                        "dexscreener_url": f"https://dexscreener.com/solana/{ca}",
                    }
            results.extend(best_by_ca.values())
        except Exception:
            continue
    return results


@st.cache_data(ttl=60, show_spinner=False)
def search_solana_token(query: str) -> list[dict]:
    q = query.strip()
    if not q:
        return []
    if 30 <= len(q) <= 46 and " " not in q:
        res = fetch_tokens_by_addresses([q])
        if res:
            return res
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/search?q={q}", headers=HEADERS, timeout=10)
        if r.status_code == 200:
            pairs = r.json().get("pairs") or []
            seen = set()
            cas = []
            for p in pairs:
                if p.get("chainId") == "solana":
                    ca = p.get("baseToken", {}).get("address")
                    if ca and ca not in seen:
                        seen.add(ca)
                        cas.append(ca)
                if len(cas) >= 10:
                    break
            if cas:
                return fetch_tokens_by_addresses(cas)
    except Exception:
        pass
    return []


@st.cache_data(ttl=120, show_spinner=False)
def fetch_ohlcv_geckoterminal(pair_address: str, timeframe: str = "hour", aggregate: int = 1, limit: int = 168) -> pd.DataFrame:
    if not pair_address:
        return pd.DataFrame()
    url = (
        f"https://api.geckoterminal.com/api/v2/networks/solana/pools/{pair_address}"
        f"/ohlcv/{timeframe}?aggregate={aggregate}&limit={limit}&currency=usd"
    )
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return pd.DataFrame()
        ohlcv = r.json().get("data", {}).get("attributes", {}).get("ohlcv_list", [])
        if not ohlcv:
            return pd.DataFrame()
        df = pd.DataFrame(ohlcv, columns=["ts", "open", "high", "low", "close", "volume"])
        df["time"] = pd.to_datetime(df["ts"], unit="s")
        df = df.sort_values("time").reset_index(drop=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        return df
    except Exception:
        return pd.DataFrame()
