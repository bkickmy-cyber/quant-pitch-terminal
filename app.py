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
from backtest_engine import run_zero_lookahead_backtest, compute_backtest_metrics

st.set_page_config(
    page_title="TYRELLE SOL APEX TERMINAL",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp { background-color: #0b0e14; color: #e6edf3; }
    .metric-card {
        background: #141923;
        border: 1px solid #263042;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def fmt_usd(val: float) -> str:
    if val >= 1_000_000_000:
        return f"${val / 1_000_000_000:.2f}B"
    if val >= 1_000_000:
        return f"${val / 1_000_000:.2f}M"
    if val >= 1_000:
        return f"${val / 1_000:.1f}K"
    return f"${val:.2f}"


sol_price = get_sol_price_usd()

with st.sidebar:
    st.title("🎯 TYRELLE APEX")
    st.caption(f"Solana Memecoin Terminal • SOL ≈ ${sol_price:.2f}")
    st.divider()

    st.subheader("💼 Portfolio & Risk (Κανόνας Tyrelle)")
    portfolio_sol = st.number_input("Συνολικό Portfolio (SOL)", min_value=1.0, value=25.0, step=1.0)
    risk_per_trade_sol = st.number_input("Max Ρίσκο ανά Trade (SOL)", min_value=0.05, value=0.5, step=0.1)
    st.caption("Tyrelle Rule: 0.5 SOL ρίσκο ανά trade. Με 5x–10x R:R χρειάζεσαι μόνο ~30% win rate.")

    st.divider()
    st.subheader("🔍 Scanner Preset (GMGN Filters)")
    preset = st.selectbox(
        "Επίλεξε Ζώνη Ρίσκου",
        [
            "Custom / All Solana Trending",
            "Wave 1 Hunter (1-5 ημερών, MC ≥ $100K)",
            "Mid-Cap Fib Runners (ATH $3M–$10M)",
            "Meta Setters / High-Cap (ATH $10M+)",
        ],
    )
    ignore_mev = st.checkbox("Φιλτράρισμα MEV Wicks (Candle Bodies)", value=True)
    scan_limit = st.slider("Αριθμός Tokens στο Scan", 10, 30, 18, step=2)

    st.divider()
    st.markdown(
        """
        **Κανόνες APEX:**
        1. **A**TH Market Cap ≥ $2M–$5M+
        2. **P**ositioning: Έλεγξε Nansen Smart Money
        3. **E**xtension: Είσοδος 0.618/0.786 → TP 1.618
        4. **X**change Volume: Αγόραζε σε χαμηλό όγκο
        """
    )

st.title("🎯 TYRELLE SOLANA APEX TERMINAL")
st.caption("Live Scanner • Fibonacci 0.618/0.786/0.886 • Wyckoff Volume • Zero Look-Ahead Backtest Engine")

tab_scanner, tab_inspector, tab_manager, tab_playbook, tab_backtest = st.tabs(
    [
        "📡 1. Live Scanner",
        "🔬 2. Deep Token Inspector",
        "⚖️ 3. Position Sizer",
        "📖 4. Tyrelle Playbook",
        "🧪 5. Zero Look-Ahead Backtest",
    ]
)

# ==============================================================================
# TAB 1: LIVE SOLANA APEX SCANNER
# ==============================================================================
with tab_scanner:
    col_btn, col_info = st.columns([1, 4])
    with col_btn:
        run_scan = st.button("🔄 Σάρωση Αγοράς Τώρα", type="primary", use_container_width=True)
    with col_info:
        st.info("Σαρώνει τα κορυφαία trending Solana pools (GeckoTerminal + DexScreener), υπολογίζει ιστορικό ATH, Drawdown %, Fib 0.618/0.786 & Wyckoff Volume.")

    if "scan_df" not in st.session_state or run_scan:
        with st.spinner("Φέρνω live Solana tokens & κεριά για υπολογισμό APEX..."):
            tokens = fetch_solana_trending_tokens(limit=scan_limit)
            rows = []
            progress = st.progress(0)
            for idx, t in enumerate(tokens):
                df_c = fetch_ohlcv_geckoterminal(t["pair_address"], timeframe="hour", aggregate=4, limit=120)
                if df_c.empty:
                    df_c = fetch_ohlcv_geckoterminal(t["pair_address"], timeframe="hour", aggregate=1, limit=120)
                wyck = analyze_candles_and_wyckoff(df_c, t["market_cap"], t["price_usd"], ignore_mev_wicks=ignore_mev)
                ath_mc = wyck["ath_mc"]
                dd = wyck["drawdown_pct"]
                vr = wyck["vol_compression_ratio"]

                if preset == "Wave 1 Hunter (1-5 ημερών, MC ≥ $100K)":
                    if not (0.5 <= t["age_days"] <= 7 and t["market_cap"] >= 100_000 and ath_mc >= 800_000):
                        progress.progress((idx + 1) / max(1, len(tokens)))
                        continue
                elif preset == "Mid-Cap Fib Runners (ATH $3M–$10M)":
                    if not (3_000_000 <= ath_mc <= 12_000_000 and t["market_cap"] >= 100_000):
                        progress.progress((idx + 1) / max(1, len(tokens)))
                        continue
                elif preset == "Meta Setters / High-Cap (ATH $10M+)":
                    if not (ath_mc >= 10_000_000):
                        progress.progress((idx + 1) / max(1, len(tokens)))
                        continue

                apex = score_apex_setup(
                    ath_mc=ath_mc,
                    current_mc=t["market_cap"],
                    drawdown_pct=dd,
                    vol_compression_ratio=vr,
                    liquidity_usd=t["liquidity_usd"],
                    age_days=t["age_days"],
                    buys_24h=t["buys_24h"],
                    sells_24h=t["sells_24h"],
                )
                fibs = wyck.get("fibs_mc", {})
                rows.append(
                    {
                        "Symbol": t["symbol"],
                        "APEX Score": apex["total_score"],
                        "Verdict": apex["verdict"],
                        "Wave": classify_wave(ath_mc, t["age_days"]),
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
                progress.progress((idx + 1) / max(1, len(tokens)))
            progress.empty()
            st.session_state["scan_df"] = pd.DataFrame(rows)

    scan_df = st.session_state.get("scan_df", pd.DataFrame())
    if scan_df.empty:
        st.warning("Δεν βρέθηκαν tokens για αυτό το φίλτρο. Δοκίμασε 'Custom / All Solana Trending'.")
    else:
        scan_df = scan_df.sort_values(by="APEX Score", ascending=False).reset_index(drop=True)
        display_cols = [
            "Symbol", "APEX Score", "Verdict", "Current MC", "ATH MC",
            "Drawdown %", "Fib 0.618", "Fib 0.786", "TP 1.618", "Vol Ratio", "Age (d)", "GMGN", "Nansen", "CA"
        ]
        st.dataframe(
            scan_df[display_cols],
            use_container_width=True,
            hide_index=True,
            column_config={
                "APEX Score": st.column_config.ProgressColumn("APEX Score", min_value=0, max_value=100, format="%d"),
                "Drawdown %": st.column_config.NumberColumn("Drawdown %", format="-%.1f%%"),
                "GMGN": st.column_config.LinkColumn("GMGN", display_text="Open GMGN"),
                "Nansen": st.column_config.LinkColumn("Nansen AI", display_text="Check Smart Money"),
            },
        )


# ==============================================================================
# TAB 2: DEEP TOKEN INSPECTOR
# ==============================================================================
with tab_inspector:
    st.subheader("🔬 Deep Token Inspector — Ανάλυση Οποιουδήποτε Solana Memecoin")
    c1, c2, c3 = st.columns([3, 1, 1])
    with c1:
        query_ca = st.text_input("Βάλε Solana Contract Address (CA) ή Ticker", placeholder="π.χ. DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263 ή WIF")
    with c2:
        tf_choice = st.selectbox("Timeframe Κεριών", ["4h (Swing)", "1h (Intraday)", "15m (Scalp/Wave 1)"])
    with c3:
        st.write("")
        inspect_btn = st.button("🔎 Ανάλυση APEX", type="primary", use_container_width=True)

    c_sm1, c_sm2, c_sm3 = st.columns(3)
    with c_sm1:
        sm_status = st.selectbox(
            "Nansen AI Smart Money Status",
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
            [
                "Viral Narrative / Meme",
                "Tech / Launchpad / Stock-Paired / Altcoin",
                "Tweet / Small Trend",
            ],
        )

    if inspect_btn and query_ca:
        with st.spinner("Φορτώνω live data & ιστορικά κεριά..."):
            matches = search_solana_token(query_ca)
            if not matches:
                st.error("Δεν βρέθηκε Solana token με αυτό το CA/Ticker.")
            else:
                st.session_state["inspected_token"] = matches[0]

    tok = st.session_state.get("inspected_token")
    if tok:
        tf_map = {"4h (Swing)": ("hour", 4, 150), "1h (Intraday)": ("hour", 1, 168), "15m (Scalp/Wave 1)": ("minute", 15, 180)}
        tf_unit, tf_agg, tf_lim = tf_map[tf_choice]
        df_c = fetch_ohlcv_geckoterminal(tok["pair_address"], timeframe=tf_unit, aggregate=tf_agg, limit=tf_lim)
        wyck = analyze_candles_and_wyckoff(df_c, tok["market_cap"], tok["price_usd"], ignore_mev_wicks=ignore_mev)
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
        )

        st.markdown(f"### {tok['name']} (`{tok['symbol']}`) — **{apex['verdict']}**")
        l1, l2, l3, l4 = st.columns(4)
        l1.link_button("🟢 Άνοιγμα σε GMGN", tok["gmgn_url"], use_container_width=True)
        l2.link_button("🔵 Έλεγχος Nansen Smart Money", tok["nansen_url"], use_container_width=True)
        l3.link_button("📊 DexScreener", tok["dexscreener_url"], use_container_width=True)
        l4.metric("APEX Score", f"{apex['total_score']} / 100", apex["zone_label"])

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Current MC", fmt_usd(tok["market_cap"]), f"{tok['chg_24h']:+.1f}% (24h)")
        k2.metric("True ATH MC", fmt_usd(wyck["ath_mc"]), f"-{wyck['drawdown_pct']:.1f}% από ATH")
        k3.metric("Liquidity", fmt_usd(tok["liquidity_usd"]), f"Age: {tok['age_days']:.1f}d")
        k4.metric("24h Volume", fmt_usd(tok["vol_24h"]), f"Vol Ratio: {wyck['vol_compression_ratio']*100:.0f}%")
        k5.metric("Wave Status", classify_wave(wyck["ath_mc"], tok["age_days"]).split("—")[0].strip())

        st.info(f"**Wyckoff State:** {wyck['wyckoff_state']}")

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
                        x=df_plot["time"],
                        open=df_plot["open"],
                        high=df_plot["high"],
                        low=df_plot["low"],
                        close=df_plot["close"],
                        name="Market Cap ($)",
                    ),
                    row=1, col=1,
                )
                fig.add_trace(
                    go.Bar(x=df_plot["time"], y=df_plot["volume"], name="Volume ($)", marker_color="#388bfd", opacity=0.6),
                    row=2, col=1,
                )

                fibs_mc = wyck["fibs_mc"]
                for label, yval, color, dash in [
                    ("ATH (1.00)", fibs_mc["ath"], "#f0883e", "dot"),
                    ("Fib 0.50 (Sell Zone)", fibs_mc["fib_050"], "#8b949e", "dash"),
                    ("Fib 0.618 (BUY ZONE 1)", fibs_mc["fib_618"], "#3fb950", "solid"),
                    ("Fib 0.786 (SNIPER BUY)", fibs_mc["fib_786"], "#00e676", "solid"),
                    ("Fib 0.886 (INVALIDATION)", fibs_mc["fib_886"], "#f85149", "dash"),
                ]:
                    fig.add_hline(
                        y=yval, line_color=color, line_dash=dash,
                        annotation_text=f"{label}: {fmt_usd(yval)}", annotation_position="top right", row=1, col=1
                    )

                fig.update_layout(
                    template="plotly_dark", height=520, margin=dict(l=10, r=10, t=30, b=10),
                    xaxis_rangeslider_visible=False, title=f"{tok['symbol']} — Market Cap Chart + Tyrelle Fib Levels",
                )
                st.plotly_chart(fig, use_container_width=True)

        with col_reasons:
            st.markdown("#### 🧠 APEX Breakdown")
            st.write(f"**A (ATH):** {apex['score_a']}/25  |  **P (Smart Money):** {apex['score_p']}/25")
            st.write(f"**E (Fib Zone):** {apex['score_e']}/25  |  **X (Wyckoff Vol):** {apex['score_x']}/25")
            st.divider()
            for r in apex["reasons"]:
                st.write(r)

        if wyck.get("fibs_mc"):
            st.divider()
            st.subheader("⚔️ Αυτόματο Πλάνο Entry, Stop-Loss & Take-Profit")
            m1, m2 = st.columns(2)
            with m1:
                entry_style = st.selectbox(
                    "Στυλ Εισόδου",
                    ["Ladder (40% @ 0.618 + 60% @ 0.786)", "Single Entry @ 0.618", "Sniper Entry @ 0.786", "Market Entry (Τρέχουσα Τιμή)"],
                    key="insp_entry_style",
                )
            with m2:
                sl_mode = st.selectbox(
                    "Μέθοδος Stop-Loss",
                    ["Tight Stop (20% κάτω από Entry)", "Structural Stop (Κάτω από Fib 0.886)", "Max Wide Stop (40% κάτω από Entry)"],
                    key="insp_sl_mode",
                )

            plan = build_trade_plan(
                portfolio_sol=portfolio_sol,
                risk_per_trade_sol=risk_per_trade_sol,
                sol_price_usd=sol_price,
                fibs_mc=wyck["fibs_mc"],
                current_mc=tok["market_cap"],
                play_type=play_type,
                entry_style=entry_style,
                sl_mode=sl_mode,
            )

            p1, p2, p3, p4 = st.columns(4)
            p1.metric("Προτεινόμενη Θέση", f"{plan['position_sol']:.2f} SOL", fmt_usd(plan["position_usd"]))
            p2.metric("Μέση Τιμή Εισόδου (MC)", fmt_usd(plan["avg_entry_mc"]), f"SL: {fmt_usd(plan['sl_mc'])} (-{plan['stop_pct']:.1f}%)")
            p3.metric("Αναμενόμενο Κέρδος", f"+{plan['expected_profit_sol']:.2f} SOL", f"{plan['weighted_mult']:.2f}x")
            p4.metric("Risk / Reward", f"1 : {plan['rr_ratio']:.1f}", f"Breakeven WR: {plan['breakeven_winrate']:.0f}%")
            st.success(plan["mgmt_note"])

            t_col1, t_col2 = st.columns(2)
            with t_col1:
                df_e = pd.DataFrame(plan["entries"])
                df_e["Target MC ($)"] = df_e["Target MC ($)"].apply(fmt_usd)
                df_e["Size (SOL)"] = df_e["Alloc (%)"].apply(lambda x: f"{plan['position_sol']*x/100:.2f} SOL")
                st.dataframe(df_e, use_container_width=True, hide_index=True)
            with t_col2:
                df_tp = pd.DataFrame(plan["tps"])
                df_tp["Multiple"] = df_tp["Target MC ($)"].apply(lambda x: f"{x/plan['avg_entry_mc']:.2f}x")
                df_tp["Target MC ($)"] = df_tp["Target MC ($)"].apply(fmt_usd)
                st.dataframe(df_tp, use_container_width=True, hide_index=True)


# ==============================================================================
# TAB 3: MANUAL POSITION SIZER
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
        st.info(man_plan["mgmt_note"])


# ==============================================================================
# TAB 4: TYRELLE PLAYBOOK
# ==============================================================================
with tab_playbook:
    st.subheader("📖 Ο Κώδικας του Tyrelle (Αφομοιωμένος από 18 Βίντεο)")
    st.markdown(
        """
        ### 1. Το Πλαίσιο APEX
        * **A — ATH Market Cap:** Όσο ψηλότερο το ATH ($4M, $10M, $20M+), τόσο πιο ισχυρά είναι τα Fib levels.
        * **P — Positioning (Smart Money):** Έλεγχος στο **Nansen AI** (δωρεάν για Solana). Θέλεις **Smart Money Divergence**.
        * **E — Extension:** Είσοδος στο **0.618 / 0.786**, στόχος **1.618 / 2.618** (5x–20x). Ακόμα και με **30% win rate** βγαίνεις μπροστά.
        * **X — eXchange Volume (Wyckoff):** Αγοράζουμε σε χαμηλό όγκο (συσσώρευση) και πουλάμε στο FOMO.

        ### 2. Μοντέλο 3 Κυμάτων & $20M Meta Rule
        * **Wave 1 ($2M–$7M ATH → 60–70% dip):** Εδώ πεθαίνει το 90%.
        * **Wave 2 ($20M–$100M ATH):** Εδώ βγάζεις το **75% της θέσης σου** (ποτέ round-trip!).
        * **Wave 3 ($300M–$1B):** Μόνο 15–25% moonbag.
        """
    )


# ==============================================================================
# TAB 5: ZERO LOOK-AHEAD BACKTEST ENGINE
# ==============================================================================
with tab_backtest:
    st.subheader("🧪 Strict Point-in-Time (Zero Look-Ahead) Backtest Engine")
    st.info(
        "**Εγγυήσεις Μηδενικού Look-Ahead Bias:** Σε κάθε κερί $t$, το Running ATH, τα Fib levels και το Wyckoff Volume υπολογίζονται "
        "**αποκλειστικά από τα κεριά $0 \\dots t-1$**. Αν στο ίδιο κερί χτυπηθούν SL και TP, εκτελείται **πρώτα το SL**. "
        "Περιλαμβάνει **GMGN fee (1% buy + 1% sell)** και ρυθμιζόμενο **slippage**."
    )

    bt_mode = st.radio(
        "Λειτουργία Backtest",
        ["1️⃣ Single Token Replay (Συγκεκριμένο CA / Ticker)", "2️⃣ Multi-Coin Portfolio Batch Backtest (Top N Solana Tokens)"],
        horizontal=True,
    )

    # Shared Backtest Parameters
    p_c1, p_c2, p_c3, p_c4 = st.columns(4)
    with p_c1:
        bt_entry_fib = st.selectbox("Επίπεδο Εισόδου (Limit)", ["0.786", "0.618"])
        bt_tf = st.selectbox("Timeframe", ["1h (έως ~40 ημέρες)", "4h (έως ~150 ημέρες)", "15m (έως ~10 ημέρες)"])
    with p_c2:
        bt_sl_mode = st.selectbox("Stop-Loss Rule", ["Tight 20%", "Below 0.886 Fib", "Wide 40%"])
        bt_be_tp1 = st.checkbox("Μετακίνηση SL σε Breakeven μετά το TP1", value=True)
    with p_c3:
        bt_min_ath = st.number_input("Min Running ATH MC ($)", min_value=100_000.0, value=500_000.0, step=250_000.0)
        bt_max_vol = st.slider("Max Wyckoff Vol Ratio (0.35 = πολύ ήσυχο)", 0.20, 1.00, 0.70, step=0.05)
    with p_c4:
        bt_fee = st.number_input("GMGN Fee % (ανά πλευρά)", min_value=0.0, max_value=5.0, value=1.0, step=0.25)
        bt_slip = st.number_input("Slippage % (ανά πλευρά)", min_value=0.0, max_value=15.0, value=2.0, step=0.5)

    tf_bt_map = {
        "1h (έως ~40 ημέρες)": ("hour", 1, 1000),
        "4h (έως ~150 ημέρες)": ("hour", 4, 1000),
        "15m (έως ~10 ημέρες)": ("minute", 15, 1000),
    }
    bt_unit, bt_agg, bt_lim = tf_bt_map[bt_tf]

    if bt_mode.startswith("1️⃣"):
        sc1, sc2 = st.columns([3, 1])
        with sc1:
            bt_query = st.text_input("Solana CA ή Ticker για Backtest", placeholder="π.χ. WIF, BONK, POPCAT ή Solana CA")
        with sc2:
            st.write("")
            run_single_bt = st.button("▶️ Τρέξε Single Backtest", type="primary", use_container_width=True)

        if run_single_bt and bt_query:
            with st.spinner("Φορτώνω ιστορικά κεριά & τρέχω Point-in-Time προσομοίωση..."):
                matches = search_solana_token(bt_query)
                if not matches:
                    st.error("Δεν βρέθηκε Solana token.")
                else:
                    tk = matches[0]
                    df_hist = fetch_ohlcv_geckoterminal(tk["pair_address"], timeframe=bt_unit, aggregate=bt_agg, limit=bt_lim)
                    if df_hist.empty or len(df_hist) < 20:
                        st.warning("Δεν υπάρχουν αρκετά ιστορικά κεριά στο GeckoTerminal για αυτό το token.")
                    else:
                        res = run_zero_lookahead_backtest(
                            df=df_hist,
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
                        )
                        m = res["metrics"]
                        st.markdown(f"### Αποτελέσματα Replay: **{tk['symbol']}** ({len(df_hist)} κεριά)")
                        m1, m2, m3, m4, m5, m6 = st.columns(6)
                        m1.metric("Trades", m["total_trades"], f"{m['wins']}W / {m['losses']}L")
                        m2.metric("Win Rate", f"{m['win_rate']:.1f}%")
                        m3.metric("Net PnL (SOL)", f"{m['net_pnl_sol']:+.2f} SOL", f"{m['net_roi_pct']:+.1f}%")
                        m4.metric("Profit Factor", f"{m['profit_factor']:.2f}")
                        m5.metric("Max Drawdown", f"-{m['max_dd_pct']:.1f}%")
                        m6.metric("Fees + Slippage", f"-{m['total_friction_sol']:.2f} SOL")

                        # Chart with Entry/Exit markers
                        supply_est = tk["market_cap"] / tk["price_usd"]
                        df_p = df_hist.copy()
                        for col in ["open", "high", "low", "close"]:
                            df_p[col] = df_p[col] * supply_est

                        fig_bt = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.7, 0.3])
                        fig_bt.add_trace(
                            go.Candlestick(
                                x=df_p["time"], open=df_p["open"], high=df_p["high"], low=df_p["low"], close=df_p["close"], name="MC ($)"
                            ),
                            row=1, col=1,
                        )
                        if res["trades"]:
                            tdf = pd.DataFrame(res["trades"])
                            fig_bt.add_trace(
                                go.Scatter(
                                    x=tdf["Entry Time"], y=tdf["Entry MC ($)"], mode="markers",
                                    marker=dict(symbol="triangle-up", size=14, color="#00e676"), name="Limit Entry"
                                ),
                                row=1, col=1,
                            )
                            fig_bt.add_trace(
                                go.Scatter(
                                    x=tdf["Exit Time"], y=tdf["Exit MC ($)"], mode="markers",
                                    marker=dict(symbol="x", size=12, color="#f85149"), name="Final Exit"
                                ),
                                row=1, col=1,
                            )

                        eq_df = res["equity_curve"]
                        if not eq_df.empty:
                            fig_bt.add_trace(
                                go.Scatter(x=eq_df["time"], y=eq_df["equity_sol"], mode="lines", name="Equity (SOL)", line=dict(color="#58a6ff", width=2)),
                                row=2, col=1,
                            )
                        fig_bt.update_layout(
                            template="plotly_dark", height=580, xaxis_rangeslider_visible=False,
                            margin=dict(l=10, r=10, t=30, b=10), title=f"{tk['symbol']} — Zero Look-Ahead Replay & Equity Curve"
                        )
                        st.plotly_chart(fig_bt, use_container_width=True)

                        if res["trades"]:
                            tdf_show = pd.DataFrame(res["trades"])
                            for col in ["ATH MC ($)", "Entry MC ($)", "Exit MC ($)"]:
                                tdf_show[col] = tdf_show[col].apply(fmt_usd)
                            st.dataframe(tdf_show, use_container_width=True, hide_index=True)
                        else:
                            st.warning("Δεν ενεργοποιήθηκε κανένα trade με αυτές τις παραμέτρους (δοκίμασε χαμηλότερο Min Running ATH ή 0.618 Entry).")

    else:
        bc1, bc2 = st.columns([2, 1])
        with bc1:
            batch_n = st.slider("Αριθμός Solana Tokens για Batch Backtest", 5, 25, 12)
        with bc2:
            st.write("")
            run_batch_bt = st.button("🚀 Τρέξε Portfolio Batch Backtest", type="primary", use_container_width=True)

        if run_batch_bt:
            with st.spinner(f"Τρέχω Zero Look-Ahead Backtest σε {batch_n} Solana tokens..."):
                tokens = fetch_solana_trending_tokens(limit=batch_n)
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
                        )
                        all_trades.extend(r["trades"])
                        total_friction += r["metrics"]["total_friction_sol"]
                    prog.progress((idx + 1) / max(1, len(tokens)))
                prog.empty()

                if not all_trades:
                    st.warning("Δεν βρέθηκαν trades στο batch. Χαλάρωσε το Min Running ATH MC ή το Max Wyckoff Vol Ratio.")
                else:
                    tdf_all = pd.DataFrame(all_trades).sort_values("Exit Time").reset_index(drop=True)
                    # Build chronological portfolio equity curve
                    eq_vals = []
                    cur_eq = portfolio_sol
                    pk_eq = portfolio_sol
                    max_dd = 0.0
                    for _, row in tdf_all.iterrows():
                        cur_eq += row["PnL (SOL)"]
                        pk_eq = max(pk_eq, cur_eq)
                        dd = ((pk_eq - cur_eq) / pk_eq) * 100.0 if pk_eq > 0 else 0.0
                        max_dd = max(max_dd, dd)
                        eq_vals.append(cur_eq)
                    tdf_all["Portfolio Equity (SOL)"] = eq_vals

                    bm = compute_backtest_metrics(all_trades, portfolio_sol, cur_eq, max_dd, total_friction)
                    b1, b2, b3, b4, b5, b6 = st.columns(6)
                    b1.metric("Σύνολο Trades", bm["total_trades"], f"{bm['wins']}W / {bm['losses']}L")
                    b2.metric("Win Rate", f"{bm['win_rate']:.1f}%")
                    b3.metric("Net PnL (SOL)", f"{bm['net_pnl_sol']:+.2f} SOL", f"{bm['net_roi_pct']:+.1f}%")
                    b4.metric("Profit Factor", f"{bm['profit_factor']:.2f}")
                    b5.metric("Expectancy / Trade", f"{bm['expectancy_sol']:+.3f} SOL")
                    b6.metric("Max Drawdown", f"-{bm['max_dd_pct']:.1f}%")

                    fig_eq = go.Figure()
                    fig_eq.add_trace(
                        go.Scatter(
                            x=tdf_all["Exit Time"], y=tdf_all["Portfolio Equity (SOL)"],
                            mode="lines+markers", line=dict(color="#3fb950", width=2.5), name="Portfolio Equity (SOL)"
                        )
                    )
                    fig_eq.add_hline(y=portfolio_sol, line_dash="dash", line_color="#8b949e", annotation_text="Starting SOL")
                    fig_eq.update_layout(
                        template="plotly_dark", height=380, margin=dict(l=10, r=10, t=30, b=10),
                        title="Χρονολογική Καμπύλη Κεφαλαίου (Portfolio Equity Curve — Zero Look-Ahead)"
                    )
                    st.plotly_chart(fig_eq, use_container_width=True)

                    tdf_disp = tdf_all.copy()
                    for col in ["ATH MC ($)", "Entry MC ($)", "Exit MC ($)"]:
                        tdf_disp[col] = tdf_disp[col].apply(fmt_usd)
                    st.dataframe(tdf_disp, use_container_width=True, hide_index=True)
