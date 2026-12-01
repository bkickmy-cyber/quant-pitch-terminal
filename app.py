import datetime
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from chains_config import CHAINS
from data_engine import (
    get_native_prices_usd,
    fetch_multi_chain_trending_tokens,
    fetch_early_migrated_tokens,
    search_multi_chain_token,
    fetch_ohlcv_geckoterminal,
)
from apex_engine import (
    compute_fib_levels,
    analyze_candles_and_wyckoff,
    score_early_migrated_setup,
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
    page_title="TYRELLE MULTI-CHAIN APEX TERMINAL v5",
    page_icon="🎯",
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
            ("ATH (1.00)", "ath", "#f0883e", "dot"),
            ("Fib 0.618", "fib_618", "#3fb950", "dash"),
            ("Fib 0.786", "fib_786", "#00e676", "solid"),
            ("Fib 0.886", "fib_886", "#f85149", "dot"),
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
        template="plotly_dark", height=660, xaxis_rangeslider_visible=False,
        margin=dict(l=10, r=10, t=35, b=10),
        title=f"📈 {tk['chain_badge']} {tk['symbol']} — Πορεία & Σήματα (Zero Look-Ahead)",
    )
    st.plotly_chart(fig, use_container_width=True, key=chart_key)


native_px = get_native_prices_usd()

with st.sidebar:
    st.title("🎯 TYRELLE APEX v5")
    st.caption(f"SOL ≈ ${native_px['SOL']:.0f} • BNB ≈ ${native_px['BNB']:.0f}")
    st.divider()

    st.subheader("🌐 Ενεργά Δίκτυα (All Together)")
    selected_chains = st.multiselect(
        "Επίλεξε Chains",
        list(CHAINS.keys()),
        default=list(CHAINS.keys()),
        key="sb_chains",
    )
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

st.title("🎯 TYRELLE MULTI-CHAIN APEX TERMINAL v5")
st.caption("SOL • BSC • Robinhood — Live Scanner • Early Migrated Hunter (+Backtest) • Order Flow • Era Backtest 2022 • Liquidate.fun Spot Radar")

tab_scanner, tab_early, tab_inspector, tab_manager, tab_backtest, tab_liquidate = st.tabs(
    [
        "📡 1. Live Scanner",
        "🐣 2. Early Hunter (Migrated + Backtest)",
        "🔬 3. Inspector + Order Flow",
        "⚖️ 4. Position Sizer",
        "🧪 5. Era Backtest (από 2022)",
        "🔥 6. Liquidate.fun Spot Radar",
    ]
)

# ==============================================================================
# TAB 1: MULTI-CHAIN LIVE SCANNER (MANUAL TRIGGER — NO API WASTE ON LOAD!)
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
                "Mid-Cap Fib Runners (ATH $3M–$10M)",
                "Meta Setters / High-Cap (ATH $10M+)",
            ],
            key="t1_preset",
        )
    with sc3:
        st.info(f"Chains: **{', '.join(selected_chains)}** (Rate-Limit Safe)")

    if run_scan:
        with st.spinner(f"Σαρώνω live pools σε {', '.join(selected_chains)}..."):
            tokens = fetch_multi_chain_trending_tokens(selected_chains_tuple, limit_per_chain=limit_per_chain)
            rows = []
            prog = st.progress(0)
            for idx, t in enumerate(tokens):
                df_c = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], timeframe="hour", aggregate=4, limit=120)
                if df_c.empty:
                    df_c = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], timeframe="hour", aggregate=1, limit=120)
                wyck = analyze_candles_and_wyckoff(df_c, t["market_cap"], t["price_usd"], ignore_mev_wicks=ignore_mev)
                ath_mc, dd, vr = wyck["ath_mc"], wyck["drawdown_pct"], wyck["vol_compression_ratio"]

                if preset == "Wave 1 Hunter (1-5 ημερών, MC ≥ $100K)":
                    if not (0.5 <= t["age_days"] <= 7 and t["market_cap"] >= 100_000 and ath_mc >= 800_000):
                        prog.progress((idx + 1) / max(1, len(tokens)))
                        continue
                elif preset == "Mid-Cap Fib Runners (ATH $3M–$10M)":
                    if not (3_000_000 <= ath_mc <= 12_000_000 and t["market_cap"] >= 100_000):
                        prog.progress((idx + 1) / max(1, len(tokens)))
                        continue
                elif preset == "Meta Setters / High-Cap (ATH $10M+)":
                    if not (ath_mc >= 10_000_000):
                        prog.progress((idx + 1) / max(1, len(tokens)))
                        continue

                apex = score_apex_setup(
                    ath_mc=ath_mc, current_mc=t["market_cap"], drawdown_pct=dd,
                    vol_compression_ratio=vr, liquidity_usd=t["liquidity_usd"],
                    age_days=t["age_days"], buys_24h=t["buys_24h"], sells_24h=t["sells_24h"],
                )
                fibs = wyck.get("fibs_mc", {})
                rows.append(
                    {
                        "Chain": t["chain_badge"],
                        "Symbol": t["symbol"],
                        "APEX Score": apex["total_score"],
                        "Verdict": apex["verdict"],
                        "Current MC": fmt_usd(t["market_cap"]),
                        "ATH MC": fmt_usd(ath_mc),
                        "Drawdown %": round(dd, 1),
                        "Fib 0.618": fmt_usd(fibs.get("fib_618", 0)),
                        "Fib 0.786": fmt_usd(fibs.get("fib_786", 0)),
                        "TP 1.618": fmt_usd(fibs.get("ext_1618", 0)),
                        "Vol Ratio": f"{vr*100:.0f}%",
                        "Age (d)": round(t["age_days"], 1),
                        "GMGN": t["gmgn_url"],
                        "Nansen": t["nansen_url"],
                        "CA": t["ca"],
                    }
                )
                prog.progress((idx + 1) / max(1, len(tokens)))
            prog.empty()
            st.session_state["t1_scan_df"] = pd.DataFrame(rows)

    scan_df = st.session_state.get("t1_scan_df", pd.DataFrame())
    if scan_df.empty:
        st.caption("Πάτα **Σάρωση Όλων των Chains** για να φέρεις τα live APEX setups.")
    else:
        scan_df = scan_df.sort_values(by="APEX Score", ascending=False).reset_index(drop=True)
        st.dataframe(
            scan_df, use_container_width=True, hide_index=True, key="df_t1",
            column_config={
                "APEX Score": st.column_config.ProgressColumn("APEX Score", min_value=0, max_value=100, format="%d"),
                "Drawdown %": st.column_config.NumberColumn("Drawdown %", format="-%.1f%%"),
                "GMGN": st.column_config.LinkColumn("GMGN", display_text="Open GMGN"),
                "Nansen": st.column_config.LinkColumn("Nansen AI", display_text="Nansen"),
            },
        )


# ==============================================================================
# TAB 2: EARLY HUNTER (MIGRATED / POST-BOND COINS + ZERO LOOK-AHEAD BACKTEST)
# ==============================================================================
with tab_early:
    st.subheader("🐣 Early Hunter — Migrated / Post-Bond Scanner & Backtest (Κανόνας Tyrelle)")
    st.info(
        "Ο Tyrelle αγνοεί τα New Pairs (<1% κάνει bond) και χτυπάει τα **Migrated / Post-Bond** coins μόλις ολοκληρώσουν το **1ο bundle selloff** "
        "(πτώση 55%–80% σε 5m/15m κεριά, με **≥8 sells** για να μην είναι honeypot και ρευστότητα ≥$15K). "
        "Εδώ σαρώνεις live τα Migrated και τρέχεις **άμεσο Zero Look-Ahead Backtest** πάνω τους."
    )

    e1, e2, e3, e4 = st.columns(4)
    with e1:
        eh_max_age_h = st.slider("Max Ηλικία (ώρες)", 6, 168, 72, step=6, key="eh_age")
        eh_min_sells = st.number_input("Min Sells 24h (Tyrelle ≥8)", min_value=0, value=8, step=2, key="eh_sells")
    with e2:
        eh_min_mc = st.number_input("Min MC ($)", min_value=20_000.0, value=40_000.0, step=10_000.0, key="eh_minmc")
        eh_max_mc = st.number_input("Max MC ($)", min_value=100_000.0, value=5_000_000.0, step=250_000.0, key="eh_maxmc")
    with e3:
        eh_bt_tf = st.selectbox("Backtest Timeframe (Early)", ["15m (Post-Bond Swing)", "5m (Fast Migrated)", "1h (2-7 Days)"], key="eh_tf")
        eh_bt_fib = st.selectbox("Limit Entry Fib", ["0.786", "0.618"], key="eh_fib")
    with e4:
        eh_bt_sl = st.selectbox("Stop-Loss Rule", ["Tight 20%", "Below 0.886 Fib", "Wide 40%", "No Stop-Loss (Χωρίς SL)"], key="eh_sl")
        eh_run_btn = st.button("🐣 Σάρωση Migrated + Backtest", type="primary", use_container_width=True, key="btn_eh_scan")

    eh_tf_map = {
        "15m (Post-Bond Swing)": ("minute", 15, 300),
        "5m (Fast Migrated)": ("minute", 5, 300),
        "1h (2-7 Days)": ("hour", 1, 200),
    }

    if eh_run_btn:
        eh_unit, eh_agg, eh_lim = eh_tf_map[eh_bt_tf]
        with st.spinner(f"Σαρώνω Migrated / Post-Bond pools σε {', '.join(selected_chains)} + τρέχω Zero Look-Ahead Backtest..."):
            m_tokens = fetch_early_migrated_tokens(selected_chains_tuple, limit_per_chain=limit_per_chain)
            eh_rows = []
            eh_store = {}
            eh_all_trades = []
            prog = st.progress(0)

            for idx, t in enumerate(m_tokens):
                if not (t["age_hours"] <= eh_max_age_h and eh_min_mc <= t["market_cap"] <= eh_max_mc and t["sells_24h"] >= eh_min_sells):
                    prog.progress((idx + 1) / max(1, len(m_tokens)))
                    continue

                df_e = fetch_ohlcv_geckoterminal(t["gecko_network"], t["pair_address"], timeframe=eh_unit, aggregate=eh_agg, limit=eh_lim)
                wyck = analyze_candles_and_wyckoff(df_e, t["market_cap"], t["price_usd"], ignore_mev_wicks=ignore_mev)
                eh_sc = score_early_migrated_setup(
                    ath_mc=wyck["ath_mc"], current_mc=t["market_cap"], drawdown_pct=wyck["drawdown_pct"],
                    vol_compression_ratio=wyck["vol_compression_ratio"], liquidity_usd=t["liquidity_usd"],
                    age_hours=t["age_hours"], buys_24h=t["buys_24h"], sells_24h=t["sells_24h"], vol_24h=t["vol_24h"],
                )
                bt_r = run_zero_lookahead_backtest(
                    df=df_e, symbol=t["symbol"], current_mc=t["market_cap"], current_price=t["price_usd"],
                    initial_portfolio_usd=portfolio_usd, risk_per_trade_usd=risk_per_trade_usd,
                    entry_fib=eh_bt_fib, sl_mode=eh_bt_sl, move_sl_be_after_tp1=True,
                    min_ath_mc=max(60_000.0, eh_min_mc * 1.5), max_vol_ratio=0.80,
                    fee_pct=1.0, slippage_pct=2.5, ignore_mev_wicks=ignore_mev, warmup_bars=6, cooldown_bars=4,
                )
                key = f"{t['chain_badge']} {t['symbol']} ({t['ca'][:6]}…)"
                eh_store[key] = {"tk": t, "df": df_e, "res": bt_r, "eh_sc": eh_sc}
                eh_all_trades.extend(bt_r["trades"])
                bm_i = bt_r["metrics"]
                fibs = wyck.get("fibs_mc", {})

                eh_rows.append(
                    {
                        "Coin": key,
                        "Early Score": eh_sc["score"],
                        "Stage": eh_sc["stage"],
                        "Current MC": fmt_usd(t["market_cap"]),
                        "1st ATH": fmt_usd(wyck["ath_mc"]),
                        "DD %": round(wyck["drawdown_pct"], 1),
                        "Fib 0.618": fmt_usd(fibs.get("fib_618", 0)),
                        "Fib 0.786": fmt_usd(fibs.get("fib_786", 0)),
                        "Age (h)": round(t["age_hours"], 1),
                        "BT Trades": bm_i["total_trades"],
                        "BT PnL ($)": round(bm_i["net_pnl_usd"], 2),
                        "GMGN": t["gmgn_url"],
                    }
                )
                prog.progress((idx + 1) / max(1, len(m_tokens)))
            prog.empty()

            st.session_state["eh_df"] = pd.DataFrame(eh_rows)
            st.session_state["eh_store"] = eh_store
            st.session_state["eh_all_trades"] = eh_all_trades
            st.session_state["eh_scan_nonce"] = st.session_state.get("eh_scan_nonce", 0) + 1

    eh_df = st.session_state.get("eh_df", pd.DataFrame())
    eh_store = st.session_state.get("eh_store", {})
    if eh_df.empty:
        st.caption("Πάτα **Σάρωση Migrated + Backtest** για να βρεις φρέσκα Post-Bond coins & τα ιστορικά τους σήματα.")
    else:
        eh_trades = st.session_state.get("eh_all_trades", [])
        ebm = compute_backtest_metrics(eh_trades, portfolio_usd, portfolio_usd + sum(t["PnL ($)"] for t in eh_trades), 0.0, 0.0)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Migrated Coins", len(eh_df))
        k2.metric("Early BT Trades", ebm["total_trades"], f"{ebm['wins']}W / {ebm['losses']}L")
        k3.metric("Early BT Win Rate", f"{ebm['win_rate']:.1f}%")
        k4.metric("Early BT Net PnL", f"{ebm['net_pnl_usd']:+.2f}$", f"PF: {ebm['profit_factor']:.2f}")

        eh_sorted = eh_df.sort_values(by="Early Score", ascending=False).reset_index(drop=True)
        eh_nonce = st.session_state.get("eh_scan_nonce", 0)
        sel_eh_key = None
        try:
            ev_eh = st.dataframe(
                eh_sorted, use_container_width=True, hide_index=True,
                on_select="rerun", selection_mode="single-row",
                key=f"df_eh_{eh_nonce}",
                column_config={
                    "Early Score": st.column_config.ProgressColumn("Early Score", min_value=0, max_value=100, format="%d"),
                    "DD %": st.column_config.NumberColumn("DD %", format="-%.1f%%"),
                    "GMGN": st.column_config.LinkColumn("GMGN", display_text="Open GMGN"),
                },
            )
            srows = ev_eh.selection.rows if ev_eh and hasattr(ev_eh, "selection") else []
            if srows and srows[0] < len(eh_sorted):
                sel_eh_key = eh_sorted.iloc[srows[0]]["Coin"]
        except Exception:
            st.dataframe(eh_sorted, use_container_width=True, hide_index=True, key=f"df_eh_fb_{eh_nonce}")

        eh_keys = eh_sorted["Coin"].tolist()
        eh_idx = eh_keys.index(sel_eh_key) if sel_eh_key in eh_keys else 0
        chosen_eh = st.selectbox("🔎 Επίλεξε Migrated Coin για προβολή πορείας & Backtest:", eh_keys, index=eh_idx, key=f"sel_eh_{eh_nonce}")
        if chosen_eh in eh_store:
            item = eh_store[chosen_eh]
            st.markdown(f"### 🐣 {item['tk']['chain_badge']} {item['tk']['symbol']} — **{item['eh_sc']['verdict']}**")
            for r_txt in item["eh_sc"]["reasons"]:
                st.write(r_txt)
            if not item["df"].empty:
                plot_backtest_journey(item["df"], item["tk"], item["res"], chart_key=f"plt_eh_{eh_nonce}_{chosen_eh}")
            if item["res"]["trades"]:
                tdf_e = pd.DataFrame(item["res"]["trades"]).drop(columns=["_fibs_mc"], errors="ignore")
                for col in ["ATH MC ($)", "Entry MC ($)", "Exit MC ($)", "SL MC ($)"]:
                    if col in tdf_e.columns:
                        tdf_e[col] = tdf_e[col].apply(lambda v: "ΧΩΡΙΣ SL" if (col == "SL MC ($)" and v == 0) else fmt_usd(v))
                st.dataframe(tdf_e, use_container_width=True, hide_index=True, key=f"tlog_eh_{eh_nonce}")


# ==============================================================================
# TAB 3: MULTI-CHAIN INSPECTOR + LIVE ORDER FLOW
# ==============================================================================
with tab_inspector:
    st.subheader("🔬 Multi-Chain Inspector (SOL + BSC + Robinhood) + Live Order Flow")
    c1, c2, c3 = st.columns([3, 1, 1])
    with c1:
        query_ca = st.text_input("Βάλε Ticker ή CA (Solana / BSC 0x / Robinhood 0x)", placeholder="π.χ. WIF, CAKE, PONS", key="t3_query")
    with c2:
        tf_choice = st.selectbox("Timeframe", ["1d (2022–2026)", "4h (Swing)", "1h (Intraday)", "15m (Scalp)"], key="t3_tf")
    with c3:
        st.write("")
        inspect_btn = st.button("🔎 Search Όλα τα Chains", type="primary", use_container_width=True, key="btn_t3_search")

    c_sm1, c_sm2, c_sm3 = st.columns(3)
    with c_sm1:
        sm_status = st.selectbox(
            "Manual Override (Nansen AI)",
            ["Neutral / Unchecked", "Accumulating (Nansen Green / Divergence)", "Holding Strong (No Major Outflows)", "Distributing / Exiting (Nansen Red)"],
            key="t3_sm",
        )
    with c_sm2:
        fits_meta = st.checkbox("Ταιριάζει με το τρέχον $20M+ Meta;", value=True, key="t3_meta")
    with c_sm3:
        play_type = st.selectbox("Κατηγορία Play", ["Viral Narrative / Meme", "Tech / Launchpad / Stock-Paired / Altcoin", "Tweet / Small Trend"], key="t3_play")

    if inspect_btn and query_ca:
        with st.spinner("Ψάχνω ταυτόχρονα σε Solana, BSC & Robinhood Chain..."):
            matches = search_multi_chain_token(query_ca, selected_chains)
            if not matches:
                st.error("Δεν βρέθηκε token στα επιλεγμένα chains.")
                st.session_state["t3_matches"] = []
            else:
                st.session_state["t3_matches"] = matches

    matches = st.session_state.get("t3_matches", [])
    if matches:
        labels = [f"{m['chain_badge']} {m['symbol']} — {m['name']} (MC: {fmt_usd(m['market_cap'])}, Liq: {fmt_usd(m['liquidity_usd'])})" for m in matches]
        sel_idx = st.selectbox("Αποτελέσματα Search:", range(len(labels)), format_func=lambda i: labels[i], key="t3_sel_match")
        tok = matches[sel_idx]

        tf_map = {
            "1d (2022–2026)": ("day", 1, 1000, True),
            "4h (Swing)": ("hour", 4, 200, False),
            "1h (Intraday)": ("hour", 1, 200, False),
            "15m (Scalp)": ("minute", 15, 200, False),
        }
        tf_unit, tf_agg, tf_lim, deep_22 = tf_map[tf_choice]
        df_c = fetch_ohlcv_geckoterminal(tok["gecko_network"], tok["pair_address"], timeframe=tf_unit, aggregate=tf_agg, limit=tf_lim, deep_history_2022=deep_22)
        wyck = analyze_candles_and_wyckoff(df_c, tok["market_cap"], tok["price_usd"], ignore_mev_wicks=ignore_mev)
        trades_df = fetch_pool_trades_geckoterminal(tok["gecko_network"], tok["pair_address"])
        oflow = analyze_order_flow(trades_df, chain_name=tok["chain"], whale_threshold_usd=whale_threshold, tracked_wallets=tracked_wallets)
        safety = fetch_token_safety(tok["chain"], tok["ca"])

        apex = score_apex_setup(
            ath_mc=wyck["ath_mc"], current_mc=tok["market_cap"], drawdown_pct=wyck["drawdown_pct"],
            vol_compression_ratio=wyck["vol_compression_ratio"], liquidity_usd=tok["liquidity_usd"],
            age_days=tok["age_days"], buys_24h=tok["buys_24h"], sells_24h=tok["sells_24h"],
            smart_money_status=sm_status, fits_meta=fits_meta, whale_net_delta_usd=oflow["whale_net_delta_usd"],
        )

        st.markdown(f"### {tok['chain_badge']} {tok['name']} (`{tok['symbol']}`) — **{apex['verdict']}**")
        l1, l2, l3, l4 = st.columns(4)
        l1.link_button("🟢 GMGN", tok["gmgn_url"], use_container_width=True)
        l2.link_button("🔵 Nansen AI", tok["nansen_url"], use_container_width=True)
        l3.link_button("📊 DexScreener", tok["dexscreener_url"], use_container_width=True)
        l4.metric("APEX Score", f"{apex['total_score']} / 100", apex["zone_label"])

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Current MC", fmt_usd(tok["market_cap"]), f"{tok['chg_24h']:+.1f}% (24h)")
        k2.metric("True ATH MC", fmt_usd(wyck["ath_mc"]), f"-{wyck['drawdown_pct']:.1f}% από ATH")
        k3.metric("Liquidity", fmt_usd(tok["liquidity_usd"]), f"Age: {tok['age_days']:.1f}d")
        k4.metric("Whale Net Delta", fmt_usd(oflow["whale_net_delta_usd"]), f"{oflow['whale_count']} whale swaps")
        k5.metric("Buy Pressure", f"{oflow['buy_pressure_pct']:.1f}%", fmt_usd(oflow["net_delta_usd"]))

        st.info(f"**Order Flow Verdict:** {oflow['verdict']}")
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

        if wyck.get("fibs_mc"):
            st.divider()
            m1, m2 = st.columns(2)
            with m1:
                entry_style = st.selectbox("Στυλ Εισόδου", ["Ladder (40% @ 0.618 + 60% @ 0.786)", "Single Entry @ 0.618", "Sniper Entry @ 0.786", "Market Entry (Τρέχουσα Τιμή)"], key="t3_e")
            with m2:
                sl_mode = st.selectbox("Stop-Loss", ["Tight Stop (20% κάτω από Entry)", "Structural Stop (Κάτω από Fib 0.886)", "Max Wide Stop (40% κάτω από Entry)", "No Stop-Loss (Χωρίς SL — Hold / Zero)"], key="t3_sl")
            plan = build_trade_plan(portfolio_usd, risk_per_trade_usd, wyck["fibs_mc"], tok["market_cap"], play_type, entry_style, sl_mode)
            p1, p2, p3, p4 = st.columns(4)
            p1.metric("Θέση ($)", fmt_usd(plan["position_usd"]))
            p2.metric("Entry (MC)", fmt_usd(plan["avg_entry_mc"]), "ΧΩΡΙΣ SL" if plan["no_sl"] else f"SL: {fmt_usd(plan['sl_mc'])}")
            p3.metric("Αναμενόμενο Κέρδος", f"+{fmt_usd(plan['expected_profit_usd'])}", f"{plan['weighted_mult']:.2f}x")
            p4.metric("R:R", f"1 : {plan['rr_ratio']:.1f}", f"BE WR: {plan['breakeven_winrate']:.0f}%")
            st.success(plan["mgmt_note"])


# ==============================================================================
# TAB 4: POSITION SIZER
# ==============================================================================
with tab_manager:
    st.subheader("⚖️ Υπολογιστής Fibonacci & Διαχείρισης Θέσης (με επιλογή Χωρίς SL)")
    mc_c1, mc_c2, mc_c3 = st.columns(3)
    with mc_c1:
        man_ath = st.number_input("ATH Market Cap ($)", min_value=50_000.0, value=10_000_000.0, step=500_000.0, key="t4_ath")
    with mc_c2:
        man_low = st.number_input("Swing Low Market Cap ($)", min_value=5_000.0, value=200_000.0, step=50_000.0, key="t4_low")
    with mc_c3:
        man_cur = st.number_input("Τρέχον Market Cap ($)", min_value=10_000.0, value=2_500_000.0, step=100_000.0, key="t4_cur")

    man_play = st.selectbox("Τύπος Play", ["Viral Narrative / Meme", "Tech / Launchpad / Stock-Paired / Altcoin", "Tweet / Small Trend"], key="t4_play")
    man_entry = st.selectbox("Είσοδος", ["Ladder (40% @ 0.618 + 60% @ 0.786)", "Single Entry @ 0.618", "Sniper Entry @ 0.786", "Market Entry (Τρέχουσα Τιμή)"], key="t4_entry")
    man_sl = st.selectbox("Stop-Loss", ["Tight Stop (20% κάτω από Entry)", "Structural Stop (Κάτω από Fib 0.886)", "Max Wide Stop (40% κάτω από Entry)", "No Stop-Loss (Χωρίς SL — Hold / Zero)"], key="t4_sl")

    man_fibs = compute_fib_levels(man_low, man_ath)
    if man_fibs:
        man_plan = build_trade_plan(portfolio_usd, risk_per_trade_usd, man_fibs, man_cur, man_play, man_entry, man_sl)
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Fib 0.618", fmt_usd(man_fibs["fib_618"]))
        r2.metric("Fib 0.786", fmt_usd(man_fibs["fib_786"]))
        r3.metric("Fib 0.886", fmt_usd(man_fibs["fib_886"]))
        r4.metric("Fib 1.618 (TP)", fmt_usd(man_fibs["ext_1618"]))
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Μέγεθος Θέσης", fmt_usd(man_plan["position_usd"]))
        s2.metric("Stop-Loss", "ΧΩΡΙΣ SL" if man_plan["no_sl"] else fmt_usd(man_plan["sl_mc"]))
        s3.metric("Αναμενόμενο Κέρδος", f"+{fmt_usd(man_plan['expected_profit_usd'])}")
        s4.metric("R:R", f"1:{man_plan['rr_ratio']:.1f}", f"BE WR: {man_plan['breakeven_winrate']:.0f}%")


# ==============================================================================
# TAB 5: ERA SCANNER & TIME MACHINE BACKTEST (FIXED 2ND CLICK + NONCE RESET!)
# ==============================================================================
with tab_backtest:
    st.subheader("🧪 Era Scanner & Time Machine Backtest (SOL + BSC + Robinhood • από 2022)")
    today = datetime.date.today()
    min_2022 = datetime.date(2022, 1, 1)

    scan_mode = st.radio("Τρόπος Σάρωσης Εποχής", ["📅 Μία Συγκεκριμένη Ημέρα (Era Snapshot)", "📆 Εύρος Ημερομηνιών (Από – Έως)"], horizontal=True, key="t5_mode")

    d1, d2, d3 = st.columns([1.3, 1.3, 1.6])
    if scan_mode.startswith("📅"):
        with d1:
            era_day = st.date_input("📅 Ημέρα Εποχής (από 2022)", value=today - datetime.timedelta(days=14), min_value=min_2022, max_value=today, key="t5_day")
        with d2:
            era_pad = st.selectbox("Παράθυρο Ανοχής", ["Ακριβώς εκείνη τη μέρα (±0d)", "Εβδομάδα εποχής (±3d)", "Δεκαπενθήμερο (±7d)"], key="t5_pad")
            pad_days = 0 if "±0d" in era_pad else (3 if "±3d" in era_pad else 7)
            bt_start_date = max(min_2022, era_day - datetime.timedelta(days=pad_days))
            bt_end_date = min(today, era_day + datetime.timedelta(days=pad_days))
        with d3:
            bt_tf = st.selectbox("Timeframe", ["1d (Ημερήσιο — Πλήρες 2022–2026)", "4h (έως ~150 ημέρες)", "1h (έως ~40 ημέρες)"], key="t5_tf1")
    else:
        with d1:
            bt_start_date = st.date_input("📅 Από Ημερομηνία", value=datetime.date(2024, 1, 1), min_value=min_2022, max_value=today, key="t5_sdate")
        with d2:
            bt_end_date = st.date_input("📅 Έως Ημερομηνία", value=today, min_value=min_2022, max_value=today, key="t5_edate")
        with d3:
            bt_tf = st.selectbox("Timeframe", ["1d (Ημερήσιο — Πλήρες 2022–2026)", "4h (έως ~150 ημέρες)", "1h (έως ~40 ημέρες)"], key="t5_tf2")
        era_day = bt_start_date

    p1, p2, p3, p4 = st.columns(4)
    with p1:
        bt_entry_fib = st.selectbox("Limit Entry Fib", ["0.786", "0.618"], key="t5_fib")
        bt_sl_mode = st.selectbox("Stop-Loss Rule", ["Tight 20%", "Below 0.886 Fib", "Wide 40%", "No Stop-Loss (Χωρίς SL)"], key="t5_sl")
    with p2:
        bt_min_ath = st.number_input("Min Running ATH MC ($)", min_value=50_000.0, value=500_000.0, step=250_000.0, key="t5_minath")
        bt_max_vol = st.slider("Max Wyckoff Vol Ratio", 0.20, 1.00, 0.75, step=0.05, key="t5_vol")
    with p3:
        bt_fee = st.number_input("GMGN Fee % / side", min_value=0.0, max_value=5.0, value=1.0, step=0.25, key="t5_fee")
        bt_slip = st.number_input("Slippage % / side", min_value=0.0, max_value=15.0, value=2.0, step=0.5, key="t5_slip")
    with p4:
        bt_be_tp1 = st.checkbox("SL σε Breakeven μετά το TP1", value=True, disabled=("Χωρίς SL" in bt_sl_mode), key="t5_be")
        bt_per_chain = st.slider("Coins ανά Chain", 3, 12, 6, key="t5_n")

    custom_cas_text = st.text_input("Πρόσθεσε Tickers/CAs (π.χ. BONK, WIF, FLOKI, CAKE, PONS)", placeholder="π.χ. BONK, WIF, FLOKI, CAKE", key="t5_custom")

    tf_bt_map = {
        "1d (Ημερήσιο — Πλήρες 2022–2026)": ("day", 1, 1000, True),
        "4h (έως ~150 ημέρες)": ("hour", 4, 1000, False),
        "1h (έως ~40 ημέρες)": ("hour", 1, 1000, False),
    }
    bt_unit, bt_agg, bt_lim, bt_deep22 = tf_bt_map[bt_tf]

    if st.button("🚀 Εκτέλεση Σάρωσης Εποχής (All Selected Chains)", type="primary", use_container_width=True, key="btn_t5_run"):
        with st.spinner(f"Σαρώνω {', '.join(selected_chains)} ({bt_start_date} – {bt_end_date}) με προστασία rate-limit..."):
            tokens = fetch_multi_chain_trending_tokens(selected_chains_tuple, limit_per_chain=bt_per_chain)
            seen = {(t["chain"], t["ca"].lower()) for t in tokens}

            if custom_cas_text.strip():
                for q in [x.strip() for x in custom_cas_text.split(",") if x.strip()]:
                    found = search_multi_chain_token(q, selected_chains)
                    if found:
                        tk0 = found[0]
                        if (tk0["chain"], tk0["ca"].lower()) not in seen:
                            tokens.insert(0, tk0)
                            seen.add((tk0["chain"], tk0["ca"].lower()))

            era_store = {}
            era_rows = []
            all_trades = []
            total_friction = 0.0
            prog = st.progress(0)

            for idx, tk in enumerate(tokens):
                df_h = fetch_ohlcv_geckoterminal(
                    tk["gecko_network"], tk["pair_address"],
                    timeframe=bt_unit, aggregate=bt_agg, limit=bt_lim, deep_history_2022=bt_deep22
                )
                r = run_zero_lookahead_backtest(
                    df=df_h, symbol=tk["symbol"], current_mc=tk["market_cap"], current_price=tk["price_usd"],
                    initial_portfolio_usd=portfolio_usd, risk_per_trade_usd=risk_per_trade_usd,
                    entry_fib=bt_entry_fib, sl_mode=bt_sl_mode, move_sl_be_after_tp1=bt_be_tp1,
                    min_ath_mc=bt_min_ath, max_vol_ratio=bt_max_vol, fee_pct=bt_fee, slippage_pct=bt_slip,
                    ignore_mev_wicks=ignore_mev, start_date=bt_start_date, end_date=bt_end_date,
                )
                snap = r["era_snapshot"]
                m = r["metrics"]
                key = f"{tk['chain_badge']} {tk['symbol']} ({tk['ca'][:6]}…)"
                era_store[key] = {"tk": tk, "df": df_h, "res": r}

                has_sig = len(r["trades"]) > 0
                if has_sig:
                    status_lbl = f"🎯 ΝΑΙ ({len(r['trades'])} σήμα/τα)"
                    all_trades.extend(r["trades"])
                    total_friction += m["total_friction_usd"]
                elif snap.get("existed"):
                    status_lbl = "⏳ ΟΧΙ (Υπήρχε — Χωρίς Σήμα)"
                else:
                    status_lbl = "❌ Δεν υπήρχε τότε"

                era_rows.append(
                    {
                        "Coin": key,
                        "Chain": tk["chain_short"],
                        "Είχαμε Σήμα;": status_lbl,
                        "MC Εποχής": fmt_usd(snap.get("era_mc")) if snap.get("existed") else "-",
                        "Running ATH": fmt_usd(snap.get("running_ath_mc")) if snap.get("existed") else "-",
                        "DD % Τότε": f"-{snap.get('drawdown_pct', 0):.1f}%" if snap.get("existed") else "-",
                        "Λόγος / Κατάσταση": snap.get("reason", ""),
                        "Net PnL ($)": round(m["net_pnl_usd"], 2) if has_sig else 0.0,
                        "Outcome": r["trades"][-1]["Outcome"] if has_sig else "-",
                        "_has_sig": has_sig,
                        "_existed": bool(snap.get("existed")),
                    }
                )
                prog.progress((idx + 1) / max(1, len(tokens)))
            prog.empty()

            st.session_state["v5_era_store"] = era_store
            st.session_state["v5_era_df"] = pd.DataFrame(era_rows)
            st.session_state["v5_all_trades"] = all_trades
            st.session_state["v5_friction"] = total_friction
            st.session_state["v5_era_day"] = era_day
            # Increment nonce so dataframe selection resets cleanly on every new scan!
            st.session_state["v5_scan_nonce"] = st.session_state.get("v5_scan_nonce", 0) + 1

    era_df = st.session_state.get("v5_era_df", pd.DataFrame())
    era_store = st.session_state.get("v5_era_store", {})
    all_trades = st.session_state.get("v5_all_trades", [])
    v5_nonce = st.session_state.get("v5_scan_nonce", 0)

    if era_df.empty:
        st.caption("Πάτα **Εκτέλεση Σάρωσης Εποχής** — πλέον δουλεύει σταθερά σε κάθε κλικ (χωρίς 429 cache bugs).")
    else:
        n_existed = int(era_df["_existed"].sum())
        n_signals = int(era_df["_has_sig"].sum())
        if all_trades:
            tdf_all = pd.DataFrame(all_trades).sort_values("Exit Time").reset_index(drop=True)
            cur_eq, pk_eq, max_dd = portfolio_usd, portfolio_usd, 0.0
            for _, row in tdf_all.iterrows():
                cur_eq += row["PnL ($)"]
                pk_eq = max(pk_eq, cur_eq)
                max_dd = max(max_dd, ((pk_eq - cur_eq) / pk_eq) * 100.0 if pk_eq > 0 else 0.0)
            bm = compute_backtest_metrics(all_trades, portfolio_usd, cur_eq, max_dd, st.session_state.get("v5_friction", 0.0))
        else:
            bm = compute_backtest_metrics([], portfolio_usd, portfolio_usd, 0.0, 0.0)

        b1, b2, b3, b4, b5, b6 = st.columns(6)
        b1.metric("Υπήρχαν Τότε", f"{n_existed} / {len(era_df)}")
        b2.metric("Έδωσαν Σήμα 🎯", n_signals, f"{bm['total_trades']} trades")
        b3.metric("Win Rate", f"{bm['win_rate']:.1f}%", f"{bm['wins']}W / {bm['losses']}L")
        b4.metric("Net PnL ($)", f"{bm['net_pnl_usd']:+.2f}$", f"{bm['net_roi_pct']:+.1f}%")
        b5.metric("Profit Factor", f"{bm['profit_factor']:.2f}")
        b6.metric("Max Drawdown", f"-{bm['max_dd_pct']:.1f}%")

        flt = st.radio("Φίλτρο:", ["Όλα όσα υπήρχαν τότε", "Μόνο όσα έδωσαν Σήμα 🎯", "Όλα"], horizontal=True, key=f"t5_flt_{v5_nonce}")
        view_df = era_df.copy()
        if flt == "Όλα όσα υπήρχαν τότε":
            view_df = view_df[view_df["_existed"]]
        elif flt == "Μόνο όσα έδωσαν Σήμα 🎯":
            view_df = view_df[view_df["_has_sig"]]

        view_df = view_df.sort_values(by=["_has_sig", "Net PnL ($)"], ascending=[False, False]).reset_index(drop=True)
        disp_cols = ["Coin", "Chain", "Είχαμε Σήμα;", "MC Εποχής", "Running ATH", "DD % Τότε", "Λόγος / Κατάσταση", "Net PnL ($)", "Outcome"]

        if view_df.empty:
            st.warning("Κανένα coin σε αυτό το φίλτρο.")
        else:
            selected_key = None
            try:
                ev = st.dataframe(
                    view_df[disp_cols], use_container_width=True, hide_index=True,
                    on_select="rerun", selection_mode="single-row", key=f"t5_df_{v5_nonce}_{flt}",
                )
                sel_rows = ev.selection.rows if ev and hasattr(ev, "selection") else []
                if sel_rows and sel_rows[0] < len(view_df):
                    selected_key = view_df.iloc[sel_rows[0]]["Coin"]
            except Exception:
                st.dataframe(view_df[disp_cols], use_container_width=True, hide_index=True, key=f"t5_dffb_{v5_nonce}")

            keys_list = view_df["Coin"].tolist()
            def_idx = keys_list.index(selected_key) if selected_key in keys_list else 0
            chosen_key = st.selectbox("🔎 Επίλεξε Coin για προβολή πορείας:", keys_list, index=def_idx, key=f"t5_sel_{v5_nonce}_{flt}")

            if chosen_key in era_store:
                item = era_store[chosen_key]
                tk_sel, df_sel, res_sel = item["tk"], item["df"], item["res"]
                st.divider()
                st.markdown(f"## 🎬 Πορεία: **{tk_sel['chain_badge']} {tk_sel['name']} (`{tk_sel['symbol']}`)**")
                if not df_sel.empty:
                    plot_backtest_journey(df_sel, tk_sel, res_sel, chart_key=f"plt_t5_{v5_nonce}_{chosen_key}", highlight_date=st.session_state.get("v5_era_day"))
                if res_sel["trades"]:
                    tdf_c = pd.DataFrame(res_sel["trades"]).drop(columns=["_fibs_mc"], errors="ignore")
                    for col in ["ATH MC ($)", "Entry MC ($)", "Exit MC ($)", "SL MC ($)"]:
                        if col in tdf_c.columns:
                            tdf_c[col] = tdf_c[col].apply(lambda v: "ΧΩΡΙΣ SL" if (col == "SL MC ($)" and v == 0) else fmt_usd(v))
                    st.dataframe(tdf_c, use_container_width=True, hide_index=True, key=f"t5_log_{v5_nonce}")
                else:
                    st.info(f"ℹ️ **Γιατί δεν έδωσε σήμα:** {res_sel['era_snapshot'].get('reason', '')}")


# ==============================================================================
# TAB 6: LIQUIDATE.FUN — MACRO LIQUIDATION HEATMAP & SPOT BUY ALERT RADAR
# ==============================================================================
with tab_liquidate:
    st.subheader("🔥 Liquidate.fun — Macro Liquidation Heatmap & Spot Buy Alert Radar")
    st.markdown(
        """
        **Γιατί το `liquidate.fun` είναι χρυσός για Spot Buy Alerts (SOL, BTC, BNB, PUMP, ETH):**
        * Δεν είναι για μικρά memecoins — είναι για τα **Majors & Perps** (BTC, ETH, SOL, BNB, PUMP, HYPE, DOGE) που καθοδηγούν όλη την αγορά.
        * Όταν το BTC/SOL κάνει **sweep ένα Long Liquidation Cluster** και το chip **Covered** είναι **Πράσινο (≥1.05x)** (δηλ. οι εντολές αγοράς στο order book απορροφούν τις ρευστοποιήσεις) με **θετικό Spot Flow / Coinbase Premium**, έχεις σήμα **Spot Buy Reversal** (τόσο για spot SOL/BTC/PUMP όσο και για να χτυπήσεις τα 0.618/0.786 dips στα memecoins!).
        * Αν το **Covered είναι Κόκκινο (<0.95x)**, οι ρευστοποιήσεις τρώνε το book (cascade) → **ΜΗΝ αγοράζεις spot ακόμα**.
        """
    )

    col_r1, col_r2 = st.columns([1.3, 1])
    with col_r1:
        st.markdown("#### 📡 Αυτόματο Spot Buy Radar (Live Funding + Perp vs Spot Basis)")
        if st.button("🔄 Ανανέωση Majors Radar", key="btn_t6_radar"):
            st.cache_data.clear()
        df_rad = fetch_majors_spot_radar()
        if not df_rad.empty:
            st.dataframe(df_rad, use_container_width=True, hide_index=True, key="df_t6_rad")
        else:
            st.warning("Δεν ήταν δυνατή η φόρτωση Binance Futures API (έλεγξε σύνδεση).")

    with col_r2:
        st.markdown("#### 🎯 Liquidate.fun Spot Buy Signal Scorer")
        lf_swept = st.checkbox("Χτυπήθηκε Long Liquidation Cluster;", value=True, key="lf_sw")
        lf_cov = st.number_input("Covered Ratio (από το board του liquidate.fun)", min_value=0.1, max_value=5.0, value=1.15, step=0.05, key="lf_cov")
        lf_spot = st.checkbox("Spot Order Flow θετικό;", value=True, key="lf_sp")
        lf_cb = st.checkbox("Coinbase Premium (CB) θετικό;", value=False, key="lf_cb")
        lf_wall = st.checkbox("Υπάρχει Sandbag Buy Wall ($8M+) από κάτω;", value=True, key="lf_wall")
        lf_fund = st.checkbox("Funding αρνητικό / χαμηλό;", value=True, key="lf_fund")

        lf_res = evaluate_liquidate_fun_signal(lf_swept, lf_cov, lf_spot, lf_cb, lf_wall, lf_fund)
        st.metric("Spot Buy Score", f"{lf_res['score']} / 100", lf_res["verdict"])
        for n in lf_res["notes"]:
            st.write(n)

    st.divider()
    l_bar1, l_bar2 = st.columns([3, 1])
    with l_bar1:
        st.markdown("#### 🖥️ Live Liquidate.fun Board")
    with l_bar2:
        st.link_button("↗️ Άνοιγμα σε Νέο Tab (Full Screen)", "https://liquidate.fun/", use_container_width=True)

    components.iframe("https://liquidate.fun/", height=780, scrolling=True)
