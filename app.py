import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime
import plotly.graph_objects as go

from engine.data_feeds import (
    ESPN_LEAGUES,
    FD_LEAGUES,
    ODDS_API_SPORTS,
    fetch_all_espn_matches,
    fetch_multiple_standings,
    fetch_espn_match_summary,
    parse_espn_stats,
    calc_live_pressure,
    load_fd_csv,
    fetch_google_news,
    fetch_odds_api,
)
from engine.quant_model import (
    run_point_in_time_backtest,
    scan_historical_surebets,
)
from engine.ticket_builder import (
    analyze_daily_slate,
    build_daily_tickets,
)

# ==============================================================================
# PAGE CONFIG & INSTITUTIONAL DARK STYLING
# ==============================================================================
st.set_page_config(
    page_title="QUANT PITCH v2 // Sports Intelligence, Parlays & Arbitrage Terminal",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    .stApp { background-color: #070B12; color: #E5EDF5; }
    section[data-testid="stSidebar"] { background-color: #0B111D; border-right: 1px solid #1C2940; }

    .terminal-header {
        background: linear-gradient(135deg, #0D1726 0%, #09131F 55%, #082924 100%);
        border: 1px solid #1B3A4B;
        border-left: 4px solid #00F5A0;
        border-radius: 12px;
        padding: 18px 24px;
        margin-bottom: 18px;
    }
    .terminal-title { font-size: 1.75rem; font-weight: 800; letter-spacing: 0.6px; color: #FFFFFF; margin: 0; }
    .terminal-sub { color: #8EA4C0; font-size: 0.92rem; margin-top: 4px; }

    .match-card {
        background: #0D1522;
        border: 1px solid #1B2A41;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 10px;
    }
    .ticket-box {
        background: linear-gradient(145deg, #0D1726 0%, #0A1320 100%);
        border: 1px solid #20344F;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 16px;
    }
    .fire-box {
        background: linear-gradient(135deg, #240D12 0%, #170F1E 50%, #0D1522 100%);
        border: 1.5px solid #FF5E3A;
        border-left: 5px solid #FF5E3A;
        border-radius: 14px;
        padding: 18px 22px;
        margin-bottom: 16px;
    }
    .joker-box {
        background: linear-gradient(135deg, #1A1030 0%, #10162B 60%, #0B1B2B 100%);
        border: 1.5px solid #A855F7;
        border-left: 5px solid #C084FC;
        border-radius: 14px;
        padding: 18px 22px;
        margin-bottom: 16px;
    }
    .arb-card {
        background: linear-gradient(135deg, #09211B 0%, #0D1726 100%);
        border: 1px solid #00F5A0;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 12px;
    }
    .leg-row {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid #1E2E47;
        border-radius: 10px;
        padding: 12px 14px;
        margin-top: 10px;
    }
    .live-badge {
        display: inline-block; background: rgba(255, 59, 92, 0.16); color: #FF4D6D;
        border: 1px solid #FF4D6D; border-radius: 999px; padding: 2px 10px; font-size: 0.75rem; font-weight: 700;
    }
    .pre-badge {
        display: inline-block; background: rgba(0, 217, 245, 0.12); color: #00D9F5;
        border: 1px solid #00D9F5; border-radius: 999px; padding: 2px 10px; font-size: 0.75rem; font-weight: 700;
    }
    .ft-badge {
        display: inline-block; background: rgba(142, 164, 192, 0.14); color: #9CB0C9;
        border: 1px solid #3C4F6B; border-radius: 999px; padding: 2px 10px; font-size: 0.75rem; font-weight: 700;
    }
    .odd-pill {
        display: inline-block; background: rgba(0, 245, 160, 0.14); color: #00F5A0;
        border: 1px solid #00F5A0; border-radius: 8px; padding: 2px 10px; font-weight: 800; font-size: 0.9rem;
    }
    .alert-box {
        background: rgba(0, 245, 160, 0.10); border: 1px solid #00F5A0;
        border-radius: 8px; padding: 8px 12px; margin-top: 8px; font-size: 0.85rem; color: #B8FFE4;
    }
    .danger-box {
        background: rgba(255, 77, 109, 0.12); border: 1px solid #FF4D6D;
        border-radius: 8px; padding: 8px 12px; margin-top: 8px; font-size: 0.85rem; color: #FFD0D8;
    }
    div[data-testid="metric-container"] {
        background-color: #0D1522; border: 1px solid #1B2A41; border-radius: 10px; padding: 12px 16px;
    }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; flex-wrap: wrap; }
    .stTabs [data-baseweb="tab"] {
        background-color: #0D1522; border: 1px solid #1C2940; border-radius: 8px;
        padding: 8px 16px; color: #9CB0C9; font-weight: 600;
    }
    .stTabs [aria-selected="true"] {
        background-color: #112A33 !important; border-color: #00F5A0 !important; color: #00F5A0 !important;
    }
</style>
""",
    unsafe_allow_html=True,
)


# ==============================================================================
# CACHED WRAPPERS FOR STREAMLIT PERFORMANCE
# ==============================================================================
@st.cache_data(ttl=45, show_spinner=False)
def cached_espn_matches(selected_labels_tuple, date_str):
    return fetch_all_espn_matches(list(selected_labels_tuple), date_str=date_str)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_standings(slugs_tuple):
    return fetch_multiple_standings(list(slugs_tuple))


@st.cache_data(ttl=30, show_spinner=False)
def cached_match_summary(league_slug, event_id):
    return fetch_espn_match_summary(league_slug, event_id)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_fd_csv(season_code, league_code):
    return load_fd_csv(season_code, league_code)


@st.cache_data(ttl=300, show_spinner=False)
def cached_google_news(query, lang):
    return fetch_google_news(query, lang=lang)


def render_ticket_card(title, subtitle, ticket_dict, css_class="ticket-box", suggested_stake=10.0):
    """Render a parlay ticket card (Δυάδα / Τριάδα / Φωτιά / Τζόκερ) with full 'ΓΙΑΤΙ' reasons."""
    legs = ticket_dict.get("legs", [])
    tot_odd = ticket_dict.get("total_odd", 0.0)
    if not legs:
        st.info(f"Δεν βρέθηκαν αρκετοί διαθέσιμοι αγώνες σήμερα για το **{title}**. Δοκίμασε να επιλέξεις περισσότερες λίγκες από το αριστερό μενού ή άλλη ημερομηνία.")
        return

    pot_return = suggested_stake * tot_odd
    st.markdown(
        f"""
        <div class="{css_class}">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                <div>
                    <span style="font-size:1.25rem; font-weight:800; color:#FFFFFF;">{title}</span><br>
                    <span style="font-size:0.86rem; color:#9CB0C9;">{subtitle}</span>
                </div>
                <div style="text-align:right;">
                    <span class="odd-pill">Συνολική Απόδοση: {tot_odd:.2f}</span><br>
                    <small style="color:#8EA4C0;">Με €{suggested_stake:.0f} → Επιστροφή <b>€{pot_return:.2f}</b></small>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for idx, leg in enumerate(legs, start=1):
        edge_color = "#00F5A0" if leg["edge_pct"] >= 0 else "#FBBF24"
        st.markdown(
            f"""
            <div class="leg-row">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap;">
                    <span><b>#{idx} • {leg['match']}</b> <small style="color:#8EA4C0;">({leg['league']} • {leg['kickoff']})</small></span>
                    <span>
                        <b style="color:#00D9F5;">{leg['pick_label']}</b> &nbsp;
                        <span class="odd-pill">@ {leg['odd']:.2f}</span>
                        <small style="color:#8EA4C0;">({leg['odds_type']})</small>
                    </span>
                </div>
                <div style="margin-top:6px; font-size:0.84rem; color:#C4D4E4;">
                    📊 Πιθανότητα Μοντέλου: <b>{leg['prob_pct']}%</b> | Fair Odd: <b>{leg['fair_odd']}</b> |
                    Edge: <b style="color:{edge_color};">{leg['edge_pct']:+.1f}%</b> |
                    Confidence: <b>{leg['conf_score']}/100</b> |
                    Πιθανό Σκορ: <b>{leg['likely_score']}</b>
                </div>
                <div style="margin-top:6px; font-size:0.86rem; color:#DCE7F2; line-height:1.45;">
                    💡 <b>ΓΙΑΤΙ:</b> {leg['reason']}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.write("")


def analyze_odds_events(events, stake_total=100.0):
    """Find Surebets (Arbitrage), Pinnacle Sharp vs Soft +EV, and Dropping Odds (Steam)."""
    if "odds_snapshots" not in st.session_state:
        st.session_state["odds_snapshots"] = {}

    surebets, ev_spots, steam_alerts = [], [], []

    for ev in events:
        ev_id = ev.get("id")
        match_title = f"{ev.get('home_team')} vs {ev.get('away_team')}"
        commence = ev.get("commence_time", "")[:16].replace("T", " ")
        bookmakers = ev.get("bookmakers", [])
        if not bookmakers:
            continue

        for mkt_key in ["h2h", "totals"]:
            outcome_books = {}
            pinnacle_prices = {}

            for bm in bookmakers:
                bm_key = bm.get("key", "")
                bm_title = bm.get("title", bm_key)
                mkt = next((m for m in bm.get("markets", []) if m.get("key") == mkt_key), None)
                if not mkt:
                    continue
                for oc in mkt.get("outcomes", []):
                    name = oc.get("name", "")
                    point = oc.get("point", None)
                    label = f"{name} ({point})" if point is not None else name
                    price = float(oc.get("price", 0.0))
                    if price <= 1.01:
                        continue
                    outcome_books.setdefault(label, []).append((bm_title, price))
                    if bm_key == "pinnacle":
                        pinnacle_prices[label] = price

            # 1) SUREBET CHECK
            groups_to_check = []
            if mkt_key == "h2h" and len(outcome_books) in (2, 3):
                groups_to_check.append(("1X2", outcome_books))
            elif mkt_key == "totals":
                by_point = {}
                for lbl, lst in outcome_books.items():
                    if "(" in lbl and ")" in lbl:
                        pt = lbl.split("(")[1].split(")")[0]
                        by_point.setdefault(pt, {})[lbl] = lst
                for pt, sub in by_point.items():
                    if len(sub) == 2:
                        groups_to_check.append((f"Totals {pt}", sub))

            for grp_name, sub_dict in groups_to_check:
                best = {}
                for lbl, lst in sub_dict.items():
                    best_bm, best_price = max(lst, key=lambda x: x[1])
                    best[lbl] = (best_bm, best_price)
                inv_sum = sum(1.0 / v[1] for v in best.values())
                if inv_sum < 1.0:
                    profit_pct = ((1.0 / inv_sum) - 1.0) * 100.0
                    guaranteed_eur = stake_total * ((1.0 / inv_sum) - 1.0)
                    legs = []
                    for lbl, (bm_name, pr) in best.items():
                        leg_stake = (stake_total / pr) / inv_sum
                        legs.append(f"{lbl}: <b>{pr:.2f}</b> ({bm_name}) → Βάλε <b>€{leg_stake:.2f}</b>")
                    surebets.append(
                        {
                            "Match": match_title,
                            "Kickoff (UTC)": commence,
                            "Market": grp_name,
                            "Profit %": round(profit_pct, 2),
                            "Guaranteed €": round(guaranteed_eur, 2),
                            "Execution Plan": " | ".join(legs),
                        }
                    )

            # 2) SHARP (PINNACLE) VS SOFT (+EV)
            if len(pinnacle_prices) >= 2:
                pin_groups = []
                if mkt_key == "h2h":
                    pin_groups.append(pinnacle_prices)
                else:
                    pt_map = {}
                    for lbl, pr in pinnacle_prices.items():
                        if "(" in lbl:
                            pt = lbl.split("(")[1].split(")")[0]
                            pt_map.setdefault(pt, {})[lbl] = pr
                    for pt, sub in pt_map.items():
                        if len(sub) == 2:
                            pin_groups.append(sub)

                for pg in pin_groups:
                    overround = sum(1.0 / p for p in pg.values())
                    for lbl, pin_odd in pg.items():
                        true_prob = (1.0 / pin_odd) / overround
                        fair_odd = 1.0 / true_prob
                        for bm_title, soft_odd in outcome_books.get(lbl, []):
                            if "pinnacle" in bm_title.lower():
                                continue
                            ev_pct = ((true_prob * soft_odd) - 1.0) * 100.0
                            if ev_pct >= 2.0:
                                ev_spots.append(
                                    {
                                        "Match": match_title,
                                        "Kickoff (UTC)": commence,
                                        "Market": mkt_key.upper(),
                                        "Selection": lbl,
                                        "Soft Book": bm_title,
                                        "Soft Odd": round(soft_odd, 2),
                                        "Pinnacle Odd": round(pin_odd, 2),
                                        "Fair Odd": round(fair_odd, 2),
                                        "+EV %": round(ev_pct, 2),
                                    }
                                )

            # 3) DROPPING ODDS / STEAM DETECTOR
            for lbl, lst in outcome_books.items():
                avg_odd = float(np.mean([x[1] for x in lst]))
                snap_key = f"{ev_id}|{mkt_key}|{lbl}"
                if snap_key not in st.session_state["odds_snapshots"]:
                    st.session_state["odds_snapshots"][snap_key] = {
                        "first_odd": avg_odd,
                        "first_time": datetime.now().strftime("%H:%M:%S"),
                    }
                else:
                    first_odd = st.session_state["odds_snapshots"][snap_key]["first_odd"]
                    drop_pct = ((first_odd - avg_odd) / first_odd) * 100.0
                    if abs(drop_pct) >= 3.0:
                        steam_alerts.append(
                            {
                                "Match": match_title,
                                "Market": mkt_key.upper(),
                                "Selection": lbl,
                                "First Seen": round(first_odd, 2),
                                "Current Avg": round(avg_odd, 2),
                                "Drop %": round(drop_pct, 2),
                                "Signal": "🔥 SHARP STEAM (DROP)" if drop_pct > 0 else "❄️ DRIFTING UP",
                            }
                        )

    return (
        pd.DataFrame(surebets).sort_values("Profit %", ascending=False) if surebets else pd.DataFrame(),
        pd.DataFrame(ev_spots).sort_values("+EV %", ascending=False) if ev_spots else pd.DataFrame(),
        pd.DataFrame(steam_alerts).sort_values("Drop %", ascending=False) if steam_alerts else pd.DataFrame(),
    )


# ==============================================================================
# SIDEBAR CONTROLS
# ==============================================================================
with st.sidebar:
    st.markdown("## ⚡ QUANT PITCH v2.0")
    st.caption("Daily Parlays • Live Momentum • Surebets • Point-in-Time Backtest")
    st.divider()

    st.markdown("### 📅 Ημερομηνία & Λίγκες")
    global_date = st.date_input("Ημερομηνία Κουπονιού", value=datetime.now())
    selected_espn_leagues = st.multiselect(
        "Ενεργά Πρωταθλήματα (100% Free):",
        options=list(ESPN_LEAGUES.keys()),
        default=[
            "🇬🇷 Super League Greece",
            "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League",
            "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Championship",
            "🇪🇸 La Liga",
            "🇮🇹 Serie A",
            "🇩🇪 Bundesliga",
            "🇫🇷 Ligue 1",
            "🏆 Champions League",
            "🏆 Europa League",
            "🏆 Conference League",
            "🇳🇱 Eredivisie",
            "🇵🇹 Liga Portugal",
            "🇹🇷 Super Lig",
        ],
    )

    st.divider()
    st.markdown("### 💼 Κεφάλαιο & API Key")
    daily_unit = st.number_input("Βασική Μονάδα / Ποντάρισμα Δελτίου (€)", min_value=5.0, max_value=5000.0, value=20.0, step=5.0)
    surebet_stake = st.number_input("Κεφάλαιο Surebet (€)", min_value=10.0, max_value=50000.0, value=100.0, step=10.0)
    odds_api_key = st.text_input(
        "The Odds API Key (Προαιρετικό • 0€)",
        type="password",
        help="Δωρεάν εγγραφή χωρίς κάρτα στο the-odds-api.com (500 requests/μήνα) για το Live Surebet & Pinnacle Smart Money Scanner.",
    )

    st.divider()
    st.info("💡 **100% Free Core:** Προτάσεις Ημέρας, Παρολί (Φωτιά & Τζόκερ), Live Scores/Stats, Ειδήσεις & Backtester δουλεύουν αμέσως χωρίς κανένα κλειδί!")

# ==============================================================================
# MAIN HEADER
# ==============================================================================
st.markdown(
    """
<div class="terminal-header">
    <p class="terminal-title">⚡ QUANT PITCH v2.0 // SPORTS INTELLIGENCE & PARLAY TERMINAL</p>
    <p class="terminal-sub">Προτάσεις Ημέρας • Δυάδες & Τριάδες • 🔥 Δελτίο Φωτιά • 🃏 Τζόκερ • 🔴 Live Pressure Radar • 💰 Surebets & Smart Money • 📊 Point-in-Time Backtest</p>
</div>
""",
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "🏆 Προτάσεις & Παρολί Ημέρας",
        "🔴 Live Radar & Stats (Free)",
        "💰 Surebets & Smart Money",
        "📊 Point-in-Time Backtest",
        "📰 Ειδήσεις & Παράγοντες",
    ]
)

date_str = global_date.strftime("%Y%m%d")

# ==============================================================================
# TAB 1: DAILY PICKS & PARLAYS (SINGLES, DOUBLES, TREBLES, FIRE, JOKER)
# ==============================================================================
with tab1:
    st.subheader(f"🏆 Κουπόνι & Αυτόματα Δελτία Ημέρας ({global_date.strftime('%d/%m/%Y')})")
    st.caption(
        "Συνδυάζει **Βαθμολογίες & Γκολ Σεζόν (ESPN)** + **Μοντέλο Dixon-Coles Poisson** + **Πρόσφατη Φόρμα** + **Live Σκανάρισμα Ειδήσεων/Απουσιών (Google News RSS)** και χτίζει αυτόματα μεμονωμένα, δυάδες, τριάδες, Δελτίο Φωτιά και Τζόκερ με πλήρη εξήγηση **ΓΙΑΤΙ**."
    )

    ctl1, ctl2, ctl3 = st.columns([2, 1, 1])
    scan_news_toggle = ctl1.checkbox("📰 Συμπερίληψη Live Σκαναρίσματος Ειδήσεων & Απουσιών (προτείνεται)", value=True)
    max_news_cnt = ctl2.slider("Μέγιστα Ματς για News Scan", 4, 25, 12)
    gen_btn = ctl3.button("⚡ Φτιάξε Προτάσεις & Δελτία Ημέρας", type="primary", use_container_width=True)

    if gen_btn or "daily_tickets_cache" not in st.session_state or st.session_state.get("daily_date_key") != date_str:
        with st.spinner("Τραβάω αγώνες ημέρας, βαθμολογίες, φόρμα & τελευταίες ειδήσεις ομάδων..."):
            day_matches = cached_espn_matches(tuple(selected_espn_leagues), date_str)
            if day_matches:
                slugs = tuple(set(m["league_slug"] for m in day_matches))
                standings_map = cached_standings(slugs)
                analyzed = analyze_daily_slate(
                    day_matches, standings_map, scan_news=scan_news_toggle, max_news_matches=max_news_cnt
                )
                tickets = build_daily_tickets(analyzed)
                st.session_state["daily_tickets_cache"] = tickets
                st.session_state["daily_matches_count"] = len(day_matches)
                st.session_state["daily_date_key"] = date_str
            else:
                st.session_state["daily_tickets_cache"] = {}
                st.session_state["daily_matches_count"] = 0
                st.session_state["daily_date_key"] = date_str

    tickets = st.session_state.get("daily_tickets_cache", {})
    m_cnt = st.session_state.get("daily_matches_count", 0)

    if not tickets or not tickets.get("singles"):
        st.warning(
            f"Δεν βρέθηκαν αγώνες στις επιλεγμένες λίγκες για τις **{global_date.strftime('%d/%m/%Y')}**. "
            "Διάλεξε άλλη ημερομηνία (π.χ. Σαββατοκύριακο ή Τρίτη/Τετάρτη/Πέμπτη Ευρώπης) ή πρόσθεσε περισσότερα πρωταθλήματα από το αριστερό sidebar."
        )
    else:
        # KPI Summary
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Αγώνες που Αναλύθηκαν", m_cnt)
        k2.metric("🔥 Απόδοση Δελτίου Φωτιά", f"{tickets['fire_ticket']['total_odd']:.2f}")
        k3.metric("🃏 Απόδοση Δελτίου Τζόκερ", f"{tickets['joker_ticket']['total_odd']:.2f}")
        k4.metric("✌️ Δυάδα Ασφαλείας", f"{tickets['safe_double']['total_odd']:.2f}")

        sub_t1, sub_t2, sub_t3, sub_t4, sub_t5 = st.tabs(
            [
                "🔥 Δελτίο Φωτιά",
                "🃏 Δελτίο Τζόκερ",
                "✌️ Δυάδες Ημέρας",
                "🤟 Τριάδες Ημέρας",
                "🎯 Μεμονωμένα Ματς (Όλα)",
            ]
        )

        with sub_t1:
            render_ticket_card(
                "🔥 ΤΟ ΔΕΛΤΙΟ «ΦΩΤΙΑ» ΤΗΣ ΗΜΕΡΑΣ",
                "Τα 3–4 κορυφαία σημεία με δυνατές αποδόσεις (1.75–3.25), ισχυρό μαθηματικό Edge, φόρμα & στήριξη από τις ειδήσεις/παράγοντες.",
                tickets["fire_ticket"],
                css_class="fire-box",
                suggested_stake=daily_unit,
            )

        with sub_t2:
            render_ticket_card(
                "🃏 ΤΟ ΔΕΛΤΙΟ «ΤΖΟΚΕΡ» (HIGH-ODDS BOMBA)",
                "Value εκπλήξεις & υψηλές αποδόσεις (2.45+) όπου το μοντέλο ή τα red flags των φαβορί δείχνουν υποτιμημένο σημείο. Παίζεται με χαμηλό fun stake (25% μονάδας).",
                tickets["joker_ticket"],
                css_class="joker-box",
                suggested_stake=max(5.0, round(daily_unit * 0.25, 0)),
            )

        with sub_t3:
            c_d1, c_d2 = st.columns(2)
            with c_d1:
                render_ticket_card(
                    "✌️ ΔΥΑΔΑ ΑΣΦΑΛΕΙΑΣ (CORE DOUBLE)",
                    "Τα 2 πιο σταθερά σημεία της ημέρας με υψηλή πιθανότητα επιβεβαίωσης.",
                    tickets["safe_double"],
                    css_class="ticket-box",
                    suggested_stake=daily_unit * 1.5,
                )
            with c_d2:
                render_ticket_card(
                    "💎 ΔΥΑΔΑ ΑΞΙΑΣ (VALUE DOUBLE)",
                    "2 δυνατές επιλογές με υψηλότερο +EV και εξαιρετική συνδυαστική απόδοση.",
                    tickets["value_double"],
                    css_class="ticket-box",
                    suggested_stake=daily_unit,
                )

        with sub_t4:
            c_tr1, c_tr2 = st.columns(2)
            with c_tr1:
                render_ticket_card(
                    "🤟 ΤΡΙΑΔΑ ΗΜΕΡΑΣ (BALANCED TREBLE)",
                    "3 διαφορετικοί αγώνες με κορυφαίο συνδυασμό πιθανότητας, φόρμας & στατιστικής αξίας.",
                    tickets["balanced_treble"],
                    css_class="ticket-box",
                    suggested_stake=daily_unit,
                )
            with c_tr2:
                render_ticket_card(
                    "⚽ ΤΡΙΑΔΑ ΓΚΟΛ (OVER / UNDER / BTTS)",
                    "3 αγώνες επιλεγμένοι καθαρά βάσει Expected Goals (xG) και επιθετικής/αμυντικής συμπεριφοράς.",
                    tickets["goals_treble"],
                    css_class="ticket-box",
                    suggested_stake=daily_unit,
                )

        with sub_t5:
            st.markdown("### 🎯 Κορυφαία Μεμονωμένα Ματς Ημέρας (Best Singles)")
            singles = tickets["singles"]
            df_singles = pd.DataFrame(
                [
                    {
                        "Λίγκα": s["league"],
                        "Αγώνας": s["match"],
                        "Ώρα": s["kickoff"],
                        "Πρόταση": s["pick_label"],
                        "Απόδοση": s["odd"],
                        "Τύπος": s["odds_type"],
                        "Fair Odd": s["fair_odd"],
                        "Πιθανότητα %": s["prob_pct"],
                        "Edge %": s["edge_pct"],
                        "Confidence": s["conf_score"],
                        "Πιθανό Σκορ": s["likely_score"],
                    }
                    for s in singles
                ]
            )
            st.dataframe(df_singles, use_container_width=True, hide_index=True)

            st.markdown("#### 📖 Αναλυτική Αιτιολόγηση («ΓΙΑΤΙ») ανά Μεμονωμένο Ματς")
            for idx, s in enumerate(singles[:15], start=1):
                with st.expander(
                    f"#{idx} • {s['match']} → {s['pick_label']} @ {s['odd']:.2f} (Confidence {s['conf_score']}/100 | Edge {s['edge_pct']:+.1f}%)"
                ):
                    st.markdown(f"**Διοργάνωση:** {s['league']} | **Ώρα:** {s['kickoff']} | **Πιθανό Σκορ:** `{s['likely_score']}` | **xG Σύνολο:** `{s['exp_goals']}`")
                    st.markdown(f"💡 **ΓΙΑΤΙ:** {s['reason']}")


# ==============================================================================
# TAB 2: LIVE RADAR & MATCH TRACKER (100% FREE ESPN API)
# ==============================================================================
with tab2:
    c_top1, c_top2 = st.columns([2, 1])
    with c_top1:
        state_filter = st.selectbox("Φίλτρο Κατάστασης Live:", ["Όλα", "🔴 Μόνο LIVE", "🕒 Επερχόμενα", "✅ Ληγμένα"])
    with c_top2:
        st.write("")
        st.write("")
        if st.button("🔄 Ανανέωση Live Δεδομένων", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    with st.spinner("Τραβάω live σκορ & στατιστικά από ESPN..."):
        matches = cached_espn_matches(tuple(selected_espn_leagues), date_str)

    if state_filter == "🔴 Μόνο LIVE":
        matches = [m for m in matches if m["state"] == "in"]
    elif state_filter == "🕒 Επερχόμενα":
        matches = [m for m in matches if m["state"] == "pre"]
    elif state_filter == "✅ Ληγμένα":
        matches = [m for m in matches if m["state"] == "post"]

    live_cnt = sum(1 for m in matches if m["state"] == "in")
    pre_cnt = sum(1 for m in matches if m["state"] == "pre")
    k1, k2, k3 = st.columns(3)
    k1.metric("Σύνολο Αγώνων", len(matches))
    k2.metric("🔴 Αγώνες LIVE", live_cnt)
    k3.metric("🕒 Επερχόμενοι", pre_cnt)

    if not matches:
        st.warning("Δεν βρέθηκαν αγώνες για τις επιλεγμένες λίγκες/ημερομηνία.")
    else:
        for m in matches:
            badge = (
                f'<span class="live-badge">● LIVE {m["clock"]} ({m["detail"]})</span>'
                if m["state"] == "in"
                else (
                    f'<span class="pre-badge">🕒 {m["detail"]}</span>'
                    if m["state"] == "pre"
                    else f'<span class="ft-badge">FT • {m["detail"]}</span>'
                )
            )
            odds_txt = f" | 📊 Line: {m['odds_summary']}" if m["odds_summary"] else ""
            ou_txt = f" | O/U: {m['over_under']}" if m["over_under"] else ""

            st.markdown(
                f"""
                <div class="match-card">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <span style="color:#8EA4C0; font-size:0.85rem; font-weight:600;">{m['league_label']}{odds_txt}{ou_txt}</span>
                        {badge}
                    </div>
                    <div style="display:flex; justify-content:space-between; align-items:center; font-size:1.15rem; font-weight:700;">
                        <span style="width:42%; text-align:right;">{m['home_name']} <small style="color:#6E85A3;">({m['home_form'] or '-'})</small></span>
                        <span style="width:16%; text-align:center; color:#00F5A0; font-size:1.35rem;">{m['home_score']} - {m['away_score']}</span>
                        <span style="width:42%; text-align:left;"><small style="color:#6E85A3;">({m['away_form'] or '-'})</small> {m['away_name']}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.expander(f"🔎 Deep Live Stats & Pressure Index: {m['home_name']} vs {m['away_name']}"):
                summary = cached_match_summary(m["league_slug"], m["event_id"])
                h_st, a_st = parse_espn_stats(summary)

                if h_st and a_st:
                    h_press = calc_live_pressure(h_st)
                    a_press = calc_live_pressure(a_st)
                    sc1, sc2 = st.columns(2)
                    sc1.metric(f"🔥 Pressure Index — {m['home_name']}", f"{h_press:.0f} / 100")
                    sc2.metric(f"🔥 Pressure Index — {m['away_name']}", f"{a_press:.0f} / 100")

                    stats_df = pd.DataFrame(
                        {
                            m["home_name"]: [
                                f"{h_st.get('possessionPct', 0):.0f}%",
                                int(h_st.get("totalShots", 0)),
                                int(h_st.get("shotsOnTarget", 0)),
                                int(h_st.get("wonCorners", 0)),
                                int(h_st.get("foulsCommitted", 0)),
                                int(h_st.get("yellowCards", 0)),
                                int(h_st.get("redCards", 0)),
                            ],
                            "Στατιστικό": [
                                "Κατοχή %", "Σύνολο Σουτ", "Σουτ εντός Εστίας",
                                "Κόρνερ", "Φάουλ", "Κίτρινες Κάρτες", "Κόκκινες Κάρτες",
                            ],
                            m["away_name"]: [
                                f"{a_st.get('possessionPct', 0):.0f}%",
                                int(a_st.get("totalShots", 0)),
                                int(a_st.get("shotsOnTarget", 0)),
                                int(a_st.get("wonCorners", 0)),
                                int(a_st.get("foulsCommitted", 0)),
                                int(a_st.get("yellowCards", 0)),
                                int(a_st.get("redCards", 0)),
                            ],
                        }
                    )
                    st.dataframe(stats_df, use_container_width=True, hide_index=True)

                    total_goals_now = int(m["home_score"]) + int(m["away_score"])
                    total_sot = h_st.get("shotsOnTarget", 0) + a_st.get("shotsOnTarget", 0)
                    if m["state"] == "in":
                        if total_goals_now == 0 and total_sot >= 7:
                            st.markdown(
                                '<div class="alert-box">⚡ <b>LIVE GOAL PRESSURE ALERT:</b> Σκορ 0-0 με 7+ σουτ εντός εστίας! Ισχυρό momentum για Over 0.5 / Late Goal.</div>',
                                unsafe_allow_html=True,
                            )
                        if max(h_press, a_press) >= 65 and abs(h_press - a_press) >= 30:
                            dom = m["home_name"] if h_press > a_press else m["away_name"]
                            st.markdown(
                                f'<div class="alert-box">🔥 <b>DOMINANCE ALERT:</b> Η <b>{dom}</b> πιέζει ασφυκτικά ({max(h_press, a_press):.0f} vs {min(h_press, a_press):.0f}). Έλεγξε Next Goal / Κόρνερ!</div>',
                                unsafe_allow_html=True,
                            )
                        if h_st.get("redCards", 0) > 0 or a_st.get("redCards", 0) > 0:
                            st.markdown(
                                '<div class="danger-box">🟥 <b>RED CARD ALERT:</b> Υπάρχει αποβολή στον αγώνα! Μεγάλη μετατόπιση πιθανοτήτων.</div>',
                                unsafe_allow_html=True,
                            )
                else:
                    st.info("Τα αναλυτικά live στατιστικά ενεργοποιούνται μόλις ξεκινήσει ο αγώνας (όπου υπάρχει ESPN live feed).")


# ==============================================================================
# TAB 3: SUREBETS (ARBITRAGE), LIVE HEDGING & SMART MONEY SCANNER
# ==============================================================================
with tab3:
    st.subheader("🎯 Live Surebets (Σίγουρο Κέρδος), Pinnacle Sharp vs Soft (+EV) & Dropping Odds")

    col_s1, col_s2 = st.columns([2, 1])
    with col_s1:
        odds_sport_label = st.selectbox("Πρωτάθλημα για Live Odds Scan:", list(ODDS_API_SPORTS.keys()))
    with col_s2:
        st.write("")
        st.write("")
        run_scan = st.button("🚀 Σκάναρε Αγορά Τώρα", use_container_width=True, type="primary")

    if run_scan:
        if not odds_api_key:
            st.warning(
                "Βάλε το δωρεάν **The Odds API Key** στο αριστερό sidebar (0€, εγγραφή σε 10'' στο `the-odds-api.com` χωρίς κάρτα) για να συγκρίνει δεκάδες bookmakers (Pinnacle, Bet365, Betfair, Unibet, Marathonbet κ.ά.)!"
            )
        else:
            with st.spinner("Σκανάρω bookmakers για Surebets, Pinnacle Sharp +EV & Dropping Odds..."):
                events, err, rem = fetch_odds_api(odds_api_key, ODDS_API_SPORTS[odds_sport_label])
                if err:
                    st.error(err)
                else:
                    st.success(f"✅ Σκαναρίστηκαν **{len(events)}** αγώνες! (Υπόλοιπο δωρεάν requests μήνα: `{rem}`)")
                    df_arb, df_ev, df_steam = analyze_odds_events(events, stake_total=surebet_stake)

                    st.markdown("### 💎 1. SUREBETS (Arbitrage — Μαθηματικά Σίγουρο Κέρδος)")
                    if not df_arb.empty:
                        for _, r in df_arb.iterrows():
                            st.markdown(
                                f"""
                                <div class="arb-card">
                                    <b>💎 {r['Match']}</b> ({r['Market']}) — <span style="color:#00F5A0; font-size:1.1rem;"><b>+{r['Profit %']}% (+€{r['Guaranteed €']} ΣΙΓΟΥΡΑ)</b></span><br>
                                    <span style="color:#CFE6F5;">{r['Execution Plan']}</span>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                    else:
                        st.info("Δεν βρέθηκε καθαρό Surebet (<100% γκανιότα) αυτή τη στιγμή στη συγκεκριμένη λίγκα.")

                    st.markdown("### 🦈 2. SMART MONEY: Pinnacle (Sharp) vs Soft Bookmakers (+EV)")
                    if not df_ev.empty:
                        st.dataframe(df_ev, use_container_width=True, hide_index=True)
                    else:
                        st.info("Δεν εντοπίστηκαν +EV αποκλίσεις >= 2% έναντι της Pinnacle αυτή τη στιγμή.")

                    st.markdown("### 📉 3. DROPPING ODDS / SUSPICIOUS STEAM RADAR")
                    if not df_steam.empty:
                        st.dataframe(df_steam, use_container_width=True, hide_index=True)
                    else:
                        st.caption("ℹ️ Αποθηκεύτηκε το 1ο snapshot αποδόσεων! Πάτα ξανά «Σκάναρε Αγορά Τώρα» σε 5–15 λεπτά για να δεις ποιες αποδόσεις πέφτουν απότομα από Smart Money.")

    st.divider()
    st.subheader("🧮 Universal Surebet & Live Cash-Out / Hedge Calculator (Πάντα 100% Δωρεάν)")
    calc_mode = st.radio(
        "Επίλεξε Εργαλείο:",
        ["2-Way Surebet (π.χ. Over / Under)", "3-Way Surebet (1 / X / 2)", "🔒 Live Hedge / Lock Guaranteed Profit"],
        horizontal=True,
    )

    if calc_mode == "2-Way Surebet (π.χ. Over / Under)":
        c1, c2, c3 = st.columns(3)
        o1 = c1.number_input("Απόδοση Σημείου Α (Book 1)", min_value=1.01, value=2.12, step=0.01)
        o2 = c2.number_input("Απόδοση Σημείου Β (Book 2)", min_value=1.01, value=2.08, step=0.01)
        tot = c3.number_input("Συνολικό Ποντάρισμα (€)", min_value=10.0, value=100.0, step=10.0)
        inv = (1.0 / o1) + (1.0 / o2)
        s1, s2 = (tot / o1) / inv, (tot / o2) / inv
        ret = s1 * o1
        profit = ret - tot
        roi = (profit / tot) * 100.0
        if inv < 1.0:
            st.success(f"💎 **SUREBET! Σίγουρο Κέρδος: +€{profit:.2f} (+{roi:.2f}%)** — Βάλε **€{s1:.2f}** στο {o1:.2f} & **€{s2:.2f}** στο {o2:.2f}. Επιστροφή ό,τι κι αν γίνει: **€{ret:.2f}**.")
        else:
            st.error(f"❌ Όχι Surebet (Γκανιότα: {(inv-1)*100:.2f}%). Αποτέλεσμα: €{profit:.2f} ({roi:.2f}%).")

    elif calc_mode == "3-Way Surebet (1 / X / 2)":
        c1, c2, c3, c4 = st.columns(4)
        o1 = c1.number_input("Άσος (1)", min_value=1.01, value=2.45, step=0.01)
        ox = c2.number_input("Ισοπαλία (X)", min_value=1.01, value=3.80, step=0.01)
        o2 = c3.number_input("Διπλό (2)", min_value=1.01, value=3.40, step=0.01)
        tot = c4.number_input("Συνολικό Κεφάλαιο (€)", min_value=10.0, value=100.0, step=10.0)
        inv = (1.0 / o1) + (1.0 / ox) + (1.0 / o2)
        s1, sx, s2 = (tot / o1) / inv, (tot / ox) / inv, (tot / o2) / inv
        ret = s1 * o1
        profit = ret - tot
        roi = (profit / tot) * 100.0
        if inv < 1.0:
            st.success(f"💎 **3-WAY SUREBET! Σίγουρο Κέρδος: +€{profit:.2f} (+{roi:.2f}%)** — **1:** €{s1:.2f} | **X:** €{sx:.2f} | **2:** €{s2:.2f} → Επιστροφή: **€{ret:.2f}**.")
        else:
            st.error(f"❌ Όχι Surebet (Σύνολο αγοράς: {inv*100:.2f}%). Θέλει < 100% για σίγουρο κέρδος.")

    else:
        c1, c2, c3 = st.columns(3)
        orig_stake = c1.number_input("Αρχικό σου Ποντάρισμα (€)", min_value=1.0, value=50.0, step=5.0)
        orig_odd = c2.number_input("Αρχική σου Απόδοση", min_value=1.05, value=2.80, step=0.05)
        hedge_odd = c3.number_input("Τωρινή Live Απόδοση Αντίθετου", min_value=1.05, value=2.30, step=0.05)
        potential_win = orig_stake * orig_odd
        hedge_stake = potential_win / hedge_odd
        locked_profit = potential_win - orig_stake - hedge_stake
        if locked_profit > 0:
            st.success(
                f"🔒 **LOCKED PROFIT!** Πόνταρε **€{hedge_stake:.2f}** στο αντίθετο (@ {hedge_odd:.2f}) → Κλειδώνεις **+€{locked_profit:.2f} ΚΑΘΑΡΟ ΣΙΓΟΥΡΟ ΚΕΡΔΟΣ** ανεξαρτήτως τελικού σκορ!"
            )
        else:
            st.warning(f"Με αυτές τις αποδόσεις το hedge βγάζει €{locked_profit:.2f}. Περίμενε να ανέβει η απόδοση του αντίθετου.")


# ==============================================================================
# TAB 4: POINT-IN-TIME HISTORICAL BACKTESTER
# ==============================================================================
with tab4:
    st.subheader("📊 Point-in-Time Quant Backtester (Με τα ΤΟΤΕ Δεδομένα & Πραγματικές Αποδόσεις)")
    st.caption(
        "Κάθε πρόβλεψη στον αγώνα `t` υπολογίζεται **αυστηρά** από αγώνες πριν την ημερομηνία `t` (zero look-ahead bias) και συγκρίνεται με τις πραγματικές ιστορικές αποδόσεις της ημέρας (Pinnacle Opening/Closing, Bet365, Market Max)."
    )

    b1, b2, b3, b4 = st.columns(4)
    bt_league_lbl = b1.selectbox("Πρωτάθλημα Backtest", list(FD_LEAGUES.keys()))
    bt_season = b2.selectbox("Σεζόν", ["2627", "2526", "2425", "2324", "2223"], index=1)
    bt_strategy = b3.selectbox(
        "Στρατηγική",
        [
            "Quant Value (Poisson+DC)",
            "Smart Money Steam (Dropping Odds)",
            "Hybrid: Quant + Smart Money",
        ],
    )
    bt_market = b4.selectbox("Αγορά", ["1X2", "Over/Under 2.5"])

    p1, p2, p3, p4, p5 = st.columns(5)
    min_edge_pct = p1.slider("Ελάχιστο Edge (%)", 1, 20, 5)
    min_steam_pct = p2.slider("Ελάχιστη Πτώση Pinnacle (%)", 2, 20, 6)
    bt_odds_src = p3.selectbox("Πηγή Αποδόσεων", ["Market Max", "Bet365", "Pinnacle Opening"])
    bt_sizing = p4.selectbox("Διαχείριση Κεφαλαίου", ["Quarter Kelly", "Flat 2%"])
    bt_bankroll = p5.number_input("Αρχικό Κεφάλαιο (€)", min_value=100.0, value=1000.0, step=100.0)

    if st.button("⚡ Τρέξε Point-in-Time Backtest", type="primary", use_container_width=True):
        with st.spinner("Κατεβάζω ιστορικές αποδόσεις & τρέχω χρονολογική προσομοίωση..."):
            df_hist = cached_fd_csv(bt_season, FD_LEAGUES[bt_league_lbl])
            if df_hist is None or df_hist.empty:
                st.error(f"Δεν υπάρχει διαθέσιμο dataset ακόμα για {bt_league_lbl} σεζόν {bt_season}. Δοκίμασε την προηγούμενη σεζόν (π.χ. 2526 ή 2425).")
            else:
                trades_df, eq_df, max_dd = run_point_in_time_backtest(
                    df_hist,
                    strategy_mode=bt_strategy,
                    market=bt_market,
                    min_edge=min_edge_pct / 100.0,
                    min_steam_drop=min_steam_pct / 100.0,
                    initial_bankroll=bt_bankroll,
                    sizing_mode=bt_sizing,
                    odds_source=bt_odds_src,
                )

                if trades_df.empty:
                    st.warning("Δεν βρέθηκαν στοιχήματα με αυτά τα φίλτρα. Χαμήλωσε λίγο το Min Edge ή το Min Steam Drop.")
                else:
                    total_bets = len(trades_df)
                    wins = (trades_df["Result"] == "✅ WIN").sum()
                    win_rate = (wins / total_bets) * 100.0
                    total_staked = trades_df["Stake €"].sum()
                    net_pnl = trades_df["PnL €"].sum()
                    roi = (net_pnl / total_staked) * 100.0 if total_staked > 0 else 0.0
                    final_bank = trades_df["Bankroll €"].iloc[-1]

                    m1, m2, m3, m4, m5 = st.columns(5)
                    m1.metric("Σύνολο Bets", total_bets)
                    m2.metric("Win Rate", f"{win_rate:.1f}%")
                    m3.metric("Καθαρό Κέρδος", f"€{net_pnl:+.2f}")
                    m4.metric("Yield / ROI", f"{roi:+.2f}%")
                    m5.metric("Max Drawdown", f"-{max_dd*100:.1f}%")

                    fig = go.Figure()
                    fig.add_trace(
                        go.Scatter(
                            x=eq_df["Date"],
                            y=eq_df["Bankroll"],
                            mode="lines",
                            name="Bankroll €",
                            line=dict(color="#00F5A0" if net_pnl >= 0 else "#FF4D6D", width=2.5),
                            fill="tozeroy",
                            fillcolor="rgba(0,245,160,0.08)" if net_pnl >= 0 else "rgba(255,77,109,0.08)",
                        )
                    )
                    fig.add_hline(y=bt_bankroll, line_dash="dash", line_color="#6E85A3")
                    fig.update_layout(
                        template="plotly_dark",
                        paper_bgcolor="#070B12",
                        plot_bgcolor="#0D1522",
                        title=f"Equity Curve — {bt_league_lbl} ({bt_season}) | Final: €{final_bank:.2f}",
                        height=380,
                        margin=dict(l=20, r=20, t=45, b=20),
                    )
                    st.plotly_chart(fig, use_container_width=True)

                    with st.expander("📋 Αναλυτικό Trade Log (Κάθε Αγώνας με τις Τότε Αποδόσεις)", expanded=True):
                        st.dataframe(trades_df, use_container_width=True, hide_index=True)

                st.divider()
                st.markdown(f"### 💎 Ιστορικό Audit Surebets — {bt_league_lbl} ({bt_season})")
                arbs_hist = scan_historical_surebets(df_hist)
                if not arbs_hist.empty:
                    st.success(f"Βρέθηκαν **{len(arbs_hist)}** πραγματικά Surebets στις μέγιστες αποδόσεις της αγοράς σε αυτή τη σεζόν!")
                    st.dataframe(arbs_hist, use_container_width=True, hide_index=True)
                else:
                    st.info("Δεν καταγράφηκαν Surebets στις τελικές Market Max αποδόσεις αυτού του CSV.")


# ==============================================================================
# TAB 5: LATEST NEWS, "ΠΑΡΑΓΟΝΤΕΣ" & EXOGENOUS RISK SCANNER
# ==============================================================================
with tab5:
    st.subheader("📰 Ειδήσεις Τελευταίας Στιγμής, Απουσίες & Εξωαγωνιστικοί Παράγοντες")
    st.caption("Σκανάρει Google News RSS σε πραγματικό χρόνο για τραυματισμούς, αποστολές, αλλαγές προπονητών, απλήρωτους παίκτες, διοικητικές εντάσεις & ύποπτα ρεπορτάζ.")

    n1, n2, n3 = st.columns([2, 1, 1])
    team_query = n1.text_input("Ομάδα ή Αγώνας (π.χ. Olympiacos, PAOK, Arsenal, Real Madrid)", value="Olympiacos")
    news_lang = n2.selectbox("Γλώσσα Ειδήσεων", ["Ελληνικά (GR)", "English (Global)"])
    focus_mode = n3.selectbox("Φίλτρο", ["Όλα + Red Flags", "Τραυματισμοί / Ενδεκάδες", "Διοίκηση / Κρίση / Παράγοντες"])

    if st.button("🔎 Σκάναρε Ειδήσεις & Παράγοντες", type="primary"):
        lang_code = "el" if "Ελληνικά" in news_lang else "en"
        if focus_mode == "Τραυματισμοί / Ενδεκάδες":
            extra = " τραυματισμός OR απουσίες OR αποστολή" if lang_code == "el" else " injury OR lineup OR suspended"
        elif focus_mode == "Διοίκηση / Κρίση / Παράγοντες":
            extra = " πρόεδρος OR κρίση OR απλήρωτοι OR παραίτηση OR διαιτησία" if lang_code == "el" else " crisis OR sacked OR president OR unpaid OR investigation"
        else:
            extra = ""

        with st.spinner("Σκανάρω τα τελευταία ρεπορτάζ..."):
            articles = cached_google_news(team_query + extra, lang=lang_code)

        if not articles:
            st.warning("Δεν βρέθηκαν πρόσφατα άρθρα. Δοκίμασε άλλο όνομα ομάδας.")
        else:
            flagged_count = sum(1 for a in articles if a["flags"])
            risk_score = min(100, flagged_count * 18)
            r1, r2 = st.columns(2)
            r1.metric("Άρθρα που Ελέγχθηκαν", len(articles))
            r2.metric("⚠️ Exogenous Risk / Red-Flag Score", f"{risk_score} / 100")

            for a in articles:
                flag_html = (
                    f'<div class="danger-box">🚨 <b>RED FLAGS:</b> {", ".join(a["flags"])}</div>'
                    if a["flags"]
                    else ""
                )
                st.markdown(
                    f"""
                    <div class="match-card">
                        <a href="{a['link']}" target="_blank" style="color:#00D9F5; font-size:1rem; font-weight:700; text-decoration:none;">{a['title']}</a><br>
                        <small style="color:#6E85A3;">🕒 {a['pubDate']}</small>
                        {flag_html}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
