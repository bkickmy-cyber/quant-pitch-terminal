import numpy as np
import pandas as pd
from apex_engine import compute_fib_levels, compute_ohlcv_orderflow_metrics


def run_zero_lookahead_backtest(
    df: pd.DataFrame,
    symbol: str,
    current_mc: float,
    current_price: float,
    initial_portfolio_usd: float = 5000.0,
    risk_per_trade_usd: float = 100.0,
    strategy_mode: str = "Wave-1 Pullback + Order Flow Absorption",
    pullback_min_pct: float = 35.0,
    pullback_max_pct: float = 75.0,
    entry_fib: str = "0.786",
    sl_mode: str = "No Stop-Loss (Χωρίς SL)",
    moonbag_mode: str = "Trailing Moonbag (-40% από Peak μετά το 5x)",
    move_sl_be_after_tp1: bool = True,
    min_ath_mc: float = 500_000.0,
    max_vol_ratio: float = 0.85,
    fee_pct: float = 1.0,
    slippage_pct: float = 2.0,
    ignore_mev_wicks: bool = True,
    warmup_bars: int = 8,
    cooldown_bars: int = 4,
    start_date=None,
    end_date=None,
) -> dict:
    """
    Strictly Point-in-Time (Zero Look-Ahead) V6 Engine built to catch 10x–1000x ($1B) Runners!

    Two Entry Engines (100% Zero Look-Ahead — signal computed ONLY on [0 .. t-1], fill on bar t):
      1. 'Wave-1 Pullback + Order Flow Absorption':
         - Running ATH (0..t-1) >= min_ath_mc.
         - Bar t-1 is inside the Wave-1 correction range [pullback_min_pct%, pullback_max_pct%] (e.g. 35%–75% off ATH).
         - Order Flow Absorption confirmed on bar t-1:
             (Buying Pressure >= 0.55 & Bar Delta > 0) OR (Lower Wick Absorption >= 0.35 & Close >= Open)
             OR (3-bar CVD flipped positive while price is in the dip zone).
         - Enters at open[t] (zero look-ahead market execution right after confirmation bar closes!).
      2. 'Classic Fib Sniper (0.618 / 0.786)':
         - Resting limit order at Fib 0.618 or 0.786 computed from [0 .. t-1], filled if low[t] <= target.

    Tyrelle 3-Wave Targets & Moonbag Management:
      - TP1 (25%): Wave 1 ATH Retest (or 2.5x from entry) -> locks in safety (+ optional SL to Breakeven).
      - TP2 (50%): Tyrelle Wave 2 Target (max of 1.618 Fib or 5x from entry — total 75% out, never round-trip!).
      - MOONBAG (25%):
          * 'Pure Diamond Moonbag (Hold για $1B / Wave 3)': Never capped! Rides all the way to 50x–1000x!
          * 'Trailing Moonbag (-40% από Peak μετά το 5x)': Rides 10x–1000x and locks in gains if it drops 40% from peak!
          * 'Fixed Wave 3 TP (15x / 2.618 Fib)': Fixed Wave 3 target.
    """
    if df is None or df.empty or current_price <= 0 or current_mc <= 0:
        return {
            "trades": [],
            "events": [],
            "equity_curve": pd.DataFrame(),
            "metrics": _empty_metrics(initial_portfolio_usd),
            "era_snapshot": {"existed": False, "reason": "Χωρίς ιστορικά δεδομένα κεριών."},
        }

    df = df.sort_values("time").reset_index(drop=True).copy()
    df = compute_ohlcv_orderflow_metrics(df)
    supply_est = current_mc / current_price

    start_ts = pd.Timestamp(start_date) if start_date is not None else None
    end_ts = (pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)) if end_date is not None else None

    first_bar_ts = pd.Timestamp(df["time"].iloc[0])
    last_bar_ts = pd.Timestamp(df["time"].iloc[-1])
    if end_ts is not None and first_bar_ts > end_ts:
        return {
            "trades": [],
            "events": [],
            "equity_curve": pd.DataFrame(),
            "metrics": _empty_metrics(initial_portfolio_usd),
            "era_snapshot": {"existed": False, "reason": f"Δεν υπήρχε ακόμα (1ο κερί: {first_bar_ts.strftime('%Y-%m-%d')})."},
        }
    if start_ts is not None and last_bar_ts < start_ts:
        return {
            "trades": [],
            "events": [],
            "equity_curve": pd.DataFrame(),
            "metrics": _empty_metrics(initial_portfolio_usd),
            "era_snapshot": {"existed": False, "reason": f"Τελευταίο κερί: {last_bar_ts.strftime('%Y-%m-%d')}."},
        }

    no_sl = "Χωρίς SL" in sl_mode or "No Stop" in sl_mode
    use_pullback_of = "Order Flow" in strategy_mode or "Pullback" in strategy_mode
    fee_rate = fee_pct / 100.0
    slip_rate = slippage_pct / 100.0

    equity = initial_portfolio_usd
    peak_equity = initial_portfolio_usd
    max_dd_pct = 0.0
    total_friction_usd = 0.0

    in_pos = False
    pos = None
    last_exit_bar = -999
    traded_ath_price = -1.0

    trades = []
    events = []
    eq_points = []
    era_snapshot = None

    opens = df["open"].astype(float).values
    highs = df["high"].astype(float).values
    lows = df["low"].astype(float).values
    closes = df["close"].astype(float).values
    vols = df["volume"].astype(float).values
    bps = df["buy_pressure"].astype(float).values
    lwicks = df["lower_wick_ratio"].astype(float).values
    deltas = df["bar_delta"].astype(float).values
    times = df["time"].values

    eff_warmup = min(warmup_bars, max(3, len(df) // 8))

    for t in range(eff_warmup, len(df)):
        cur_ts = pd.Timestamp(times[t])

        # ------------------------------------------------------------------
        # STEP 1: MANAGE OPEN POSITION ON BAR t (SL-First + 3-Wave TP + Moonbag)
        # ------------------------------------------------------------------
        if in_pos:
            bar_low = lows[t]
            bar_high = highs[t]
            pos["peak_price"] = max(pos["peak_price"], bar_high)
            cur_peak_mult = pos["peak_price"] / pos["exec_entry_price"]

            # 1a. Regular Stop-Loss (applies before Moonbag-only stage, if SL enabled)
            sl_triggered = (pos["sl_price"] > 0.0) and (bar_low <= pos["sl_price"])
            if sl_triggered:
                exec_exit = pos["sl_price"] * (1.0 - slip_rate)
                gross_mult = exec_exit / pos["exec_entry_price"]
                net_mult = gross_mult * (1.0 - fee_rate)
                rem_usd_in = pos["pos_usd"] * pos["remaining_frac"]
                pnl_leg = rem_usd_in * (net_mult - 1.0)
                total_friction_usd += rem_usd_in * gross_mult * (slip_rate + fee_rate)
                pos["realized_pnl_usd"] += pnl_leg
                equity += pnl_leg

                reason = "STOP LOSS (BE)" if pos["sl_at_be"] else "STOP LOSS"
                events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "SL", "label": reason})
                trades.append(_finalize_trade(symbol, pos, cur_ts, exec_exit * supply_est, reason))
                in_pos = False
                pos = None
                last_exit_bar = t
            else:
                # 1b. TP1 (25% — Wave 1 ATH / 2.5x) & TP2 (50% — Tyrelle Wave 2 / 5x)
                for tp in pos["tps"]:
                    if not tp["hit"] and bar_high >= tp["price"]:
                        exec_exit = tp["price"] * (1.0 - slip_rate)
                        gross_mult = exec_exit / pos["exec_entry_price"]
                        net_mult = gross_mult * (1.0 - fee_rate)
                        tranche_usd_in = pos["pos_usd"] * tp["frac"]
                        pnl_leg = tranche_usd_in * (net_mult - 1.0)
                        total_friction_usd += tranche_usd_in * gross_mult * (slip_rate + fee_rate)

                        pos["realized_pnl_usd"] += pnl_leg
                        pos["remaining_frac"] = max(0.0, pos["remaining_frac"] - tp["frac"])
                        tp["hit"] = True
                        equity += pnl_leg
                        pos["tps_hit"].append(tp["name"])
                        events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "TP", "label": tp["name"]})

                        if move_sl_be_after_tp1 and (not no_sl) and tp["name"].startswith("TP1"):
                            pos["sl_price"] = pos["exec_entry_price"] * 1.02
                            pos["sl_at_be"] = True

                # 1c. Moonbag (Remaining 25%) Management after TP1 & TP2 are hit
                if pos["remaining_frac"] > 0.001 and pos["tps"][-1]["hit"]:
                    if "Trailing" in moonbag_mode and cur_peak_mult >= 5.0:
                        trail_stop = pos["peak_price"] * 0.60  # -40% wide trailing stop from peak
                        if bar_low <= trail_stop:
                            exec_exit = trail_stop * (1.0 - slip_rate)
                            gross_mult = exec_exit / pos["exec_entry_price"]
                            net_mult = gross_mult * (1.0 - fee_rate)
                            rem_usd_in = pos["pos_usd"] * pos["remaining_frac"]
                            pnl_leg = rem_usd_in * (net_mult - 1.0)
                            total_friction_usd += rem_usd_in * gross_mult * (slip_rate + fee_rate)
                            pos["realized_pnl_usd"] += pnl_leg
                            pos["remaining_frac"] = 0.0
                            equity += pnl_leg
                            pos["tps_hit"].append(f"💎 MOONBAG ({gross_mult:.1f}x)")
                            events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "MOON", "label": f"💎 MOON {gross_mult:.1f}x"})
                            trades.append(_finalize_trade(symbol, pos, cur_ts, exec_exit * supply_est, f"💎 MOONBAG TRAIL ({gross_mult:.1f}x)"))
                            in_pos = False
                            pos = None
                            last_exit_bar = t
                    elif "Fixed" in moonbag_mode:
                        mb_target = pos["moonbag_fixed_price"]
                        if bar_high >= mb_target:
                            exec_exit = mb_target * (1.0 - slip_rate)
                            gross_mult = exec_exit / pos["exec_entry_price"]
                            net_mult = gross_mult * (1.0 - fee_rate)
                            rem_usd_in = pos["pos_usd"] * pos["remaining_frac"]
                            pnl_leg = rem_usd_in * (net_mult - 1.0)
                            total_friction_usd += rem_usd_in * gross_mult * (slip_rate + fee_rate)
                            pos["realized_pnl_usd"] += pnl_leg
                            pos["remaining_frac"] = 0.0
                            equity += pnl_leg
                            pos["tps_hit"].append(f"💎 WAVE3 ({gross_mult:.1f}x)")
                            events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "MOON", "label": f"💎 WAVE3 {gross_mult:.1f}x"})
                            trades.append(_finalize_trade(symbol, pos, cur_ts, exec_exit * supply_est, f"💎 WAVE 3 TP ({gross_mult:.1f}x)"))
                            in_pos = False
                            pos = None
                            last_exit_bar = t
                    # Pure Diamond Moonbag: holds 25% forever until end of chart (captures 50x–1000x!)

        # ------------------------------------------------------------------
        # STEP 2: POINT-IN-TIME SIGNAL EVALUATION USING ONLY [0 .. t-1]
        # ------------------------------------------------------------------
        in_date_window = True
        if start_ts is not None and cur_ts < start_ts:
            in_date_window = False
        if end_ts is not None and cur_ts > end_ts:
            in_date_window = False

        if in_date_window:
            past_o = opens[:t]
            past_h = highs[:t]
            past_l = lows[:t]
            past_c = closes[:t]
            past_v = vols[:t]

            if ignore_mev_wicks:
                past_body_h = np.maximum(past_o, past_c)
                ath_idx = int(np.argmax(past_body_h))
                running_ath_price = float(past_body_h[ath_idx])
            else:
                ath_idx = int(np.argmax(past_h))
                running_ath_price = float(past_h[ath_idx])

            running_ath_mc = running_ath_price * supply_est
            prev_close = float(past_c[-1])
            dd_prev = max(0.0, ((running_ath_price - prev_close) / running_ath_price) * 100.0) if running_ath_price > 0 else 0.0

            swing_low_price = float(np.min(past_l[: ath_idx + 1]))
            if swing_low_price >= running_ath_price * 0.90:
                swing_low_price = float(np.min(past_l))
            fibs = compute_fib_levels(swing_low_price, running_ath_price)
            fibs_mc_snap = {k: v * supply_est for k, v in fibs.items()} if fibs else {}

            peak_v = float(np.percentile(past_v, 95)) if len(past_v) >= 5 else float(np.max(past_v))
            rec_n = max(3, min(10, len(past_v) // 5))
            rec_v = float(np.mean(past_v[-rec_n:]))
            vol_ratio = (rec_v / peak_v) if peak_v > 0 else 1.0

            # Point-in-time Order Flow Absorption check on bar t-1 (strictly past!)
            prev_bp = float(bps[t - 1])
            prev_lwick = float(lwicks[t - 1])
            prev_delta = float(deltas[t - 1])
            recent_delta_sum = float(np.sum(deltas[max(0, t - 3) : t]))
            of_absorbed = (
                (prev_bp >= 0.55 and prev_delta > 0)
                or (prev_lwick >= 0.35 and prev_close >= float(past_o[-1]))
                or (recent_delta_sum > 0 and prev_close > float(past_c[-2]) if len(past_c) >= 2 else False)
            )

            if era_snapshot is None:
                diag = _diagnose_v6(
                    use_pullback_of, running_ath_mc, min_ath_mc, dd_prev,
                    pullback_min_pct, pullback_max_pct, of_absorbed, vol_ratio, max_vol_ratio, entry_fib
                )
                era_snapshot = {
                    "existed": True,
                    "era_time": cur_ts,
                    "era_mc": closes[t] * supply_est,
                    "running_ath_mc": running_ath_mc,
                    "drawdown_pct": dd_prev,
                    "vol_ratio": vol_ratio,
                    "fibs_mc": fibs_mc_snap,
                    "reason": diag,
                }

            can_enter = (
                not in_pos
                and (t - last_exit_bar) >= cooldown_bars
                and equity > 10.0
                and running_ath_mc >= min_ath_mc
                and (t - 1) > ath_idx
                and (running_ath_price > traded_ath_price * 1.15 or traded_ath_price < 0)
                and fibs
            )

            if can_enter:
                triggered = False
                raw_fill = 0.0
                sig_label = ""

                if use_pullback_of:
                    # NEW V6 ENGINE: Wave-1 Pullback Range [min%, max%] + Order Flow Absorption -> Fill at open[t]
                    if pullback_min_pct <= dd_prev <= pullback_max_pct and vol_ratio <= max_vol_ratio and of_absorbed:
                        triggered = True
                        raw_fill = opens[t]
                        sig_label = f"OF DIP (-{dd_prev:.0f}%)"
                else:
                    # Classic Fib Sniper Limit Order
                    target_entry = fibs["fib_618"] if entry_fib == "0.618" else fibs["fib_786"]
                    if vol_ratio <= max_vol_ratio and prev_close > target_entry * 0.96 and lows[t] <= target_entry:
                        triggered = True
                        raw_fill = min(opens[t], target_entry) if opens[t] < target_entry else target_entry
                        sig_label = f"FIB {entry_fib}"

                if triggered and raw_fill > 0:
                    exec_entry = raw_fill * (1.0 + slip_rate)
                    if no_sl:
                        sl_price = 0.0
                        stop_pct = 1.0
                    elif sl_mode == "Tight 20%":
                        sl_price = raw_fill * 0.80
                        stop_pct = max(0.05, (exec_entry - sl_price) / exec_entry)
                    elif sl_mode == "Below 0.886 Fib":
                        sl_price = fibs["fib_886"] * 0.92
                        stop_pct = max(0.05, (exec_entry - sl_price) / exec_entry)
                    else:
                        sl_price = raw_fill * 0.60
                        stop_pct = max(0.05, (exec_entry - sl_price) / exec_entry)

                    raw_pos_usd = risk_per_trade_usd / stop_pct
                    pos_usd = min(raw_pos_usd, equity * 0.15)
                    total_friction_usd += pos_usd * (fee_rate + slip_rate)
                    equity -= pos_usd * fee_rate

                    events.append({"time": cur_ts, "mc": exec_entry * supply_est, "type": "ENTRY", "label": f"🎯 {sig_label}"})
                    era_snapshot = {
                        "existed": True,
                        "era_time": cur_ts,
                        "era_mc": exec_entry * supply_est,
                        "running_ath_mc": running_ath_mc,
                        "drawdown_pct": dd_prev,
                        "vol_ratio": vol_ratio,
                        "fibs_mc": fibs_mc_snap,
                        "reason": f"🎯 {sig_label} @ {cur_ts.strftime('%Y-%m-%d')} (BP={prev_bp*100:.0f}%)",
                    }

                    # Tyrelle 3-Wave Targets: TP1 = max(ATH, 2.5x) [25%], TP2 = max(1.618, 5x) [50%], Moonbag = 25%
                    tp1_price = max(fibs["ext_100"], exec_entry * 2.5)
                    tp2_price = max(fibs["ext_1618"], exec_entry * 5.0)
                    mb_fixed_price = max(fibs["ext_2618"], exec_entry * 15.0)

                    if (sl_price > 0.0) and (lows[t] <= sl_price):
                        exec_exit = sl_price * (1.0 - slip_rate)
                        gross_mult = exec_exit / exec_entry
                        net_mult = gross_mult * (1.0 - fee_rate)
                        pnl_loss = pos_usd * (net_mult - 1.0) - pos_usd * fee_rate
                        equity += pos_usd * (net_mult - 1.0)
                        total_friction_usd += pos_usd * gross_mult * (slip_rate + fee_rate)
                        events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "SL", "label": "SL (Same Bar)"})
                        trades.append(
                            {
                                "Symbol": symbol,
                                "Entry Time": cur_ts,
                                "Exit Time": cur_ts,
                                "ATH MC ($)": running_ath_mc,
                                "Entry MC ($)": exec_entry * supply_est,
                                "Peak MC ($)": highs[t] * supply_est,
                                "Exit MC ($)": exec_exit * supply_est,
                                "SL MC ($)": sl_price * supply_est,
                                "Max Mult": round(highs[t] / exec_entry, 2),
                                "Size ($)": round(pos_usd, 2),
                                "PnL ($)": round(pnl_loss, 2),
                                "ROI (%)": round((pnl_loss / pos_usd) * 100.0, 1),
                                "Outcome": "STOP LOSS (Same Bar)",
                                "TPs Hit": "None",
                                "_fibs_mc": fibs_mc_snap,
                            }
                        )
                        last_exit_bar = t
                        traded_ath_price = running_ath_price
                    else:
                        pos = {
                            "entry_time": cur_ts,
                            "ath_mc": running_ath_mc,
                            "exec_entry_price": exec_entry,
                            "entry_mc": exec_entry * supply_est,
                            "peak_price": max(exec_entry, highs[t]),
                            "sl_price": sl_price,
                            "sl_mc": sl_price * supply_est if sl_price > 0 else 0.0,
                            "sl_at_be": False,
                            "pos_usd": pos_usd,
                            "remaining_frac": 1.0,
                            "realized_pnl_usd": -(pos_usd * fee_rate),
                            "tps_hit": [],
                            "fibs_mc": fibs_mc_snap,
                            "moonbag_fixed_price": mb_fixed_price,
                            "tps": [
                                {"name": "TP1 (ATH/2.5x — 25%)", "price": tp1_price, "frac": 0.25, "hit": False},
                                {"name": "TP2 (Wave2/5x — 50%)", "price": tp2_price, "frac": 0.50, "hit": False},
                            ],
                        }
                        in_pos = True
                        traded_ath_price = running_ath_price

        mtm_equity = equity
        if in_pos:
            unrealized_mult = (closes[t] / pos["exec_entry_price"]) - 1.0
            mtm_equity += pos["pos_usd"] * pos["remaining_frac"] * unrealized_mult

        peak_equity = max(peak_equity, mtm_equity)
        dd = ((peak_equity - mtm_equity) / peak_equity) * 100.0 if peak_equity > 0 else 0.0
        max_dd_pct = max(max_dd_pct, dd)
        eq_points.append({"time": cur_ts, "equity_usd": mtm_equity})

    if in_pos and pos is not None:
        last_ts = pd.Timestamp(times[-1])
        last_close = closes[-1] * (1.0 - slip_rate)
        gross_mult = last_close / pos["exec_entry_price"]
        net_mult = gross_mult * (1.0 - fee_rate)
        rem_usd_in = pos["pos_usd"] * pos["remaining_frac"]
        pnl_leg = rem_usd_in * (net_mult - 1.0)
        pos["realized_pnl_usd"] += pnl_leg
        equity += pnl_leg
        outcome = f"💎 MOONBAG LIVE ({gross_mult:.1f}x)" if pos["tps"][-1]["hit"] else "OPEN (MTM Close)"
        events.append({"time": last_ts, "mc": last_close * supply_est, "type": "MOON" if pos["tps"][-1]["hit"] else "MTM", "label": outcome})
        trades.append(_finalize_trade(symbol, pos, last_ts, last_close * supply_est, outcome))

    if era_snapshot is None:
        era_snapshot = {"existed": False, "reason": "Δεν βρέθηκαν κεριά εντός του διαστήματος."}

    eq_df = pd.DataFrame(eq_points)
    metrics = compute_backtest_metrics(trades, initial_portfolio_usd, equity, max_dd_pct, total_friction_usd)
    return {
        "trades": trades,
        "events": events,
        "equity_curve": eq_df,
        "metrics": metrics,
        "era_snapshot": era_snapshot,
    }


def _diagnose_v6(use_pullback_of, ath_mc, min_ath_mc, dd_prev, pb_min, pb_max, of_abs, vol_ratio, max_vol_ratio, entry_fib) -> str:
    if ath_mc < min_ath_mc:
        return f"Running ATH (${ath_mc:,.0f}) < Min ATH (${min_ath_mc:,.0f})"
    if use_pullback_of:
        if dd_prev < pb_min:
            return f"Μόνο -{dd_prev:.1f}% dip (θέλει {pb_min:.0f}%–{pb_max:.0f}%)"
        if dd_prev > pb_max:
            return f"Βαθιά πτώση -{dd_prev:.1f}% (έξω από {pb_min:.0f}%–{pb_max:.0f}%)"
        if not of_abs:
            return f"Μέσα στο dip (-{dd_prev:.1f}%), αλλά χωρίς Order Flow Absorption"
        if vol_ratio > max_vol_ratio:
            return f"Υψηλός όγκος ({vol_ratio*100:.0f}% > {max_vol_ratio*100:.0f}%)"
        return "Αναμονή για setup"
    return f"Δεν ακούμπησε το Fib {entry_fib} (Drawdown -{dd_prev:.1f}%)"


def _finalize_trade(symbol: str, pos: dict, exit_time, exit_mc: float, outcome: str) -> dict:
    pnl = pos["realized_pnl_usd"]
    roi = (pnl / pos["pos_usd"]) * 100.0 if pos["pos_usd"] > 0 else 0.0
    max_mult = pos["peak_price"] / pos["exec_entry_price"] if pos["exec_entry_price"] > 0 else 1.0
    return {
        "Symbol": symbol,
        "Entry Time": pd.Timestamp(pos["entry_time"]),
        "Exit Time": pd.Timestamp(exit_time),
        "ATH MC ($)": pos["ath_mc"],
        "Entry MC ($)": pos["entry_mc"],
        "Peak MC ($)": pos["peak_price"] * (pos["entry_mc"] / pos["exec_entry_price"]),
        "Exit MC ($)": exit_mc,
        "SL MC ($)": pos["sl_mc"],
        "Max Mult": round(max_mult, 2),
        "Size ($)": round(pos["pos_usd"], 2),
        "PnL ($)": round(pnl, 2),
        "ROI (%)": round(roi, 1),
        "Outcome": outcome,
        "TPs Hit": ", ".join(pos["tps_hit"]) if pos["tps_hit"] else "None",
        "_fibs_mc": pos.get("fibs_mc", {}),
    }


def _empty_metrics(initial_usd: float) -> dict:
    return {
        "total_trades": 0,
        "wins": 0,
        "losses": 0,
        "win_rate": 0.0,
        "net_pnl_usd": 0.0,
        "net_roi_pct": 0.0,
        "final_equity_usd": initial_usd,
        "profit_factor": 0.0,
        "expectancy_usd": 0.0,
        "max_dd_pct": 0.0,
        "total_friction_usd": 0.0,
    }


def compute_backtest_metrics(
    trades: list[dict],
    initial_usd: float,
    final_equity_usd: float,
    max_dd_pct: float,
    total_friction_usd: float,
) -> dict:
    if not trades:
        return _empty_metrics(initial_usd)

    pnls = [t["PnL ($)"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]

    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)
    net_pnl = sum(pnls)

    return {
        "total_trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": (len(wins) / len(trades)) * 100.0,
        "net_pnl_usd": net_pnl,
        "net_roi_pct": (net_pnl / initial_usd) * 100.0 if initial_usd > 0 else 0.0,
        "final_equity_usd": initial_usd + net_pnl,
        "profit_factor": profit_factor,
        "expectancy_usd": net_pnl / len(trades),
        "max_dd_pct": max_dd_pct,
        "total_friction_usd": total_friction_usd,
    }
