import time
import requests
import pandas as pd
import streamlit as st
from chains_config import CHAINS, DEXSCREENER_TO_CHAIN_NAME

HEADERS = {"User-Agent": "Mozilla/5.0 (TyrelleMultiTerminal/5.0)"}

# In-memory safe cache that ONLY stores non-empty successful responses (never caches HTTP 429 empties!)
_OHLCV_CACHE: dict[tuple, tuple[float, pd.DataFrame]] = {}
_LAST_GECKO_REQ_TS = 0.0


def _gecko_get(url: str, timeout: int = 12) -> dict | None:
    """Rate-limit safe GET for GeckoTerminal (prevents 429 on 2nd/3rd scan click)."""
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


def _normalize_dexscreener_pair(p: dict) -> dict | None:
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
    created_ms = p.get("pairCreatedAt")
    age_days = ((time.time() * 1000 - created_ms) / 86_400_000) if created_ms else 99.0
    tx24 = p.get("txns", {}).get("h24", {})
    return {
        "chain": chain_name,
        "chain_short": cfg["short"],
        "chain_badge": cfg["badge"],
        "gecko_network": cfg["gecko_network"],
        "dexscreener_id": cid,
        "ca": ca,
        "pair_address": p.get("pairAddress", ""),
        "symbol": p.get("baseToken", {}).get("symbol", "UNKNOWN"),
        "name": p.get("baseToken", {}).get("name", "Unknown"),
        "dex": p.get("dexId", ""),
        "price_usd": float(p.get("priceUsd") or 0),
        "market_cap": mc,
        "liquidity_usd": liq,
        "vol_24h": float(p.get("volume", {}).get("h24") or 0),
        "vol_6h": float(p.get("volume", {}).get("h6") or 0),
        "vol_1h": float(p.get("volume", {}).get("h1") or 0),
        "chg_24h": float(p.get("priceChange", {}).get("h24") or 0),
        "buys_24h": int(tx24.get("buys") or 0),
        "sells_24h": int(tx24.get("sells") or 0),
        "age_days": max(0.01, age_days),
        "age_hours": max(0.1, age_days * 24.0),
        "gmgn_url": f"https://gmgn.ai/{cfg['gmgn_chain']}/token/{ca}",
        "nansen_url": f"https://app.nansen.ai/token-god-mode?tokenAddress={ca}&chain={cfg['nansen_chain']}",
        "dexscreener_url": f"https://dexscreener.com/{cid}/{ca}",
        "explorer_url": cfg["explorer_token"].format(ca=ca),
    }


def fetch_tokens_by_chain_and_addresses(chain_name: str, addresses: list[str]) -> list[dict]:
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

        best_by_ca = {}
        for p in pairs:
            if p.get("chainId") != cid:
                continue
            norm = _normalize_dexscreener_pair(p)
            if not norm:
                continue
            ca_key = norm["ca"].lower()
            if ca_key not in best_by_ca or norm["liquidity_usd"] > best_by_ca[ca_key]["liquidity_usd"]:
                best_by_ca[ca_key] = norm
        results.extend(best_by_ca.values())
    return results


@st.cache_data(ttl=120, show_spinner=False)
def fetch_multi_chain_trending_tokens(selected_chains: tuple[str, ...], limit_per_chain: int = 12) -> list[dict]:
    all_tokens = []
    boosts_by_cid = {}
    try:
        r = requests.get("https://api.dexscreener.com/token-boosts/top/v1", headers=HEADERS, timeout=8)
        if r.status_code == 200:
            for item in r.json():
                cid = item.get("chainId", "")
                ca = item.get("tokenAddress")
                if cid and ca:
                    boosts_by_cid.setdefault(cid, []).append(ca)
    except Exception:
        pass

    for chain_name in selected_chains:
        cfg = CHAINS.get(chain_name)
        if not cfg:
            continue
        net = cfg["gecko_network"]
        cid = cfg["dexscreener_id"]
        wrapped = cfg["native_wrapped"].lower()
        addresses = []
        seen = set()

        for endpoint in [
            f"https://api.geckoterminal.com/api/v2/networks/{net}/trending_pools?page=1",
            f"https://api.geckoterminal.com/api/v2/networks/{net}/pools?page=1&sort=h24_volume_usd_desc",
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

        addresses = addresses[:limit_per_chain]
        if addresses:
            all_tokens.extend(fetch_tokens_by_chain_and_addresses(chain_name, addresses))

    return all_tokens


@st.cache_data(ttl=90, show_spinner=False)
def fetch_early_migrated_tokens(selected_chains: tuple[str, ...], limit_per_chain: int = 12) -> list[dict]:
    """
    Fetches freshly MIGRATED / POST-BOND pools (Raydium/PumpSwap/Meteora on SOL, PancakeSwap on BSC, Pools/Uniswap on Robinhood).
    Uses GeckoTerminal new_pools + DexScreener latest profiles & boosts, then filters for real post-bond liquidity.
    """
    all_tokens = []
    latest_by_cid = {}
    try:
        r = requests.get("https://api.dexscreener.com/token-profiles/latest/v1", headers=HEADERS, timeout=8)
        if r.status_code == 200:
            for item in r.json():
                cid = item.get("chainId", "")
                ca = item.get("tokenAddress")
                if cid and ca:
                    latest_by_cid.setdefault(cid, []).append(ca)
    except Exception:
        pass

    for chain_name in selected_chains:
        cfg = CHAINS.get(chain_name)
        if not cfg:
            continue
        net = cfg["gecko_network"]
        cid = cfg["dexscreener_id"]
        wrapped = cfg["native_wrapped"].lower()
        addresses = []
        seen = set()

        for endpoint in [
            f"https://api.geckoterminal.com/api/v2/networks/{net}/new_pools?page=1",
            f"https://api.geckoterminal.com/api/v2/networks/{net}/trending_pools?page=1",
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

        addresses = addresses[: limit_per_chain * 2]
        if addresses:
            fetched = fetch_tokens_by_chain_and_addresses(chain_name, addresses)
            # Keep genuine migrated / post-bond candidates (Liq >= $10K, MC >= $25K)
            migrated = [t for t in fetched if t["liquidity_usd"] >= 10_000 and t["market_cap"] >= 25_000]
            migrated.sort(key=lambda x: x["age_hours"])
            all_tokens.extend(migrated[:limit_per_chain])

    return all_tokens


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
                best = {}
                for p in pairs:
                    if p.get("chainId") in allowed_cids:
                        norm = _normalize_dexscreener_pair(p)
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
    """
    Rate-limit safe OHLCV fetcher. NEVER caches empty/429 responses so 2nd/3rd clicks always work!
    """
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
