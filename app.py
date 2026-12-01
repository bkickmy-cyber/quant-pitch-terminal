import datetime
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data_engine import (
    get_sol_price_usd,
    fetch_solana_trending_tokens,
    search_solana_token,
    fetch_ohlcv_geckoterminal,
)
from apex_engine import (
    compute_fib_levels,
    analyze_candles_and_wyckoff,
    classify_wave,
    score_apex_setup,
    build_trade_plan,
)
from orderflow_engine import (
    fetch_pool_trades_geckoterminal,
    fetch_rugcheck_safety,
    analyze_order_flow,
    parse_smart_wallets_input,
)
from backtest_engine import run_zero_lookahead_backtest, compute_backtest_metrics

st.set_page_config(
    page_title="TYRELLE SOL APEX TERMINAL v3",
    page_icon="🎯",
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


def fmt_usd(val: float) -> str:
    if abs(val) >= 1_000_000_000:
        return f"${val / 1_000_000_000:.2f}B"
    if abs(val) >= 1_000_000:
        return f"${val / 1_000_000:.2f}M"
    if abs(val) >= 1_000:
        return f"${val / 1_000:.1f}K"
    return f"${val:.2f}"


def plot_backtest_journey(df_hist: pd.DataFrame, tk: dict, res: dict):
    """Renders full clickable journey chart: MC candles, locked Point-in-Time Fibs, ENTRY/TP/SL markers & Equity."""
    supply_est = tk["market_cap"] / tk["price_usd"]
    df_p = df_hist.copy()
    for col in ["open", "high", "low", "close"]:
        df_p[col] = df_p[col] * supply_est

    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.58, 0.18, 0.24]
    )
    fig.add_trace(
        go.Candlestick(
            x=df_p["time"], open=df_p["open"], high=df_p["high"], low=df_p["low"], close=df_p["close"],
            name="Market Cap ($)"
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(x=df_p["time"], y=df_p["volume"], name="Volume ($)", marker_color="#388bfd", opacity=0.55),
        row=2, col=1,
    )

    # Draw locked Point-in-Time Fib levels from the first trade (or latest trade)
    if res["trades"]:
        snap = res["trades"][-1].get("_fibs_mc") or {}
        if snap:
            for lbl, key, color, dash in [
                ("ATH (1.00)", "ath", "#f0883e", "dot"),
                ("Fib 0.618", "fib_618", "#3fb950", "dash"),
                ("Fib 0.786", "fib_786", "#00e676", "solid"),
                ("Fib 0.886 (SL Zone)", "fib_886", "#f85149", "dot"),
                ("TP 1.618", "ext_1618", "#d2a8ff", "dash"),
            ]:
                if key in snap:
                    fig.add_hline(
                        y=snap[key], line_color=color, line_dash=dash,
                        annotation_text=f"{lbl}: {fmt_usd(snap[key])}",
                        annotation_position="top right", row=1, col=1,
                    )

    # Plot exact ENTRY / TP / SL events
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
            go.Scatter(
                x=eq_df["time"], y=eq_df["equity_sol"], mode="lines",
                name="Equity (SOL)", line=dict(color="#3fb950", width=2.2)
            ),
            row=3, col=1,
        )

    fig.update_layout(
        template="plotly_dark",
        height=680,
        xaxis_rangeslider_visible=False,
        margin=dict(l=10, r=10, t=35, b=10),
        title=f"📈 Πορεία {tk['symbol']} — Ακριβή Σημεία Σήματος (Zero Look-Ahead) & Διαχείριση",
    )
    st.plotly_chart(fig, use_container_width=True)


sol_price = get_sol_price_usd()

with st.sidebar:
    st.title("🎯 TYRELLE APEX v3")
    st.caption(f"Solana Terminal • SOL ≈ ${sol_price:.2f}")
    st.divider()

    st.subheader("💼 Portfolio & Risk")
    portfolio_sol = st.number_input("Συνολικό Portfolio (SOL)", min_value=1.0, value=25.0, step=1.0)
    risk_per_trade_sol = st.number_input("Max Ρίσκο ανά Trade (SOL)", min_value=0.05, value=0.5, step=0.1)

    st.divider()
    st.subheader("🐋 On-Chain Order Flow & Smart Money")
    whale_threshold = st.number_input("Όριο Whale Trade ($)", min_value=250.0, value=1000.0, step=250.0)
    sm_csv = st.file_uploader("Upload Nansen/GMGN Smart Wallets CSV (Προαιρετικό)", type=["csv"])
    sm_paste = st.text_area(
        "Ή κάνε paste Smart Wallets (1 ανά γραμμή: `address Label`)",
        height=75,
        placeholder="π.χ.\n7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU Whale1",
    )
    tracked_wallets = parse_smart_wallets_input(sm_csv, sm_paste)
    if tracked_wallets:
        st.success(f"Φορτώθηκαν {len(tracked_wallets)} Smart Money wallets!")

    st.divider()
    st.subheader("🔍 Scanner Settings")
    preset = st.selectbox(
        "Ζώνη Ρίσκου Scanner",
        [
            "Custom / All Solana Trending",
            "Wave 1 Hunter (1-5 ημερών, MC ≥ $100K)",
            "Mid-Cap Fib Runners (ATH $3M–$10M)",
            "Meta Setters / High-Cap (ATH $10M+)",
        ],
    )
    ignore_mev = st.checkbox("Φιλτράρισμα MEV Wicks (Candle Bodies)", value=True)
    scan_limit = st.slider("Αριθμός Tokens στο Scan", 10, 30, 18, step=2)

st.title("🎯 TYRELLE SOLANA APEX TERMINAL v3")
st.caption("Live Scanner • On-Chain Order Flow & Whale Tape • RugCheck Safety • Time Machine Date-Range Backtest")

tab_scanner, tab_inspector, tab_manager, tab_playbook, tab_backtest = st.tabs(
    [
        "📡 1. Live Scanner",
        "🔬 2. Inspector + Live Order Flow",
        "⚖️ 3. Position Sizer",
        "📖 4. Tyrelle Playbook",
        "🧪 5. Time Machine Backtest (Date Scanner)",
    ]
)

# ==============================================================================
# TAB 1: LIVE SCANNER
# ==============================================================================
with tab_scanner:
    c_btn, c_inf = st.columns([1, 4])
    with c_btn:
        run_scan = st.button("🔄 Σάρωση Αγοράς Τώρα", type="primary", use_container_width=True)
    with c_inf:
        st.info("Σαρώνει trending Solana pools (GeckoTerminal + DexScreener), υπολογίζει ATH, Drawdown %, Fib 0.618/0.786 & Wyckoff Volume.")

    if "scan_df" not in st.session_state or run_scan:
        with st.spinner("Φέρνω live Solana tokens & κεριά..."):
            tokens = fetch_solana_trending_tokens(limit=scan_limit)
            rows = []
            prog = st.progress(0)
            for idx, t in enumerate(tokens):
                df_c = fetch_ohlcv_geckoterminal(t["pair_address"], timeframe="hour", aggregate=4, limit=120)
                if df_c.empty:
                    df_c = fetch_ohlcv_geckoterminal(t["pair_address"], timeframe="hour", aggregate=1, limit=120)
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
            st.session_state["scan_df"] = pd.DataFrame(rows)

    scan_df = st.session_state.get("scan_df", pd.DataFrame())
    if scan_df.empty:
        st.warning("Δεν βρέθηκαν tokens για αυτό το φίλτρο.")
    else:
        scan_df = scan_df.sort_values(by="APEX Score", ascending=False).reset_index(drop=True)
        st.dataframe(
            scan_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "APEX Score": st.column_config.ProgressColumn("APEX Score", min_value=0, max_value=100, format="%d"),
                "Drawdown %": st.column_config.NumberColumn("Drawdown %", format="-%.1f%%"),
                "GMGN": st.column_config.LinkColumn("GMGN", display_text="Open GMGN"),
                "Nansen": st.column_config.LinkColumn("Nansen AI", display_text="Nansen"),
            },
        )


# ==============================================================================
# TAB 2: DEEP TOKEN INSPECTOR + LIVE ON-CHAIN ORDER FLOW & WHALE TAPE
# ==============================================================================
with tab_inspector:
    st.subheader("🔬 Deep Token Inspector + Live On-Chain Order Flow & Whale Tape")
    c1, c2, c3 = st.columns([3, 1, 1])
    with c1:
        query_ca = st.text_input("Solana Contract Address (CA) ή Ticker", placeholder="π.χ. WIF, BONK, POPCAT ή Solana CA")
    with c2:
        tf_choice = st.selectbox("Timeframe Κεριών", ["4h (Swing)", "1h (Intraday)", "15m (Scalp/Wave 1)"])
    with c3:
        st.write("")
        inspect_btn = st.button("🔎 Ανάλυση + Order Flow", type="primary", use_container_width=True)

    c_sm1, c_sm2, c_sm3 = st.columns(3)
    with c_sm1:
        sm_status = st.selectbox(
            "Manual Override (αν είδες Nansen AI)",
            [
                "Neutral / Unchecked",
                "Accumulating (Nansen Green / Divergence)",
                "Holding Strong (No Major Outflows)",
                "Distributing / Exiting (Nansen Red)",
            ],
        )
    with c_sm2:
        fits_meta = st.checkbox("Ταιριάζει με το τρέχον $20M+ Meta;", value=True)
    with c_sm3:
        play_type = st.selectbox(
            "Κατηγορία Play",
            ["Viral Narrative / Meme", "Tech / Launchpad / Stock-Paired / Altcoin", "Tweet / Small Trend"],
        )

    if inspect_btn and query_ca:
        with st.spinner("Φορτώνω κεριά, Live On-Chain Swap Tape & RugCheck Holder Data..."):
            matches = search_solana_token(query_ca)
            if not matches:
                st.error("Δεν βρέθηκε Solana token.")
            else:
                st.session_state["inspected_token"] = matches[0]

    tok = st.session_state.get("inspected_token")
    if tok:
        tf_map = {"4h (Swing)": ("hour", 4, 150), "1h (Intraday)": ("hour", 1, 168), "15m (Scalp/Wave 1)": ("minute", 15, 180)}
        tf_unit, tf_agg, tf_lim = tf_map[tf_choice]
        df_c = fetch_ohlcv_geckoterminal(tok["pair_address"], timeframe=tf_unit, aggregate=tf_agg, limit=tf_lim)
        wyck = analyze_candles_and_wyckoff(df_c, tok["market_cap"], tok["price_usd"], ignore_mev_wicks=ignore_mev)

        # Fetch Live On-Chain Order Flow & RugCheck Safety (100% Free)
        trades_df = fetch_pool_trades_geckoterminal(tok["pair_address"])
        oflow = analyze_order_flow(trades_df, whale_threshold_usd=whale_threshold, tracked_wallets=tracked_wallets)
        safety = fetch_rugcheck_safety(tok["ca"])

        apex = score_apex_setup(
            ath_mc=wyck["ath_mc"],
            current_mc=tok["market_cap"],
            drawdown_pct=wyck["drawdown_pct"],
            vol_compression_ratio=wyck["vol_compression_ratio"],
            liquidity_usd=tok["liquidity_usd"],
            age_days=tok["age_days"],
            buys_24h=tok["buys_24h"],
            sells_24h=tok["sells_24h"],
            smart_money_status=sm_status,
            fits_meta=fits_meta,
            whale_net_delta_usd=oflow["whale_net_delta_usd"],
        )

        st.markdown(f"### {tok['name']} (`{tok['symbol']}`) — **{apex['verdict']}**")
        l1, l2, l3, l4 = st.columns(4)
        l1.link_button("🟢 GMGN Chart & Execution", tok["gmgn_url"], use_container_width=True)
        l2.link_button("🔵 Nansen AI (Free Solana)", tok["nansen_url"], use_container_width=True)
        l3.link_button("📊 DexScreener", tok["dexscreener_url"], use_container_width=True)
        l4.metric("APEX Score", f"{apex['total_score']} / 100", apex["zone_label"])

        # Top KPIs
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Current MC", fmt_usd(tok["market_cap"]), f"{tok['chg_24h']:+.1f}% (24h)")
        k2.metric("True ATH MC", fmt_usd(wyck["ath_mc"]), f"-{wyck['drawdown_pct']:.1f}% από ATH")
        k3.metric("Liquidity", fmt_usd(tok["liquidity_usd"]), f"Age: {tok['age_days']:.1f}d")
        k4.metric("Whale Net Delta", fmt_usd(oflow["whale_net_delta_usd"]), f"{oflow['whale_count']} whale swaps")
        k5.metric("Buy Pressure (Tape)", f"{oflow['buy_pressure_pct']:.1f}%", fmt_usd(oflow["net_delta_usd"]))

        # --- LIVE ON-CHAIN ORDER FLOW & SMART MONEY PANEL ---
        st.divider()
        st.subheader("🐋 Live On-Chain Order Flow, Whale Tape & Holder Safety (100% Free)")
        st.info(f"**Order Flow Verdict:** {oflow['verdict']}")

        if safety.get("ok"):
            s1, s2, s3, s4, s5 = st.columns(5)
            s1.metric("Top 10 Holders", f"{safety['top10_pct']:.1f}%", "Supply Concentration")
            s2.metric("Insiders %", f"{safety['insiders_pct']:.1f}%")
            s3.metric("LP Locked", f"{safety['lp_locked_pct']:.1f}%")
            s4.metric("Mint Revoked", "✅ YES" if safety["mint_revoked"] else "❌ NO")
            s5.metric("Freeze Revoked", "✅ YES" if safety["freeze_revoked"] else "❌ NO")
            if safety.get("risks"):
                st.warning("RugCheck Flags: " + " • ".join(safety["risks"]))

        if oflow["has_data"]:
            oc1, oc2 = st.columns([1.4, 1.2])
            with oc1:
                fig_cvd = go.Figure()
                fig_cvd.add_trace(
                    go.Scatter(
                        x=trades_df["time"], y=trades_df["cvd_usd"], mode="lines",
                        fill="tozeroy", line=dict(color="#00e676" if oflow["net_delta_usd"] >= 0 else "#f85149", width=2),
                        name="Cumulative Volume Delta ($)",
                    )
                )
                fig_cvd.update_layout(
                    template="plotly_dark", height=290, margin=dict(l=10, r=10, t=30, b=10),
                    title=f"Live On-Chain CVD (Τελευταία {len(trades_df)} Swaps στο Pool)"
                )
                st.plotly_chart(fig_cvd, use_container_width=True)

            with oc2:
                fig_wr = go.Figure(
                    data=[
                        go.Bar(name="Whale Buys", x=["Whales (≥$" + str(int(whale_threshold)) + ")"], y=[oflow["whale_buys_usd"]], marker_color="#3fb950"),
                        go.Bar(name="Whale Sells", x=["Whales (≥$" + str(int(whale_threshold)) + ")"], y=[oflow["whale_sells_usd"]], marker_color="#f85149"),
                        go.Bar(name="Retail Net", x=["Retail (<$" + str(int(whale_threshold)) + ")"], y=[oflow["retail_net_delta_usd"]], marker_color="#58a6ff"),
                    ]
                )
                fig_wr.update_layout(
                    template="plotly_dark", height=290, barmode="group",
                    margin=dict(l=10, r=10, t=30, b=10), title="Whale vs Retail Net Order Flow ($)"
                )
                st.plotly_chart(fig_wr, use_container_width=True)

            if not oflow["smart_hits"].empty:
                st.success(f"⭐ Βρέθηκαν {len(oflow['smart_hits'])} κινήσεις από τα Smart Money Wallets που έβαλες!")
                st.dataframe(oflow["smart_hits"][["time", "Label", "kind", "volume_usd", "wallet"]], use_container_width=True, hide_index=True)

            if not oflow["top_wallets"].empty:
                with st.expander("🏆 Top Active Wallets στο Live Tape (Net Buyers vs Net Sellers)", expanded=True):
                    tw = oflow["top_wallets"].head(15).copy()
                    tw["Buys_USD"] = tw["Buys_USD"].apply(fmt_usd)
                    tw["Sells_USD"] = tw["Sells_USD"].apply(fmt_usd)
                    tw["Net_USD"] = tw["Net_USD"].apply(fmt_usd)
                    st.dataframe(
                        tw[["Tag", "wallet", "Trades", "Buys_USD", "Sells_USD", "Net_USD", "GMGN Wallet"]],
                        use_container_width=True,
                        hide_index=True,
                        column_config={"GMGN Wallet": st.column_config.LinkColumn("Profile", display_text="Open GMGN")},
                    )
        else:
            st.warning("Δεν βρέθηκαν πρόσφατα trades στο GeckoTerminal για αυτό το pool.")

        # Chart + APEX Breakdown
        st.divider()
        col_chart, col_reasons = st.columns([2.2, 1])
        with col_chart:
            if not df_c.empty and wyck["fibs_price"]:
                supply_est = tok["market_cap"] / tok["price_usd"] if tok["price_usd"] > 0 else 1.0
                df_plot = df_c.copy()
                for c in ["open", "high", "low", "close"]:
                    df_plot[c] = df_plot[c] * supply_est

                fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.75, 0.25])
                fig.add_trace(
                    go.Candlestick(
                        x=df_plot["time"], open=df_plot["open"], high=df_plot["high"], low=df_plot["low"], close=df_plot["close"], name="MC ($)"
                    ),
                    row=1, col=1,
                )
                fig.add_trace(go.Bar(x=df_plot["time"], y=df_plot["volume"], name="Volume ($)", marker_color="#388bfd", opacity=0.6), row=2, col=1)
                fibs_mc = wyck["fibs_mc"]
                for label, yval, color, dash in [
                    ("ATH (1.00)", fibs_mc["ath"], "#f0883e", "dot"),
                    ("Fib 0.618 (BUY 1)", fibs_mc["fib_618"], "#3fb950", "solid"),
                    ("Fib 0.786 (SNIPER)", fibs_mc["fib_786"], "#00e676", "solid"),
                    ("Fib 0.886 (SL)", fibs_mc["fib_886"], "#f85149", "dash"),
                ]:
                    fig.add_hline(y=yval, line_color=color, line_dash=dash, annotation_text=f"{label}: {fmt_usd(yval)}", annotation_position="top right", row=1, col=1)
                fig.update_layout(template="plotly_dark", height=480, margin=dict(l=10, r=10, t=30, b=10), xaxis_rangeslider_visible=False)
                st.plotly_chart(fig, use_container_width=True)

        with col_reasons:
            st.markdown("#### 🧠 APEX Breakdown")
            st.write(f"**A (ATH):** {apex['score_a']}/25  |  **P (Flow/SM):** {apex['score_p']}/25")
            st.write(f"**E (Fib Zone):** {apex['score_e']}/25  |  **X (Wyckoff Vol):** {apex['score_x']}/25")
            st.divider()
            for r in apex["reasons"]:
                st.write(r)

        if wyck.get("fibs_mc"):
            st.divider()
            st.subheader("⚔️ Αυτόματο Πλάνο Entry, Stop-Loss & Take-Profit")
            m1, m2 = st.columns(2)
            with m1:
                entry_style = st.selectbox("Στυλ Εισόδου", ["Ladder (40% @ 0.618 + 60% @ 0.786)", "Single Entry @ 0.618", "Sniper Entry @ 0.786", "Market Entry (Τρέχουσα Τιμή)"], key="insp_e")
            with m2:
                sl_mode = st.selectbox("Stop-Loss", ["Tight Stop (20% κάτω από Entry)", "Structural Stop (Κάτω από Fib 0.886)", "Max Wide Stop (40% κάτω από Entry)"], key="insp_sl")

            plan = build_trade_plan(portfolio_sol, risk_per_trade_sol, sol_price, wyck["fibs_mc"], tok["market_cap"], play_type, entry_style, sl_mode)
            p1, p2, p3, p4 = st.columns(4)
            p1.metric("Θέση", f"{plan['position_sol']:.2f} SOL", fmt_usd(plan["position_usd"]))
            p2.metric("Μέσο Entry (MC)", fmt_usd(plan["avg_entry_mc"]), f"SL: {fmt_usd(plan['sl_mc'])} (-{plan['stop_pct']:.1f}%)")
            p3.metric("Αναμενόμενο Κέρδος", f"+{plan['expected_profit_sol']:.2f} SOL", f"{plan['weighted_mult']:.2f}x")
            p4.metric("R:R", f"1 : {plan['rr_ratio']:.1f}", f"Breakeven WR: {plan['breakeven_winrate']:.0f}%")
            st.success(plan["mgmt_note"])


# ==============================================================================
# TAB 3: POSITION SIZER
# ==============================================================================
with tab_manager:
    st.subheader("⚖️ Γρήγορος Υπολογιστής Fibonacci & Διαχείρισης Θέσης")
    mc_c1, mc_c2, mc_c3 = st.columns(3)
    with mc_c1:
        man_ath = st.number_input("ATH Market Cap ($)", min_value=50_000.0, value=10_000_000.0, step=500_000.0)
    with mc_c2:
        man_low = st.number_input("Swing Low Market Cap ($)", min_value=5_000.0, value=200_000.0, step=50_000.0)
    with mc_c3:
        man_cur = st.number_input("Τρέχον Market Cap ($)", min_value=10_000.0, value=2_500_000.0, step=100_000.0)

    man_play = st.selectbox("Τύπος Play", ["Viral Narrative / Meme", "Tech / Launchpad / Stock-Paired / Altcoin", "Tweet / Small Trend"], key="man_play")
    man_entry = st.selectbox("Είσοδος", ["Ladder (40% @ 0.618 + 60% @ 0.786)", "Single Entry @ 0.618", "Sniper Entry @ 0.786", "Market Entry (Τρέχουσα Τιμή)"], key="man_entry")
    man_sl = st.selectbox("Stop-Loss", ["Tight Stop (20% κάτω από Entry)", "Structural Stop (Κάτω από Fib 0.886)", "Max Wide Stop (40% κάτω από Entry)"], key="man_sl")

    man_fibs = compute_fib_levels(man_low, man_ath)
    if man_fibs:
        man_plan = build_trade_plan(portfolio_sol, risk_per_trade_sol, sol_price, man_fibs, man_cur, man_play, man_entry, man_sl)
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Fib 0.618", fmt_usd(man_fibs["fib_618"]))
        r2.metric("Fib 0.786", fmt_usd(man_fibs["fib_786"]))
        r3.metric("Fib 0.886 (Invalidation)", fmt_usd(man_fibs["fib_886"]))
        r4.metric("Fib 1.618 (Main TP)", fmt_usd(man_fibs["ext_1618"]))
        st.divider()
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Μέγεθος Θέσης", f"{man_plan['position_sol']:.2f} SOL", fmt_usd(man_plan["position_usd"]))
        s2.metric("Ρίσκο στο SL", f"-{man_plan['actual_risk_sol']:.2f} SOL", f"SL @ {fmt_usd(man_plan['sl_mc'])}")
        s3.metric("Αναμενόμενο Κέρδος", f"+{man_plan['expected_profit_sol']:.2f} SOL", f"R:R = 1:{man_plan['rr_ratio']:.1f}")
        s4.metric("Απαιτούμενο Win Rate", f"{man_plan['breakeven_winrate']:.0f}%", "Asymmetric Math")


# ==============================================================================
# TAB 4: TYRELLE PLAYBOOK
# ==============================================================================
with tab_playbook:
    st.subheader("📖 Ο Κώδικας του Tyrelle (Αφομοιωμένος από 18 Βίντεο)")
    st.markdown(
        """
        * **A — ATH Market Cap:** $4M–$20M+ ATH για ισχυρά Fib supports.
        * **P — Positioning (Order Flow & Smart Money):** Τσέκαρε Whale Net Delta & CVD στο Tab 2 + Nansen AI (δωρεάν για Solana).
        * **E — Extension:** Είσοδος 0.618/0.786 → στόχος 1.618 / 2.618 (5x–20x).
        * **X — eXchange Volume (Wyckoff):** Αγοράζουμε σε χαμηλό όγκο, πουλάμε στον υψηλό όγκο.
        * **Wave 2 Rule:** Βγάζε 75% της θέσης σου στο 1.618 — ποτέ round-trip!
        """
    )


# ==============================================================================
# TAB 5: TIME MACHINE — DATE-RANGE ZERO LOOK-AHEAD BACKTEST & CLICKABLE JOURNEY
# ==============================================================================
with tab_backtest:
    st.subheader("🧪 Time Machine Backtest — Σαρωτής Ημερομηνίας (Zero Look-Ahead)")
    st.info(
        "Διάλεξε **εύρος ημερομηνιών** (π.χ. ποιες ευκαιρίες APEX έσκασαν την τελευταία εβδομάδα ή μήνα). "
        "Όποιο coin περάσει τα φίλτρα **χωρίς look-ahead**, πατάς πάνω του στον πίνακα και βλέπεις αμέσως όλη την πορεία του: "
        "**πού θα σου έδινε σήμα, ποια Fibs είχαν κλειδώσει εκείνη τη στιγμή, πού χτύπησε TP/SL και το PnL σε SOL.**"
    )

    today = datetime.date.today()
    d_c1, d_c2, d_c3 = st.columns([1.2, 1.2, 2])
    with d_c1:
        bt_start_date = st.date_input("📅 Από Ημερομηνία", value=today - datetime.timedelta(days=21))
    with d_c2:
        bt_end_date = st.date_input("📅 Έως Ημερομηνία", value=today)
    with d_c3:
        bt_tf = st.selectbox("Timeframe Κεριών", ["1h (έως ~40 ημέρες)", "4h (έως ~150 ημέρες)", "15m (έως ~10 ημέρες)"])

    p_c1, p_c2, p_c3, p_c4 = st.columns(4)
    with p_c1:
        bt_entry_fib = st.selectbox("Limit Entry Fib", ["0.786", "0.618"])
        bt_sl_mode = st.selectbox("Stop-Loss Rule", ["Tight 20%", "Below 0.886 Fib", "Wide 40%"])
    with p_c2:
        bt_min_ath = st.number_input("Min Running ATH MC ($)", min_value=100_000.0, value=500_000.0, step=250_000.0)
        bt_max_vol = st.slider("Max Wyckoff Vol Ratio", 0.20, 1.00, 0.70, step=0.05)
    with p_c3:
        bt_fee = st.number_input("GMGN Fee % / side", min_value=0.0, max_value=5.0, value=1.0, step=0.25)
        bt_slip = st.number_input("Slippage % / side", min_value=0.0, max_value=15.0, value=2.0, step=0.5)
    with p_c4:
        bt_be_tp1 = st.checkbox("SL σε Breakeven μετά το TP1", value=True)
        bt_batch_n = st.slider("Πλήθος Solana Coins στη Σάρωση", 5, 30, 15)

    custom_cas_text = st.text_input(
        "Προαιρετικά: Πρόσθεσε δικά σου Solana CAs/Tickers (με κόμμα) για να συμπεριληφθούν στη σάρωση ημερομηνίας",
        placeholder="π.χ. WIF, POPCAT, BONK",
    )

    tf_bt_map = {
        "1h (έως ~40 ημέρες)": ("hour", 1, 1000),
        "4h (έως ~150 ημέρες)": ("hour", 4, 1000),
        "15m (έως ~10 ημέρες)": ("minute", 15, 1000),
    }
    bt_unit, bt_agg, bt_lim = tf_bt_map[bt_tf]

    if st.button("🚀 Σάρωση Ημερομηνίας (Time Machine Backtest)", type="primary", use_container_width=True):
        with st.spinner(f"Σαρώνω Solana tokens από {bt_start_date} έως {bt_end_date} (Zero Look-Ahead)..."):
            tokens = fetch_solana_trending_tokens(limit=bt_batch_n)
            seen_cas = {t["ca"] for t in tokens}
            if custom_cas_text.strip():
                for q in [x.strip() for x in custom_cas_text.split(",") if x.strip()]:
                    found = search_solana_token(q)
                    if found and found[0]["ca"] not in seen_cas:
                        tokens.insert(0, found[0])
                        seen_cas.add(found[0]["ca"])

            passed_store = {}
            summary_rows = []
            all_trades = []
            total_friction = 0.0
            prog = st.progress(0)

            for idx, tk in enumerate(tokens):
                df_h = fetch_ohlcv_geckoterminal(tk["pair_address"], timeframe=bt_unit, aggregate=bt_agg, limit=bt_lim)
                if not df_h.empty and len(df_h) >= 20:
                    r = run_zero_lookahead_backtest(
                        df=df_h,
                        symbol=tk["symbol"],
                        current_mc=tk["market_cap"],
                        current_price=tk["price_usd"],
                        initial_portfolio_sol=portfolio_sol,
                        risk_per_trade_sol=risk_per_trade_sol,
                        entry_fib=bt_entry_fib,
                        sl_mode=bt_sl_mode,
                        move_sl_be_after_tp1=bt_be_tp1,
                        min_ath_mc=bt_min_ath,
                        max_vol_ratio=bt_max_vol,
                        fee_pct=bt_fee,
                        slippage_pct=bt_slip,
                        ignore_mev_wicks=ignore_mev,
                        start_date=bt_start_date,
                        end_date=bt_end_date,
                    )
                    if r["trades"]:
                        m = r["metrics"]
                        key = f"{tk['symbol']} ({tk['ca'][:6]}…)"
                        passed_store[key] = {"tk": tk, "df": df_h, "res": r}
                        all_trades.extend(r["trades"])
                        total_friction += m["total_friction_sol"]
                        first_t = r["trades"][0]
                        summary_rows.append(
                            {
                                "Coin": key,
                                "Σήματα": m["total_trades"],
                                "1ο Σήμα (Date)": first_t["Entry Time"].strftime("%Y-%m-%d %H:%M"),
                                "Entry MC": fmt_usd(first_t["Entry MC ($)"]),
                                "Win Rate %": round(m["win_rate"], 1),
                                "Net PnL (SOL)": round(m["net_pnl_sol"], 3),
                                "ROI %": round(m["net_roi_pct"], 1),
                                "Τελευταίο Outcome": r["trades"][-1]["Outcome"],
                                "TPs Hit": r["trades"][-1]["TPs Hit"],
                            }
                        )
                prog.progress((idx + 1) / max(1, len(tokens)))
            prog.empty()

            st.session_state["tm_passed_store"] = passed_store
            st.session_state["tm_summary_df"] = pd.DataFrame(summary_rows)
            st.session_state["tm_all_trades"] = all_trades
            st.session_state["tm_friction"] = total_friction

    # Render Persistent Time Machine Results + Click-to-Inspect Journey
    tm_df = st.session_state.get("tm_summary_df", pd.DataFrame())
    passed_store = st.session_state.get("tm_passed_store", {})
    all_trades = st.session_state.get("tm_all_trades", [])

    if tm_df.empty:
        st.caption("Πάτα **Σάρωση Ημερομηνίας** για να δεις ποια Solana coins έδωσαν APEX σήμα στο επιλεγμένο διάστημα.")
    else:
        # Portfolio-level KPIs
        tdf_all = pd.DataFrame(all_trades).sort_values("Exit Time").reset_index(drop=True)
        cur_eq, pk_eq, max_dd = portfolio_sol, portfolio_sol, 0.0
        for _, row in tdf_all.iterrows():
            cur_eq += row["PnL (SOL)"]
            pk_eq = max(pk_eq, cur_eq)
            max_dd = max(max_dd, ((pk_eq - cur_eq) / pk_eq) * 100.0 if pk_eq > 0 else 0.0)
        bm = compute_backtest_metrics(all_trades, portfolio_sol, cur_eq, max_dd, st.session_state.get("tm_friction", 0.0))

        b1, b2, b3, b4, b5, b6 = st.columns(6)
        b1.metric("Coins που Πέρασαν", len(tm_df), f"{bm['total_trades']} trades")
        b2.metric("Win Rate", f"{bm['win_rate']:.1f}%", f"{bm['wins']}W / {bm['losses']}L")
        b3.metric("Portfolio Net PnL", f"{bm['net_pnl_sol']:+.2f} SOL", f"{bm['net_roi_pct']:+.1f}%")
        b4.metric("Profit Factor", f"{bm['profit_factor']:.2f}")
        b5.metric("Expectancy", f"{bm['expectancy_sol']:+.3f} SOL")
        b6.metric("Max Drawdown", f"-{bm['max_dd_pct']:.1f}%")

        st.markdown("### 👇 Πάτα πάνω σε οποιοδήποτε Coin πέρασε για να δεις την πορεία & τα σήματά του")
        tm_sorted = tm_df.sort_values("Net PnL (SOL)", ascending=False).reset_index(drop=True)

        selected_coin_key = None
        try:
            event = st.dataframe(
                tm_sorted,
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
            )
            sel_rows = event.selection.rows if event and hasattr(event, "selection") else []
            if sel_rows:
                selected_coin_key = tm_sorted.iloc[sel_rows[0]]["Coin"]
        except Exception:
            st.dataframe(tm_sorted, use_container_width=True, hide_index=True)

        # Synchronized fallback dropdown so user can also switch coins with 1 click
        coin_keys = tm_sorted["Coin"].tolist()
        default_idx = coin_keys.index(selected_coin_key) if selected_coin_key in coin_keys else 0
        chosen_key = st.selectbox("🔎 Ή επίλεξε Coin από τη λίστα:", coin_keys, index=default_idx)

        if chosen_key and chosen_key in passed_store:
            item = passed_store[chosen_key]
            tk_sel, df_sel, res_sel = item["tk"], item["df"], item["res"]
            m_sel = res_sel["metrics"]

            st.divider()
            st.markdown(f"## 🎬 Πορεία & Σήματα: **{tk_sel['name']} (`{tk_sel['symbol']}`)**")
            lk1, lk2, lk3, lk4 = st.columns(4)
            lk1.metric("Trades στο Διάστημα", m_sel["total_trades"], f"{m_sel['wins']}W / {m_sel['losses']}L")
            lk2.metric("Coin Net PnL", f"{m_sel['net_pnl_sol']:+.2f} SOL", f"{m_sel['net_roi_pct']:+.1f}%")
            lk3.link_button("🟢 Άνοιγμα σε GMGN", tk_sel["gmgn_url"], use_container_width=True)
            lk4.link_button("🔵 Άνοιγμα σε Nansen AI", tk_sel["nansen_url"], use_container_width=True)

            plot_backtest_journey(df_sel, tk_sel, res_sel)

            st.markdown("**📋 Αναλυτικό Trade Log (Πού δόθηκε το σήμα, SL, TPs & PnL):**")
            tdf_c = pd.DataFrame(res_sel["trades"]).drop(columns=["_fibs_mc"], errors="ignore")
            for col in ["ATH MC ($)", "Entry MC ($)", "Exit MC ($)", "SL MC ($)"]:
                if col in tdf_c.columns:
                    tdf_c[col] = tdf_c[col].apply(fmt_usd)
            st.dataframe(tdf_c, use_container_width=True, hide_index=True)
