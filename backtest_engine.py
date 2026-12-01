import numpy as np
import pandas as pd
from apex_engine import compute_fib_levels


def run_zero_lookahead_backtest(
    df: pd.DataFrame,
    symbol: str,
    current_mc: float,
    current_price: float,
    initial_portfolio_sol: float = 25.0,
    risk_per_trade_sol: float = 0.5,
    entry_fib: str = "0.786",
    sl_mode: str = "Tight 20%",
    move_sl_be_after_tp1: bool = True,
    min_ath_mc: float = 500_000.0,
    max_vol_ratio: float = 0.65,
    fee_pct: float = 1.0,
    slippage_pct: float = 2.0,
    ignore_mev_wicks: bool = True,
    warmup_bars: int = 10,
    cooldown_bars: int = 6,
    start_date=None,
    end_date=None,
) -> dict:
    """
    Strictly Point-in-Time (Zero Look-Ahead) Bar-by-Bar Backtest with Date-Range Scanning.
    - Warmup & Running ATH/Fibs use all prior bars [0 .. t-1] (even before start_date).
    - New entries are ONLY triggered if bar[t].time falls inside [start_date, end_date].
    - Records exact point-in-time Fib snapshot + every ENTRY / TP1 / TP2 / TP3 / SL event
      so the user can click any passing coin and inspect its full journey on the chart.
    """
    if df is None or df.empty or len(df) <= warmup_bars + 2 or current_price <= 0 or current_mc <= 0:
        return {"trades": [], "events": [], "equity_curve": pd.DataFrame(), "metrics": _empty_metrics(initial_portfolio_sol)}

    df = df.sort_values("time").reset_index(drop=True).copy()
    supply_est = current_mc / current_price

    start_ts = pd.Timestamp(start_date) if start_date is not None else None
    end_ts = (pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)) if end_date is not None else None

    fee_rate = fee_pct / 100.0
    slip_rate = slippage_pct / 100.0

    equity = initial_portfolio_sol
    peak_equity = initial_portfolio_sol
    max_dd_pct = 0.0
    total_friction_sol = 0.0

    in_pos = False
    pos = None
    last_exit_bar = -999
    traded_ath_price = -1.0

    trades = []
    events = []
    eq_points = []

    opens = df["open"].astype(float).values
    highs = df["high"].astype(float).values
    lows = df["low"].astype(float).values
    closes = df["close"].astype(float).values
    vols = df["volume"].astype(float).values
    times = df["time"].values

    for t in range(warmup_bars, len(df)):
        cur_ts = pd.Timestamp(times[t])

        # ------------------------------------------------------------------
        # STEP 1: MANAGE OPEN POSITION ON BAR t (Worst-Case SL-First)
        # ------------------------------------------------------------------
        if in_pos:
            bar_low = lows[t]
            bar_high = highs[t]

            if bar_low <= pos["sl_price"]:
                exec_exit = pos["sl_price"] * (1.0 - slip_rate)
                gross_mult = exec_exit / pos["exec_entry_price"]
                net_mult = gross_mult * (1.0 - fee_rate)
                rem_sol_in = pos["pos_sol"] * pos["remaining_frac"]
                pnl_leg = rem_sol_in * (net_mult - 1.0)
                friction_leg = rem_sol_in * gross_mult * (slip_rate + fee_rate)

                pos["realized_pnl_sol"] += pnl_leg
                total_friction_sol += friction_leg
                equity += pnl_leg

                reason = "STOP LOSS (BE)" if pos["sl_at_be"] else "STOP LOSS"
                events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "SL", "label": reason})
                trades.append(_finalize_trade(symbol, pos, cur_ts, exec_exit * supply_est, reason))
                in_pos = False
                pos = None
                last_exit_bar = t
            else:
                for tp in pos["tps"]:
                    if not tp["hit"] and bar_high >= tp["price"]:
                        exec_exit = tp["price"] * (1.0 - slip_rate)
                        gross_mult = exec_exit / pos["exec_entry_price"]
                        net_mult = gross_mult * (1.0 - fee_rate)
                        tranche_sol_in = pos["pos_sol"] * tp["frac"]
                        pnl_leg = tranche_sol_in * (net_mult - 1.0)
                        friction_leg = tranche_sol_in * gross_mult * (slip_rate + fee_rate)

                        pos["realized_pnl_sol"] += pnl_leg
                        pos["remaining_frac"] = max(0.0, pos["remaining_frac"] - tp["frac"])
                        tp["hit"] = True
                        total_friction_sol += friction_leg
                        equity += pnl_leg
                        pos["tps_hit"].append(tp["name"])
                        events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "TP", "label": tp["name"]})

                        if move_sl_be_after_tp1 and tp["name"] == "TP1 (ATH)":
                            pos["sl_price"] = pos["exec_entry_price"] * 1.02
                            pos["sl_at_be"] = True

                if pos["remaining_frac"] <= 0.001:
                    trades.append(
                        _finalize_trade(symbol, pos, cur_ts, pos["tps"][-1]["price"] * supply_est, "FULL TP (2.618)")
                    )
                    in_pos = False
                    pos = None
                    last_exit_bar = t

        # ------------------------------------------------------------------
        # STEP 2: POINT-IN-TIME SIGNAL EVALUATION USING ONLY [0 .. t-1]
        # ------------------------------------------------------------------
        in_date_window = True
        if start_ts is not None and cur_ts < start_ts:
            in_date_window = False
        if end_ts is not None and cur_ts > end_ts:
            in_date_window = False

        if in_date_window and not in_pos and (t - last_exit_bar) >= cooldown_bars and equity > 0.2:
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

            if (
                running_ath_mc >= min_ath_mc
                and (t - 1) > ath_idx
                and (running_ath_price > traded_ath_price * 1.10 or traded_ath_price < 0)
            ):
                swing_low_price = float(np.min(past_l[: ath_idx + 1]))
                if swing_low_price >= running_ath_price * 0.90:
                    swing_low_price = float(np.min(past_l))

                fibs = compute_fib_levels(swing_low_price, running_ath_price)
                if fibs:
                    peak_v = float(np.percentile(past_v, 95)) if len(past_v) >= 5 else float(np.max(past_v))
                    rec_n = max(3, min(10, len(past_v) // 5))
                    rec_v = float(np.mean(past_v[-rec_n:]))
                    vol_ratio = (rec_v / peak_v) if peak_v > 0 else 1.0

                    target_entry = fibs["fib_618"] if entry_fib == "0.618" else fibs["fib_786"]
                    prev_close = float(past_c[-1])

                    if vol_ratio <= max_vol_ratio and prev_close > target_entry * 0.98:
                        if lows[t] <= target_entry:
                            raw_fill = min(opens[t], target_entry) if opens[t] < target_entry else target_entry
                            exec_entry = raw_fill * (1.0 + slip_rate)

                            if sl_mode == "Tight 20%":
                                sl_price = raw_fill * 0.80
                            elif sl_mode == "Below 0.886 Fib":
                                sl_price = fibs["fib_886"] * 0.92
                            else:
                                sl_price = raw_fill * 0.60

                            stop_pct = max(0.05, (exec_entry - sl_price) / exec_entry)
                            raw_pos_sol = risk_per_trade_sol / stop_pct
                            pos_sol = min(raw_pos_sol, equity * 0.15)

                            entry_friction = pos_sol * (fee_rate + slip_rate)
                            total_friction_sol += entry_friction
                            equity -= pos_sol * fee_rate

                            fibs_mc_snap = {k: v * supply_est for k, v in fibs.items()}
                            events.append({"time": cur_ts, "mc": exec_entry * supply_est, "type": "ENTRY", "label": f"SIGNAL ({entry_fib})"})

                            if lows[t] <= sl_price:
                                exec_exit = sl_price * (1.0 - slip_rate)
                                gross_mult = exec_exit / exec_entry
                                net_mult = gross_mult * (1.0 - fee_rate)
                                pnl_loss = pos_sol * (net_mult - 1.0) - pos_sol * fee_rate
                                equity += pos_sol * (net_mult - 1.0)
                                total_friction_sol += pos_sol * gross_mult * (slip_rate + fee_rate)
                                events.append({"time": cur_ts, "mc": exec_exit * supply_est, "type": "SL", "label": "SL (Same Bar)"})
                                trades.append(
                                    {
                                        "Symbol": symbol,
                                        "Entry Time": cur_ts,
                                        "Exit Time": cur_ts,
                                        "ATH MC ($)": running_ath_mc,
                                        "Entry MC ($)": exec_entry * supply_est,
                                        "Exit MC ($)": exec_exit * supply_est,
                                        "SL MC ($)": sl_price * supply_est,
                                        "Size (SOL)": round(pos_sol, 3),
                                        "PnL (SOL)": round(pnl_loss, 3),
                                        "ROI (%)": round((pnl_loss / pos_sol) * 100.0, 1),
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
                                    "sl_price": sl_price,
                                    "sl_mc": sl_price * supply_est,
                                    "sl_at_be": False,
                                    "pos_sol": pos_sol,
                                    "remaining_frac": 1.0,
                                    "realized_pnl_sol": -(pos_sol * fee_rate),
                                    "tps_hit": [],
                                    "fibs_mc": fibs_mc_snap,
                                    "tps": [
                                        {"name": "TP1 (ATH)", "price": fibs["ext_100"], "frac": 0.30, "hit": False},
                                        {"name": "TP2 (1.618)", "price": fibs["ext_1618"], "frac": 0.45, "hit": False},
                                        {"name": "TP3 (2.618)", "price": fibs["ext_2618"], "frac": 0.25, "hit": False},
                                    ],
                                }
                                in_pos = True
                                traded_ath_price = running_ath_price

        mtm_equity = equity
        if in_pos:
            unrealized_mult = (closes[t] / pos["exec_entry_price"]) - 1.0
            mtm_equity += pos["pos_sol"] * pos["remaining_frac"] * unrealized_mult

        peak_equity = max(peak_equity, mtm_equity)
        dd = ((peak_equity - mtm_equity) / peak_equity) * 100.0 if peak_equity > 0 else 0.0
        max_dd_pct = max(max_dd_pct, dd)
        eq_points.append({"time": cur_ts, "equity_sol": mtm_equity})

    if in_pos and pos is not None:
        last_ts = pd.Timestamp(times[-1])
        last_close = closes[-1] * (1.0 - slip_rate)
        gross_mult = last_close / pos["exec_entry_price"]
        net_mult = gross_mult * (1.0 - fee_rate)
        rem_sol_in = pos["pos_sol"] * pos["remaining_frac"]
        pnl_leg = rem_sol_in * (net_mult - 1.0)
        pos["realized_pnl_sol"] += pnl_leg
        equity += pnl_leg
        events.append({"time": last_ts, "mc": last_close * supply_est, "type": "MTM", "label": "OPEN (MTM)"})
        trades.append(_finalize_trade(symbol, pos, last_ts, last_close * supply_est, "OPEN (MTM Close)"))

    eq_df = pd.DataFrame(eq_points)
    metrics = compute_backtest_metrics(trades, initial_portfolio_sol, equity, max_dd_pct, total_friction_sol)
    return {"trades": trades, "events": events, "equity_curve": eq_df, "metrics": metrics}


def _finalize_trade(symbol: str, pos: dict, exit_time, exit_mc: float, outcome: str) -> dict:
    pnl = pos["realized_pnl_sol"]
    roi = (pnl / pos["pos_sol"]) * 100.0 if pos["pos_sol"] > 0 else 0.0
    return {
        "Symbol": symbol,
        "Entry Time": pd.Timestamp(pos["entry_time"]),
        "Exit Time": pd.Timestamp(exit_time),
        "ATH MC ($)": pos["ath_mc"],
        "Entry MC ($)": pos["entry_mc"],
        "Exit MC ($)": exit_mc,
        "SL MC ($)": pos["sl_mc"],
        "Size (SOL)": round(pos["pos_sol"], 3),
        "PnL (SOL)": round(pnl, 3),
        "ROI (%)": round(roi, 1),
        "Outcome": outcome,
        "TPs Hit": ", ".join(pos["tps_hit"]) if pos["tps_hit"] else "None",
        "_fibs_mc": pos.get("fibs_mc", {}),
    }


def _empty_metrics(initial_sol: float) -> dict:
    return {
        "total_trades": 0,
        "wins": 0,
        "losses": 0,
        "win_rate": 0.0,
        "net_pnl_sol": 0.0,
        "net_roi_pct": 0.0,
        "final_equity_sol": initial_sol,
        "profit_factor": 0.0,
        "expectancy_sol": 0.0,
        "max_dd_pct": 0.0,
        "total_friction_sol": 0.0,
    }


def compute_backtest_metrics(
    trades: list[dict],
    initial_sol: float,
    final_equity_sol: float,
    max_dd_pct: float,
    total_friction_sol: float,
) -> dict:
    if not trades:
        return _empty_metrics(initial_sol)

    pnls = [t["PnL (SOL)"] for t in trades]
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
        "net_pnl_sol": net_pnl,
        "net_roi_pct": (net_pnl / initial_sol) * 100.0 if initial_sol > 0 else 0.0,
        "final_equity_sol": initial_sol + net_pnl,
        "profit_factor": profit_factor,
        "expectancy_sol": net_pnl / len(trades),
        "max_dd_pct": max_dd_pct,
        "total_friction_sol": total_friction_sol,
    }
