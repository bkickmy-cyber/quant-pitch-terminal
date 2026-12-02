import datetime
import os as _os, sys as _sys
_APP_DIR = _os.path.dirname(_os.path.abspath(__file__))
if _APP_DIR not in _sys.path:
    _sys.path.insert(0, _APP_DIR)
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from chains_config import CHAINS
from data_engine import (
    get_native_prices_usd,
    fetch_historic_billion_runners,
    fetch_multi_chain_trending_tokens,
    fetch_early_migrated_tokens,
    search_multi_chain_token,
    fetch_ohlcv_geckoterminal,
)
from apex_engine import (
    compute_fib_levels,
    analyze_candles_and_wyckoff,
    score_early_migrated_setup,
    evaluate_early_diamond,
    score_apex_setup,
    build_trade_plan,
)
from orderflow_engine import (
    fetch_pool_trades_geckoterminal,
    fetch_token_safety,
    analyze_order_flow,
    parse_smart_wallets_input,
)
from backtest_engine import run_zero_lookahead_backtest, compute_backtest_metrics
from liquidate_radar import fetch_majors_spot_radar, evaluate_liquidate_fun_signal

st.set_page_config(
    page_title="TYRELLE 1000x APEX TERMINAL v9",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("<style>.stApp { background-color: #0b0e14; color: #e6edf3; }</style>", unsafe_allow_html=True)


def fmt_usd(val) -> str:
    if val is None or pd.isna(val):
        return "-"
    val = float(val)
    if abs(val) >= 1_000_000_000:
        return f"${val / 1_000_000_000:.2f}B"
    if abs(val) >= 1_000_000:
        return f"${val / 1_000_000:.2f}M"
    if abs(val) >= 1_000:
        return f"${val / 1_000:.1f}K"
    return f"${val:.2f}"


def render_copy_ca_bar(tk: dict, key_prefix: str):
    """
    Universal 1-Click Copy CA Box (using st.code native copy button) + direct GMGN/Nansen/DexScreener links.
    Solves Streamlit dataframe copy limitation across ALL tabs!
    """
    st.markdown(f"**📋 1-Click Copy CA — {tk['chain_badge']} `{tk['symbol']}` ({tk['name']}):**")
    c_code, c_l1, c_l2, c_l3 = st.columns([3.2, 0.9, 0.9, 0.9])
    with c_code:
        st.code(tk["ca"], language=None)
    with c_l1:
        st.link_button("🟢 GMGN", tk["gmgn_url"], use_container_width=True)
    with c_l2:
        st.link_button("🔵 Nansen", tk["nansen_url"], use_container_width=True)
    with c_l3:
        st.link_button("📊 DexScr", tk["dexscreener_url"], use_container_width=True)


def plot_backtest_journey(df_hist: pd.DataFrame, tk: dict, res: dict, chart_key: str, highlight_date=None):
    supply_est = tk["market_cap"] / tk["price_usd"] if tk["price_usd"] > 0 else 1.0
    df_p = df_hist.copy()
    for col in ["open", "high", "low", "close"]:
        df_p[col] = df_p[col] * supply_est

    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.58, 0.18, 0.24])
    fig.add_trace(
        go.Candlestick(
            x=df_p["time"], open=df_p["open"], high=df_p["high"], low=df_p["low"], close=df_p["close"],
            name="Market Cap ($)",
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(x=df_p["time"], y=df_p["volume"], name="Volume ($)", marker_color="#388bfd", opacity=0.55),
        row=2, col=1,
    )

    if highlight_date is not None:
        fig.add_vline(x=pd.Timestamp(highlight_date), line_color="#58a6ff", line_dash="dot", row=1, col=1)

    snap = {}
    if res.get("trades"):
        snap = res["trades"][-1].get("_fibs_mc") or {}
    elif res.get("era_snapshot", {}).get("fibs_mc"):
        snap = res["era_snapshot"]["fibs_mc"]

    if snap:
        for lbl, key, color, dash in [
            ("Wave 1 ATH", "ath", "#f0883e", "dot"),
            ("Dip -50%", "fib_050", "#8b949e", "dot"),
            ("Dip -61.8%", "fib_618", "#3fb950", "dash"),
            ("Dip -78.6%", "fib_786", "#00e676", "solid"),
            ("TP 1.618", "ext_1618", "#d2a8ff", "dash"),
        ]:
            if key in snap:
                fig.add_hline(
                    y=snap[key], line_color=color, line_dash=dash,
                    annotation_text=f"{lbl}: {fmt_usd(snap[key])}",
                    annotation_position="top right", row=1, col=1,
                )

    ev_df = pd.DataFrame(res.get("events", []))
    if not ev_df.empty:
        for ev_type, sym, color, sz, name in [
            ("ENTRY", "triangle-up", "#00e676", 15, "🎯 SIGNAL / ENTRY"),
            ("TP", "star", "#ffd700", 14, "💰 TAKE PROFIT"),
            ("MOON", "diamond", "#d2a8ff", 15, "💎 MOONBAG"),
            ("SL", "x", "#f85149", 13, "🛑 STOP LOSS"),
            ("MTM", "circle", "#58a6ff", 10, "📌 OPEN (MTM)"),
        ]:
            sub = ev_df[ev_df["type"] == ev_type]
            if not sub.empty:
                fig.add_trace(
                    go.Scatter(
                        x=sub["time"], y=sub["mc"], mode="markers+text",
                        text=sub["label"], textposition="top center",
                        marker=dict(symbol=sym, size=sz, color=color, line=dict(width=1, color="#ffffff")),
                        name=name,
                    ),
                    row=1, col=1,
                )

    eq_df = res.get("equity_curve", pd.DataFrame())
    if not eq_df.empty:
        fig.add_trace(
            go.Scatter(x=eq_df["time"], y=eq_df["equity_usd"], mode="lines", name="Equity ($)", line=dict(color="#3fb950", width=2.2)),
            row=3, col=1,
        )

    fig.update_layout(
        template="plotly_dark", height=640, xaxis_rangeslider_visible=False,
        margin=dict(l=10, r=10, t=35, b=10),
        title=f"📈 {tk['chain_badge']} {tk['symbol']} — Πορεία, Order Flow Σήμα & Moonbag (Zero Look-Ahead)",
    )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)


native_px = get_native_prices_usd()

with st.sidebar:
    st.title("💎 TYRELLE 1000x v9")
    st.caption(f"SOL ≈ ${native_px['SOL']:.0f} • BNB ≈ ${native_px['BNB']:.0f}")
    st.divider()

    st.subheader("🌐 Ενεργά Δίκτυα (All Together)")
    selected_chains = st.multiselect("Επίλεξε Chains", list(CHAINS.keys()), default=list(CHAINS.keys()), key="sb_chains")
    if not selected_chains:
        selected_chains = ["Solana"]
    selected_chains_tuple = tuple(selected_chains)

    st.divider()
    st.subheader("💼 Portfolio & Risk (USD)")
    portfolio_usd = st.number_input("Συνολικό Portfolio ($)", min_value=100.0, value=5000.0, step=250.0, key="sb_port")
    risk_per_trade_usd = st.number_input("Max Ρίσκο ανά Trade ($)", min_value=10.0, value=100.0, step=25.0, key="sb_risk")

    st.divider()
    st.subheader("🐋 On-Chain Order Flow & Smart Money")
    whale_threshold = st.number_input("Όριο Whale Trade ($)", min_value=250.0, value=1000.0, step=250.0, key="sb_whale")
    sm_csv = st.file_uploader("Upload Nansen/GMGN Wallets CSV", type=["csv"], key="sb_csv")
    sm_paste = st.text_area("Ή paste Wallets (SOL / 0x)", height=65, placeholder="address Label", key="sb_paste")
    tracked_wallets = parse_smart_wallets_input(sm_csv, sm_paste)
    if tracked_wallets:
        st.success(f"Φορτώθηκαν {len(tracked_wallets)} Smart Wallets!")

    st.divider()
    ignore_mev = st.checkbox("Φιλτράρισμα MEV Wicks (Candle Bodies)", value=True, key="sb_mev")
    limit_per_chain = st.slider("Tokens ανά Chain στο Scan", 4, 15, 8, key="sb_limit")

st.title("💎 TYRELLE 1000x MULTI-CHAIN APEX TERMINAL v9")
st.caption("1-Click Copy CA σε ΟΛΑ τα Tabs • Early Hunter με Αυτόματο RugCheck/GoPlus (Μόνο Διαμάντια) • 1000x Backtest (2022–2026)")

tab_scanner, tab_early, tab_inspector, tab_manager, tab_backtest, tab_liquidate = st.tabs(
    [
        "📡 1. Live Scanner",
        "💎 2. Early Hunter (RugCheck Diamonds)",
        "🔬 3. Inspector + Order Flow",
        "⚖️ 4. Position Sizer",
        "🧪 5. 1000x & Era Backtest (2022–2026)",
        "🔥 6. Liquidate.fun Spot Radar",
    ]
)

# ==============================================================================
# TAB 1: MULTI-CHAIN LIVE SCANNER + 1-CLICK COPY CA
# ==============================================================================
with tab_scanner:
    sc1, sc2, sc3 = st.columns([1.4, 2, 2])
    with sc1:
        run_scan = st.button("🔄 Σάρωση Όλων των Chains", type="primary", use_container_width=True, key="btn_t1_scan")
    with sc2:
        preset = st.selectbox(
            "Ζώνη Ρίσκου",
            [
                "Custom / All Chains Trending",
                "Wave 1 Hunter (1-5 ημερών, MC ≥ $100K)",
                "Mid-Cap Runners (ATH $3M–$10M)",
                "Meta Setters / High-Cap (ATH $10M+)",
            ],
            key="t1_preset",
        )
    with sc3:
        st.info(f"Chains: **{', '.join(selected_chains)}** • Πάτα σε οποιαδήποτε γραμμή για 1-Click Copy CA")

    if run_scan:
        with st.spinner(f"Σαρώνω live pools σε {', '.join(selected_chains)}..."):
            tokens = fetch_multi_chain_trending_tokens(selected_chains_tuple, limit_per_chain=limit_per_chain)
            rows, t1_store = [], {}
            prog = st.progress(0)
            for idx, t in enumerate(tokens):
                df_c = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], timeframe="hour", aggregate=4, limit=120)
                if df_c.empty:
                    df_c = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], timeframe="hour", aggregate=1, limit=120)
                wyck = analyze_candles_and_wyckoff(df_c, t["market_cap"], t["price_usd"], ignore_mev_wicks=ignore_mev)
                ath_mc, dd, vr = wyck["ath_mc"], wyck["drawdown_pct"], wyck["vol_compression_ratio"]

                if preset == "Wave 1 Hunter (1-5 ημερών, MC ≥ $100K)" and not (0.5 <= t["age_days"] <= 7 and t["market_cap"] >= 100_000 and ath_mc >= 800_000):
                    prog.progress((idx + 1) / max(1, len(tokens)))
                    continue
                elif preset == "Mid-Cap Runners (ATH $3M–$10M)" and not (3_000_000 <= ath_mc <= 12_000_000 and t["market_cap"] >= 100_000):
                    prog.progress((idx + 1) / max(1, len(tokens)))
                    continue
                elif preset == "Meta Setters / High-Cap (ATH $10M+)" and not (ath_mc >= 10_000_000):
                    prog.progress((idx + 1) / max(1, len(tokens)))
                    continue

                apex = score_apex_setup(
                    ath_mc=ath_mc, current_mc=t["market_cap"], drawdown_pct=dd,
                    vol_compression_ratio=vr, liquidity_usd=t["liquidity_usd"],
                    age_days=t["age_days"], buys_24h=t["buys_24h"], sells_24h=t["sells_24h"],
                )
                fibs = wyck.get("fibs_mc", {})
                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                t1_store[key] = t
                rows.append(
                    {
                        "Coin": key,
                        "APEX Score": apex["total_score"],
                        "Verdict": apex["verdict"],
                        "Current MC": fmt_usd(t["market_cap"]),
                        "ATH MC": fmt_usd(ath_mc),
                        "Drawdown %": round(dd, 1),
                        "Dip -50%": fmt_usd(fibs.get("fib_050", 0)),
                        "Dip -70%": fmt_usd(ath_mc * 0.30),
                        "Vol Ratio": f"{vr*100:.0f}%",
                        "Age (d)": round(t["age_days"], 1),
                        "GMGN": t["gmgn_url"],
                    }
                )
                prog.progress((idx + 1) / max(1, len(tokens)))
            prog.empty()
            st.session_state["t1_scan_df"] = pd.DataFrame(rows)
            st.session_state["t1_store"] = t1_store
            st.session_state["t1_nonce"] = st.session_state.get("t1_nonce", 0) + 1

    scan_df = st.session_state.get("t1_scan_df", pd.DataFrame())
    t1_store = st.session_state.get("t1_store", {})
    t1_nonce = st.session_state.get("t1_nonce", 0)
    if scan_df.empty:
        st.caption("Πάτα **Σάρωση Όλων των Chains** για live σάρωση.")
    else:
        scan_df = scan_df.sort_values(by="APEX Score", ascending=False).reset_index(drop=True)
        sel_t1 = None
        try:
            ev_t1 = st.dataframe(
                scan_df, use_container_width=True, hide_index=True,
                on_select="rerun", selection_mode="single-row", key=f"df_t1_{t1_nonce}",
                column_config={
                    "APEX Score": st.column_config.ProgressColumn("APEX Score", min_value=0, max_value=100, format="%d"),
                    "Drawdown %": st.column_config.NumberColumn("Drawdown %", format="-%.1f%%"),
                    "GMGN": st.column_config.LinkColumn("GMGN", display_text="Open GMGN"),
                },
            )
            sr = ev_t1.selection.rows if ev_t1 and hasattr(ev_t1, "selection") else []
            if sr and sr[0] < len(scan_df):
                sel_t1 = scan_df.iloc[sr[0]]["Coin"]
        except Exception:
            st.dataframe(scan_df, use_container_width=True, hide_index=True, key=f"df_t1_fb_{t1_nonce}")

        t1_keys = scan_df["Coin"].tolist()
        chosen_t1 = st.selectbox("📋 Επίλεξε Coin για 1-Click Copy CA:", t1_keys, index=t1_keys.index(sel_t1) if sel_t1 in t1_keys else 0, key=f"sel_t1_{t1_nonce}")
        if chosen_t1 in t1_store:
            render_copy_ca_bar(t1_store[chosen_t1], key_prefix=f"t1_{t1_nonce}")


# ==============================================================================
# TAB 2: EARLY HUNTER — AUTOMATIC RUGCHECK / GOPLUS + STRICT DIAMONDS ONLY!
# ==============================================================================
with tab_early:
    st.subheader("💎 Early Hunter — Migrated / Post-Bond + Αυτόματο RugCheck (Μόνο Διαμάντια)")
    st.info(
        "Τρέχει αυτόματα **RugCheck (Solana)** & **GoPlus Security (BSC)** σε κάθε φρέσκο Migrated coin. "
        "Κόβει αμέσως όσα έχουν **Mint/Freeze ενεργό, Honeypot, υψηλό Top 10 Holders ή Insiders** και κρατάει **ΜΟΝΟ τα καθαρά Διαμάντια** με 1-Click Copy CA."
    )

    e1, e2, e3, e4 = st.columns(4)
    with e1:
        eh_max_age_h = st.slider("Max Ηλικία (ώρες)", 6, 168, 72, step=6, key="eh_age")
        eh_min_sells = st.number_input("Min Sells 24h (≥8)", min_value=0, value=8, step=2, key="eh_sells")
    with e2:
        eh_max_top10 = st.slider("Max Top 10 Holders % (RugCheck)", 15, 60, 35, step=5, key="eh_top10")
        eh_max_insiders = st.slider("Max Insiders / Creator %", 0, 25, 10, step=2, key="eh_ins")
    with e3:
        eh_min_score = st.slider("Min Early Score για Διαμάντι", 40, 90, 60, step=5, key="eh_minsc")
        eh_bt_sl = st.selectbox("Stop-Loss (Backtest)", ["No Stop-Loss (Χωρίς SL)", "Tight 20%", "Wide 40%"], key="eh_sl")
    with e4:
        eh_bt_tf = st.selectbox("Backtest Timeframe", ["15m (Post-Bond)", "5m (Fast)", "1h (2-7d)"], key="eh_tf")
        eh_run_btn = st.button("💎 Σάρωση Διαμαντιών (RugCheck)", type="primary", use_container_width=True, key="btn_eh_scan")

    eh_tf_map = {"15m (Post-Bond)": ("minute", 15, 300), "5m (Fast)": ("minute", 5, 300), "1h (2-7d)": ("hour", 1, 200)}
    if eh_run_btn:
        eh_unit, eh_agg, eh_lim = eh_tf_map[eh_bt_tf]
        with st.spinner("Σαρώνω Migrated pools + τρέχω RugCheck/GoPlus Security Audit + Backtest..."):
            m_tokens = fetch_early_migrated_tokens(selected_chains_tuple, limit_per_chain=limit_per_chain)
            eh_rows, eh_store = [], {}
            prog = st.progress(0)

            for idx, t in enumerate(m_tokens):
                if not (t["age_hours"] <= eh_max_age_h and t["market_cap"] >= 30_000 and t["sells_24h"] >= eh_min_sells):
                    prog.progress((idx + 1) / max(1, len(m_tokens)))
                    continue

                # 1. Run RugCheck (SOL) / GoPlus (BSC) automatically!
                safety = fetch_token_safety(t["chain"], t["ca"])
                # 2. Fetch OHLCV & score Early Migrated setup
                df_e = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], timeframe=eh_unit, aggregate=eh_agg, limit=eh_lim)
                wyck = analyze_candles_and_wyckoff(df_e, t["market_cap"], t["price_usd"], ignore_mev_wicks=ignore_mev)
                eh_sc = score_early_migrated_setup(
                    wyck["ath_mc"], t["market_cap"], wyck["drawdown_pct"], wyck["vol_compression_ratio"],
                    t["liquidity_usd"], t["age_hours"], t["buys_24h"], t["sells_24h"], t["vol_24h"],
                )
                # 3. Strict Diamond Gate
                dia = evaluate_early_diamond(
                    eh_sc, safety,
                    max_top10_pct=float(eh_max_top10),
                    max_insiders_pct=float(eh_max_insiders),
                    min_early_score=int(eh_min_score),
                )
                # 4. Zero Look-Ahead Backtest
                bt_r = run_zero_lookahead_backtest(
                    df=df_e, symbol=t["symbol"], current_mc=t["market_cap"], current_price=t["price_usd"],
                    initial_portfolio_usd=portfolio_usd, risk_per_trade_usd=risk_per_trade_usd,
                    strategy_mode="Wave-1 Pullback + Order Flow Absorption",
                    pullback_min_pct=35.0, pullback_max_pct=75.0, sl_mode=eh_bt_sl,
                    moonbag_mode="Trailing Moonbag (-40% από Peak μετά το 5x)",
                    min_ath_mc=60_000.0, max_vol_ratio=0.90,
                    fee_pct=1.0, slippage_pct=2.5, ignore_mev_wicks=ignore_mev, warmup_bars=6, cooldown_bars=4,
                )

                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                eh_store[key] = {"tk": t, "df": df_e, "res": bt_r, "eh_sc": eh_sc, "safety": safety, "dia": dia}
                bm_i = bt_r["metrics"]

                eh_rows.append(
                    {
                        "Coin": key,
                        "Diamond": "💎 YES" if dia["is_diamond"] else "🚫 NO",
                        "Score": dia["diamond_score"],
                        "RugCheck / Safety": dia["safety_badge"],
                        "Top10 %": f"{safety['top10_pct']:.1f}%" if safety.get("ok") else "?",
                        "LP Lock": f"{safety['lp_locked_pct']:.0f}%" if safety.get("ok") else "?",
                        "Stage": eh_sc["stage"],
                        "Current MC": fmt_usd(t["market_cap"]),
                        "DD %": round(wyck["drawdown_pct"], 1),
                        "Age (h)": round(t["age_hours"], 1),
                        "BT PnL ($)": round(bm_i["net_pnl_usd"], 2),
                        "_is_diamond": dia["is_diamond"],
                    }
                )
                prog.progress((idx + 1) / max(1, len(m_tokens)))
            prog.empty()

            st.session_state["eh_df"] = pd.DataFrame(eh_rows)
            st.session_state["eh_store"] = eh_store
            st.session_state["eh_scan_nonce"] = st.session_state.get("eh_scan_nonce", 0) + 1

    eh_df = st.session_state.get("eh_df", pd.DataFrame())
    eh_store = st.session_state.get("eh_store", {})
    eh_nonce = st.session_state.get("eh_scan_nonce", 0)

    if eh_df.empty:
        st.caption("Πάτα **Σάρωση Διαμαντιών (RugCheck)** για να φιλτράρεις μόνο τα ασφαλή, καθαρά Migrated coins.")
    else:
        n_dia = int(eh_df["_is_diamond"].sum())
        k1, k2, k3 = st.columns(3)
        k1.metric("Σύνολο Migrated που ελέγχθηκαν", len(eh_df))
        k2.metric("💎 Καθαρά Διαμάντια (RugCheck PASS)", n_dia)
        k3.metric("🚫 Απορρίφθηκαν (Scam/High Top10/Low Score)", len(eh_df) - n_dia)

        eh_flt = st.radio(
            "Προβολή:",
            ["💎 Μόνο τα Διαμάντια (Strict RugCheck PASS)", "Όλα (Δες και γιατί απορρίφθηκαν τα υπόλοιπα)"],
            horizontal=True,
            key=f"eh_flt_{eh_nonce}",
        )
        view_eh = eh_df[eh_df["_is_diamond"]].copy() if eh_flt.startswith("💎") else eh_df.copy()
        view_eh = view_eh.sort_values(by=["_is_diamond", "Score"], ascending=[False, False]).reset_index(drop=True)
        disp_eh = ["Coin", "Diamond", "Score", "RugCheck / Safety", "Top10 %", "LP Lock", "Stage", "Current MC", "DD %", "Age (h)", "BT PnL ($)"]

        if view_eh.empty:
            st.warning("Δεν πέρασε κανένα coin το αυστηρό RugCheck φίλτρο αυτή τη στιγμή — προστάτευσες το κεφάλαιό σου! Δοκίμασε 'Όλα' για να δεις γιατί κόπηκαν.")
        else:
            sel_eh_key = None
            try:
                ev_eh = st.dataframe(
                    view_eh[disp_eh], use_container_width=True, hide_index=True,
                    on_select="rerun", selection_mode="single-row", key=f"df_eh_{eh_nonce}_{eh_flt}",
                    column_config={
                        "Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d"),
                        "DD %": st.column_config.NumberColumn("DD %", format="-%.1f%%"),
                    },
                )
                srows = ev_eh.selection.rows if ev_eh and hasattr(ev_eh, "selection") else []
                if srows and srows[0] < len(view_eh):
                    sel_eh_key = view_eh.iloc[srows[0]]["Coin"]
            except Exception:
                st.dataframe(view_eh[disp_eh], use_container_width=True, hide_index=True, key=f"df_eh_fb_{eh_nonce}")

            eh_keys = view_eh["Coin"].tolist()
            chosen_eh = st.selectbox("🔎 Επίλεξε Coin για 1-Click Copy CA, RugCheck Report & Backtest:", eh_keys, index=eh_keys.index(sel_eh_key) if sel_eh_key in eh_keys else 0, key=f"sel_eh_{eh_nonce}_{eh_flt}")
            if chosen_eh in eh_store:
                item = eh_store[chosen_eh]
                st.divider()
                render_copy_ca_bar(item["tk"], key_prefix=f"eh_{eh_nonce}")
                st.markdown(f"### {'💎' if item['dia']['is_diamond'] else '🚫'} {item['tk']['symbol']} — **{item['dia']['safety_badge']}**")
                for r_txt in item["dia"]["reasons"]:
                    st.write(r_txt)
                if not item["df"].empty:
                    plot_backtest_journey(item["df"], item["tk"], item["res"], chart_key=f"plt_eh_{eh_nonce}_{chosen_eh}")


# ==============================================================================
# TAB 3: INSPECTOR + ORDER FLOW + 1-CLICK COPY CA
# ==============================================================================
with tab_inspector:
    st.subheader("🔬 Multi-Chain Inspector (SOL + BSC + Robinhood) + Live Order Flow")
    c1, c2, c3 = st.columns([3, 1, 1])
    with c1:
        query_ca = st.text_input("Ticker ή CA (SOL / BSC 0x / Robinhood 0x)", placeholder="π.χ. WIF, BONK, FARTCOIN, CAKE, FLOKI", key="t3_query")
    with c2:
        tf_choice = st.selectbox("Timeframe", ["1d (2022–2026)", "4h (Swing)", "1h (Intraday)", "15m (Scalp)"], key="t3_tf")
    with c3:
        st.write("")
        inspect_btn = st.button("🔎 Search Όλα τα Chains", type="primary", use_container_width=True, key="btn_t3_search")

    if inspect_btn and query_ca:
        with st.spinner("Ψάχνω σε Solana, BSC & Robinhood..."):
            st.session_state["t3_matches"] = search_multi_chain_token(query_ca, selected_chains)

    matches = st.session_state.get("t3_matches", [])
    if matches:
        labels = [f"{m['chain_badge']} {m['symbol']} — {m['name']} (MC: {fmt_usd(m['market_cap'])})" for m in matches]
        sel_idx = st.selectbox("Αποτελέσματα:", range(len(labels)), format_func=lambda i: labels[i], key="t3_sel")
        tok = matches[sel_idx]

        # 1-Click Copy CA right at the top!
        render_copy_ca_bar(tok, key_prefix="t3")

        tf_map = {"1d (2022–2026)": ("day", 1, 1000, True), "4h (Swing)": ("hour", 4, 200, False), "1h (Intraday)": ("hour", 1, 200, False), "15m (Scalp)": ("minute", 15, 200, False)}
        u, a, l, d22 = tf_map[tf_choice]
        df_c = fetch_ohlcv_geckoterminal(tok["gecko_network"], tok["pair_address"], timeframe=u, aggregate=a, limit=l, deep_history_2022=d22)
        wyck = analyze_candles_and_wyckoff(df_c, tok["market_cap"], tok["price_usd"], ignore_mev_wicks=ignore_mev)
        trades_df = fetch_pool_trades_geckoterminal(tok["gecko_network"], tok["pair_address"])
        oflow = analyze_order_flow(trades_df, chain_name=tok["chain"], whale_threshold_usd=whale_threshold, tracked_wallets=tracked_wallets)
        safety = fetch_token_safety(tok["chain"], tok["ca"])
        apex = score_apex_setup(wyck["ath_mc"], tok["market_cap"], wyck["drawdown_pct"], wyck["vol_compression_ratio"], tok["liquidity_usd"], tok["age_days"], tok["buys_24h"], tok["sells_24h"], whale_net_delta_usd=oflow["whale_net_delta_usd"])

        st.markdown(f"### {tok['chain_badge']} {tok['name']} (`{tok['symbol']}`) — **{apex['verdict']}** (APEX {apex['total_score']}/100)")
        st.info(f"**Order Flow Verdict:** {oflow['verdict']}  |  **Whale Net Delta:** {fmt_usd(oflow['whale_net_delta_usd'])}")
        if safety.get("ok"):
            s1, s2, s3, s4, s5 = st.columns(5)
            s1.metric("Top 10 Holders", f"{safety['top10_pct']:.1f}%", safety["source"])
            s2.metric("Insiders / Creator", f"{safety['insiders_pct']:.1f}%")
            s3.metric("LP Locked", f"{safety['lp_locked_pct']:.1f}%")
            s4.metric(safety["safe_flag_1_lbl"], "✅ YES" if safety["safe_flag_1"] else "❌ NO")
            s5.metric(safety["safe_flag_2_lbl"], "✅ YES" if safety["safe_flag_2"] else "❌ NO")

        if oflow["has_data"]:
            oc1, oc2 = st.columns([1.4, 1.2])
            with oc1:
                fig_cvd = go.Figure()
                fig_cvd.add_trace(go.Scatter(x=trades_df["time"], y=trades_df["cvd_usd"], mode="lines", fill="tozeroy", line=dict(color="#00e676" if oflow["net_delta_usd"] >= 0 else "#f85149", width=2)))
                fig_cvd.update_layout(template="plotly_dark", height=260, margin=dict(l=10, r=10, t=30, b=10), title=f"Live On-Chain CVD ({len(trades_df)} Swaps)")
                st.plotly_chart(fig_cvd, use_container_width=True, key="t3_cvd")
            with oc2:
                fig_wr = go.Figure(data=[
                    go.Bar(name="Whale Buys", x=["Whales"], y=[oflow["whale_buys_usd"]], marker_color="#3fb950"),
                    go.Bar(name="Whale Sells", x=["Whales"], y=[oflow["whale_sells_usd"]], marker_color="#f85149"),
                    go.Bar(name="Retail Net", x=["Retail"], y=[oflow["retail_net_delta_usd"]], marker_color="#58a6ff"),
                ])
                fig_wr.update_layout(template="plotly_dark", height=260, barmode="group", margin=dict(l=10, r=10, t=30, b=10), title="Whale vs Retail ($)")
                st.plotly_chart(fig_wr, use_container_width=True, key="t3_wr")


# ==============================================================================
# TAB 4: POSITION SIZER
# ==============================================================================
with tab_manager:
    st.subheader("⚖️ Tyrelle 3-Wave & Moonbag Position Sizer")
    mc_c1, mc_c2, mc_c3 = st.columns(3)
    with mc_c1:
        man_ath = st.number_input("Wave 1 ATH MC ($)", min_value=50_000.0, value=10_000_000.0, step=500_000.0, key="t4_ath")
    with mc_c2:
        man_low = st.number_input("Swing Low MC ($)", min_value=5_000.0, value=200_000.0, step=50_000.0, key="t4_low")
    with mc_c3:
        man_cur = st.number_input("Entry MC ($)", min_value=10_000.0, value=3_500_000.0, step=100_000.0, key="t4_cur")

    man_sl = st.selectbox("Stop-Loss", ["No Stop-Loss (Χωρίς SL — Hold / Zero)", "Tight Stop (20% κάτω από Entry)", "Max Wide Stop (40% κάτω από Entry)"], key="t4_sl")
    man_fibs = compute_fib_levels(man_low, man_ath)
    if man_fibs:
        man_plan = build_trade_plan(portfolio_usd, risk_per_trade_usd, man_fibs, man_cur, "Viral Narrative / Meme", "Market Entry", man_sl)
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Θέση ($)", fmt_usd(man_plan["position_usd"]))
        s2.metric("Stop-Loss", "ΧΩΡΙΣ SL" if man_plan["no_sl"] else fmt_usd(man_plan["sl_mc"]))
        s3.metric("Αναμενόμενο Κέρδος", f"+{fmt_usd(man_plan['expected_profit_usd'])}")
        s4.metric("R:R", f"1:{man_plan['rr_ratio']:.1f}", f"BE WR: {man_plan['breakeven_winrate']:.0f}%")
        st.success(man_plan["mgmt_note"])
        df_tp = pd.DataFrame(man_plan["tps"])
        df_tp["Target MC ($)"] = df_tp["Target MC ($)"].apply(fmt_usd)
        st.dataframe(df_tp, use_container_width=True, hide_index=True, key="t4_tp_df")


# ==============================================================================
# TAB 5: 1000x RUNNER & ERA BACKTEST + 1-CLICK COPY CA
# ==============================================================================
with tab_backtest:
    st.subheader("🧪 1000x Runner & Era Backtest (2022–2026 • Wave-1 Pullback + Order Flow + Moonbag)")
    today = datetime.date.today()
    min_2022 = datetime.date(2022, 1, 1)

    u_c1, u_c2, u_c3 = st.columns([1.8, 1.5, 1.5])
    with u_c1:
        bt_strat = st.selectbox("🧠 Στρατηγική Εισόδου", ["Wave-1 Pullback + Order Flow Absorption", "Classic Fib Sniper (0.618 / 0.786)"], key="t5_strat")
    with u_c2:
        include_historic = st.checkbox("🏆 Συμπερίληψη $100M–$1B Runners", value=True, key="t5_hist")
    with u_c3:
        include_trending = st.checkbox("📡 + Σημερινά Trending Pools", value=True, key="t5_trend")

    scan_mode = st.radio("Τρόπος Σάρωσης", ["📆 Πλήρες Εύρος (2022–2026 / Custom)", "📅 Μία Συγκεκριμένη Ημέρα (Era Snapshot)"], horizontal=True, key="t5_mode")

    d1, d2, d3 = st.columns([1.2, 1.2, 1.6])
    if scan_mode.startswith("📅"):
        with d1:
            era_day = st.date_input("📅 Ημέρα Εποχής", value=datetime.date(2024, 3, 15), min_value=min_2022, max_value=today, key="t5_day")
        with d2:
            era_pad = st.selectbox("Παράθυρο Ανοχής", ["Εβδομάδα (±3d)", "Δεκαπενθήμερο (±7d)", "Ακριβώς (±0d)"], key="t5_pad")
            pad_days = 0 if "±0d" in era_pad else (3 if "±3d" in era_pad else 7)
            bt_start_date = max(min_2022, era_day - datetime.timedelta(days=pad_days))
            bt_end_date = min(today, era_day + datetime.timedelta(days=pad_days))
        with d3:
            bt_tf = st.selectbox("Timeframe", ["1d (Ημερήσιο — Πλήρες 2022–2026)", "4h (έως ~150 ημέρες)", "1h (έως ~40 ημέρες)"], key="t5_tf1")
    else:
        with d1:
            bt_start_date = st.date_input("📅 Από Ημερομηνία", value=datetime.date(2022, 1, 1), min_value=min_2022, max_value=today, key="t5_sdate")
        with d2:
            bt_end_date = st.date_input("📅 Έως Ημερομηνία", value=today, min_value=min_2022, max_value=today, key="t5_edate")
        with d3:
            bt_tf = st.selectbox("Timeframe", ["1d (Ημερήσιο — Πλήρες 2022–2026)", "4h (έως ~150 ημέρες)", "1h (έως ~40 ημέρες)"], key="t5_tf2")
        era_day = bt_start_date

    p1, p2, p3, p4 = st.columns(4)
    with p1:
        pb_range = st.slider("Wave-1 Pullback Range (%)", 20, 85, (35, 75), step=5, key="t5_pbrange")
        bt_entry_fib = st.selectbox("Fib (αν Classic Mode)", ["0.786", "0.618"], key="t5_fib")
    with p2:
        bt_sl_mode = st.selectbox("Stop-Loss Rule", ["No Stop-Loss (Χωρίς SL)", "Wide 40%", "Tight 20%", "Below 0.886 Fib"], key="t5_sl")
        bt_moonbag = st.selectbox(
            "💎 Διαχείριση Moonbag (25%)",
            ["Trailing Moonbag (-40% από Peak μετά το 5x)", "Pure Diamond Moonbag (Hold για $1B / Wave 3)", "Fixed Wave 3 TP (15x / 2.618 Fib)"],
            key="t5_mb",
        )
    with p3:
        bt_min_ath = st.number_input("Min Running ATH MC ($)", min_value=50_000.0, value=500_000.0, step=250_000.0, key="t5_minath")
        bt_max_vol = st.slider("Max Wyckoff Vol Ratio", 0.30, 1.00, 0.85, step=0.05, key="t5_vol")
    with p4:
        bt_fee = st.number_input("GMGN Fee % / side", min_value=0.0, max_value=5.0, value=1.0, step=0.25, key="t5_fee")
        bt_slip = st.number_input("Slippage % / side", min_value=0.0, max_value=15.0, value=2.0, step=0.5, key="t5_slip")

    custom_cas_text = st.text_input("Πρόσθεσε extra Tickers/CAs (με κόμμα)", placeholder="π.χ. TRUMP, PONS, SHIB", key="t5_custom")

    tf_bt_map = {"1d (Ημερήσιο — Πλήρες 2022–2026)": ("day", 1, 1000, True), "4h (έως ~150 ημέρες)": ("hour", 4, 1000, False), "1h (έως ~40 ημέρες)": ("hour", 1, 1000, False)}
    bt_unit, bt_agg, bt_lim, bt_deep22 = tf_bt_map[bt_tf]

    if st.button("🚀 Εκτέλεση 1000x & Era Backtest", type="primary", use_container_width=True, key="btn_t5_run"):
        with st.spinner(f"Σαρώνω $1B Runners & Trending ({bt_start_date} – {bt_end_date})..."):
            tokens, seen = [], set()
            if include_historic:
                for t in fetch_historic_billion_runners(selected_chains_tuple):
                    k = (t["chain"], t["ca"].lower())
                    if k not in seen:
                        tokens.append(t)
                        seen.add(k)
            if include_trending:
                for t in fetch_multi_chain_trending_tokens(selected_chains_tuple, limit_per_chain=5):
                    k = (t["chain"], t["ca"].lower())
                    if k not in seen:
                        tokens.append(t)
                        seen.add(k)
            if custom_cas_text.strip():
                for q in [x.strip() for x in custom_cas_text.split(",") if x.strip()]:
                    found = search_multi_chain_token(q, selected_chains)
                    if found:
                        tk0 = found[0]
                        k = (tk0["chain"], tk0["ca"].lower())
                        if k not in seen:
                            tokens.insert(0, tk0)
                            seen.add(k)

            era_store, era_rows, all_trades = {}, [], []
            total_friction = 0.0
            prog = st.progress(0)

            for idx, tk in enumerate(tokens):
                df_h = fetch_ohlcv_geckoterminal(tk["gecko_network"], tk["pair_address"], timeframe=bt_unit, aggregate=bt_agg, limit=bt_lim, deep_history_2022=bt_deep22)
                r = run_zero_lookahead_backtest(
                    df=df_h, symbol=tk["symbol"], current_mc=tk["market_cap"], current_price=tk["price_usd"],
                    initial_portfolio_usd=portfolio_usd, risk_per_trade_usd=risk_per_trade_usd,
                    strategy_mode=bt_strat, pullback_min_pct=float(pb_range[0]), pullback_max_pct=float(pb_range[1]),
                    entry_fib=bt_entry_fib, sl_mode=bt_sl_mode, moonbag_mode=bt_moonbag,
                    move_sl_be_after_tp1=True, min_ath_mc=bt_min_ath, max_vol_ratio=bt_max_vol,
                    fee_pct=bt_fee, slippage_pct=bt_slip, ignore_mev_wicks=ignore_mev,
                    start_date=bt_start_date, end_date=bt_end_date,
                )
                snap, m = r["era_snapshot"], r["metrics"]
                key = f"{tk['chain_badge']} {tk['symbol']} ({tk['ca'][:6]}…)"
                era_store[key] = {"tk": tk, "df": df_h, "res": r}

                has_sig = len(r["trades"]) > 0
                if has_sig:
                    max_m = max(tr["Max Mult"] for tr in r["trades"])
                    status_lbl = f"🎯 ΝΑΙ ({len(r['trades'])} trades • Peak {max_m:.1f}x)"
                    all_trades.extend(r["trades"])
                    total_friction += m["total_friction_usd"]
                elif snap.get("existed"):
                    max_m = 0.0
                    status_lbl = "⏳ ΟΧΙ (Υπήρχε — Χωρίς Σήμα)"
                else:
                    max_m = 0.0
                    status_lbl = "❌ Δεν υπήρχε τότε"

                era_rows.append(
                    {
                        "Coin": key, "Chain": tk["chain_short"], "Σήμα;": status_lbl,
                        "Peak Mult": f"{max_m:.1f}x" if has_sig else "-",
                        "MC Εποχής": fmt_usd(snap.get("era_mc")) if snap.get("existed") else "-",
                        "Running ATH": fmt_usd(snap.get("running_ath_mc")) if snap.get("existed") else "-",
                        "Λόγος / Κατάσταση": snap.get("reason", ""),
                        "Net PnL ($)": round(m["net_pnl_usd"], 2) if has_sig else 0.0,
                        "Outcome": r["trades"][-1]["Outcome"] if has_sig else "-",
                        "_has_sig": has_sig, "_existed": bool(snap.get("existed")),
                    }
                )
                prog.progress((idx + 1) / max(1, len(tokens)))
            prog.empty()

            st.session_state["v9_era_store"] = era_store
            st.session_state["v9_era_df"] = pd.DataFrame(era_rows)
            st.session_state["v9_all_trades"] = all_trades
            st.session_state["v9_friction"] = total_friction
            st.session_state["v9_era_day"] = era_day
            st.session_state["v9_scan_nonce"] = st.session_state.get("v9_scan_nonce", 0) + 1

    era_df = st.session_state.get("v9_era_df", pd.DataFrame())
    era_store = st.session_state.get("v9_era_store", {})
    all_trades = st.session_state.get("v9_all_trades", [])
    v9_nonce = st.session_state.get("v9_scan_nonce", 0)

    if not era_df.empty:
        n_existed, n_signals = int(era_df["_existed"].sum()), int(era_df["_has_sig"].sum())
        if all_trades:
            tdf_all = pd.DataFrame(all_trades).sort_values("Exit Time").reset_index(drop=True)
            cur_eq, pk_eq, max_dd = portfolio_usd, portfolio_usd, 0.0
            for _, row in tdf_all.iterrows():
                cur_eq += row["PnL ($)"]
                pk_eq = max(pk_eq, cur_eq)
                max_dd = max(max_dd, ((pk_eq - cur_eq) / pk_eq) * 100.0 if pk_eq > 0 else 0.0)
            bm = compute_backtest_metrics(all_trades, portfolio_usd, cur_eq, max_dd, st.session_state.get("v9_friction", 0.0))
        else:
            bm = compute_backtest_metrics([], portfolio_usd, portfolio_usd, 0.0, 0.0)

        b1, b2, b3, b4, b5, b6 = st.columns(6)
        b1.metric("Coins που Σάρωσε", f"{n_existed} / {len(era_df)}")
        b2.metric("Έπιασε Σήμα 🎯", n_signals, f"{bm['total_trades']} trades")
        b3.metric("Win Rate", f"{bm['win_rate']:.1f}%", f"{bm['wins']}W / {bm['losses']}L")
        b4.metric("Net PnL ($)", f"{bm['net_pnl_usd']:+.2f}$", f"{bm['net_roi_pct']:+.1f}%")
        b5.metric("Profit Factor", f"{bm['profit_factor']:.2f}")
        b6.metric("Max Drawdown", f"-{bm['max_dd_pct']:.1f}%")

        flt = st.radio("Φίλτρο:", ["Μόνο όσα έδωσαν Σήμα 🎯", "Όλα όσα υπήρχαν τότε", "Όλα"], horizontal=True, key=f"t5_flt_{v9_nonce}")
        view_df = era_df.copy()
        if flt == "Μόνο όσα έδωσαν Σήμα 🎯":
            view_df = view_df[view_df["_has_sig"]]
        elif flt == "Όλα όσα υπήρχαν τότε":
            view_df = view_df[view_df["_existed"]]

        view_df = view_df.sort_values(by=["_has_sig", "Net PnL ($)"], ascending=[False, False]).reset_index(drop=True)
        disp_cols = ["Coin", "Chain", "Σήμα;", "Peak Mult", "MC Εποχής", "Running ATH", "Λόγος / Κατάσταση", "Net PnL ($)", "Outcome"]

        if not view_df.empty:
            selected_key = None
            try:
                ev = st.dataframe(view_df[disp_cols], use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row", key=f"t5_df_{v9_nonce}_{flt}")
                sel_rows = ev.selection.rows if ev and hasattr(ev, "selection") else []
                if sel_rows and sel_rows[0] < len(view_df):
                    selected_key = view_df.iloc[sel_rows[0]]["Coin"]
            except Exception:
                st.dataframe(view_df[disp_cols], use_container_width=True, hide_index=True, key=f"t5_dffb_{v9_nonce}")

            keys_list = view_df["Coin"].tolist()
            chosen_key = st.selectbox("🔎 Πάτα στον πίνακα ή επίλεξε Coin:", keys_list, index=keys_list.index(selected_key) if selected_key in keys_list else 0, key=f"t5_sel_{v9_nonce}_{flt}")

            if chosen_key in era_store:
                item = era_store[chosen_key]
                tk_sel, df_sel, res_sel = item["tk"], item["df"], item["res"]
                st.divider()
                render_copy_ca_bar(tk_sel, key_prefix=f"t5_{v9_nonce}")
                if not df_sel.empty:
                    plot_backtest_journey(df_sel, tk_sel, res_sel, chart_key=f"plt_t5_{v9_nonce}_{chosen_key}", highlight_date=st.session_state.get("v9_era_day"))
                if res_sel["trades"]:
                    tdf_c = pd.DataFrame(res_sel["trades"]).drop(columns=["_fibs_mc"], errors="ignore")
                    for col in ["ATH MC ($)", "Entry MC ($)", "Peak MC ($)", "Exit MC ($)", "SL MC ($)"]:
                        if col in tdf_c.columns:
                            tdf_c[col] = tdf_c[col].apply(lambda v: "ΧΩΡΙΣ SL" if (col == "SL MC ($)" and v == 0) else fmt_usd(v))
                    st.dataframe(tdf_c, use_container_width=True, hide_index=True, key=f"t5_log_{v9_nonce}")
                else:
                    st.info(f"ℹ️ **Γιατί δεν έδωσε σήμα:** {res_sel['era_snapshot'].get('reason', '')}")


# ==============================================================================
# TAB 6: LIQUIDATE.FUN SPOT RADAR
# ==============================================================================
with tab_liquidate:
    st.subheader("🔥 Liquidate.fun — Macro Liquidation Heatmap & Spot Buy Alert Radar")
    col_r1, col_r2 = st.columns([1.3, 1])
    with col_r1:
        if st.button("🔄 Ανανέωση Majors Radar", key="btn_t6_radar"):
            st.cache_data.clear()
        df_rad = fetch_majors_spot_radar()
        if not df_rad.empty:
            st.dataframe(df_rad, use_container_width=True, hide_index=True, key="df_t6_rad")
    with col_r2:
        lf_swept = st.checkbox("Χτυπήθηκε Long Liquidation Cluster;", value=True, key="lf_sw")
        lf_cov = st.number_input("Covered Ratio (liquidate.fun)", min_value=0.1, max_value=5.0, value=1.15, step=0.05, key="lf_cov")
        lf_spot = st.checkbox("Spot Order Flow θετικό;", value=True, key="lf_sp")
        lf_cb = st.checkbox("Coinbase Premium θετικό;", value=False, key="lf_cb")
        lf_wall = st.checkbox("Sandbag Buy Wall ($8M+) από κάτω;", value=True, key="lf_wall")
        lf_fund = st.checkbox("Funding αρνητικό / χαμηλό;", value=True, key="lf_fund")
        lf_res = evaluate_liquidate_fun_signal(lf_swept, lf_cov, lf_spot, lf_cb, lf_wall, lf_fund)
        st.metric("Spot Buy Score", f"{lf_res['score']} / 100", lf_res["verdict"])

    st.divider()
    st.link_button("↗️ Άνοιγμα Liquidate.fun (Full Screen)", "https://liquidate.fun/")
    components.iframe("https://liquidate.fun/", height=760, scrolling=True)
