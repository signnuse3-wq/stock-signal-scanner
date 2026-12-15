# -*- coding: utf-8 -*-
"""
Wyckoff Range Engine for Stock Signal Scanner
Causal Classic Wyckoff Range (Creek & Ice), Climax, Spring, UTAD, SOS/SOW, Phase Tracking & Multi-TP Engine
"""
from typing import Dict, Any
import pandas as pd
import numpy as np


def detect_wyckoff_structure(df: pd.DataFrame, window: int = 35) -> Dict[str, Any]:
    """
    Causally analyzes price & volume without look-ahead bias to detect:
    - Accumulation / Distribution Trading Range (Creek resistance & Ice support from prior cause)
    - Wyckoff Events: SC, BC, Spring, UTAD, SOS, SOW
    - Wyckoff Phases: A, B, C, D, E
    - Spring / UTAD Quality Scores (0-100)
    - Multi-Target Take Profits (TP1 1R, TP2 Measured Move, TP3 3R Expansion)
    """
    if df is None or len(df) < 15:
        return {}

    recent = df.tail(window).copy()
    highs = recent["High"].astype(float).values
    lows = recent["Low"].astype(float).values
    closes = recent["Close"].astype(float).values
    opens = recent["Open"].astype(float).values
    volumes = recent["Volume"].astype(float).values

    # Establish baseline consolidation box (88th / 12th quantiles of prior cause bars)
    # so liquidity-sweep wicks (Springs / UTADs) and Phase D breakouts are not absorbed into Creek/Ice.
    cause_slice = slice(0, max(10, len(recent) - 3))
    tr_high = round(float(np.percentile(highs[cause_slice], 88)), 2)
    tr_low = round(float(np.percentile(lows[cause_slice], 12)), 2)
    if tr_high <= tr_low:
        tr_high = round(float(np.max(highs[cause_slice])), 2)
        tr_low = round(float(np.min(lows[cause_slice])), 2)

    tr_mid = round(float((tr_high + tr_low) / 2.0), 2)
    tr_height = round(max(0.01, float(tr_high - tr_low)), 2)
    cur_p = round(float(closes[-1]), 2)

    events = []
    has_sc = False
    has_bc = False
    has_spring = False
    has_utad = False
    has_sos = False
    has_sow = False

    spring_score = 0
    utad_score = 0

    # Causal bar-by-bar scan: bar i is tested ONLY against prior structure [:i]
    for i in range(6, len(recent)):
        idx_dt = recent.index[i]
        c = closes[i]
        o = opens[i]
        h = highs[i]
        l = lows[i]
        v = volumes[i]
        spread = max(1e-6, h - l)

        prior_h = highs[max(0, i - 20): i]
        prior_l = lows[max(0, i - 20): i]
        prior_v = volumes[max(0, i - 20): i]
        prior_s = prior_h - prior_l

        vol_mean = float(np.mean(prior_v)) if len(prior_v) > 0 else 1.0
        spread_mean = float(np.mean(prior_s)) if len(prior_s) > 0 else 1.0
        prior_creek = float(np.percentile(prior_h, 88))
        prior_ice = float(np.percentile(prior_l, 12))
        prior_min = float(np.min(prior_l))
        prior_max = float(np.max(prior_h))

        is_high_vol = v > (1.35 * max(1.0, vol_mean))

        # Selling Climax (SC): high-volume wide-spread flush into new prior lows
        if l <= prior_min and is_high_vol and spread > (1.2 * spread_mean) and c < o:
            events.append({"idx": idx_dt, "name": "SC", "label": "SC (Selling Climax)", "price": round(l, 2), "type": "bullish", "pos": "below"})
            has_sc = True

        # Buying Climax (BC): high-volume wide-spread blow-off into new prior highs
        if h >= prior_max and is_high_vol and spread > (1.2 * spread_mean) and c > o:
            events.append({"idx": idx_dt, "name": "BC", "label": "BC (Buying Climax)", "price": round(h, 2), "type": "bearish", "pos": "above"})
            has_bc = True

        # Smart Spring (Phase C): sweeps below prior Ice support and recovers to close >= prior Ice
        if l < prior_ice and c >= prior_ice:
            recovery_pct = ((c - l) / spread) * 100.0
            quality = min(100, int(40 + (recovery_pct * 0.4) + (20 if is_high_vol else 10)))
            events.append({"idx": idx_dt, "name": "SPRING", "label": f"SPRING (Score: {quality})", "price": round(l, 2), "type": "bullish", "pos": "below"})
            has_spring = True
            spring_score = max(spring_score, quality)

        # UTAD (Phase C): sweeps above prior Creek resistance and rejects to close <= prior Creek
        if h > prior_creek and c <= prior_creek:
            rejection_pct = ((h - c) / spread) * 100.0
            quality = min(100, int(40 + (rejection_pct * 0.4) + (20 if is_high_vol else 10)))
            events.append({"idx": idx_dt, "name": "UTAD", "label": f"UTAD (Score: {quality})", "price": round(h, 2), "type": "bearish", "pos": "above"})
            has_utad = True
            utad_score = max(utad_score, quality)

        # Sign of Strength (SOS - Phase D): decisive high-volume close above prior Creek
        if c > prior_creek * 1.001 and is_high_vol and c > o:
            events.append({"idx": idx_dt, "name": "SOS", "label": "SOS (Sign of Strength)", "price": round(h, 2), "type": "bullish", "pos": "above"})
            has_sos = True

        # Sign of Weakness (SOW - Phase D): decisive high-volume close below prior Ice
        if c < prior_ice * 0.999 and is_high_vol and c < o:
            events.append({"idx": idx_dt, "name": "SOW", "label": "SOW (Sign of Weakness)", "price": round(l, 2), "type": "bearish", "pos": "below"})
            has_sow = True

    # Phase Determination (A -> B -> C -> D -> E)
    if cur_p > tr_high * 1.005 or (has_sos and cur_p >= tr_high):
        phase = "Phase E: Active Markup Trend"
        schematic = "ACCUMULATION SCHEMATIC COMPLETED"
        bias = "BULLISH MARKUP"
    elif cur_p < tr_low * 0.995 or (has_sow and cur_p <= tr_low):
        phase = "Phase E: Active Markdown Trend"
        schematic = "DISTRIBUTION SCHEMATIC COMPLETED"
        bias = "BEARISH MARKDOWN"
    elif has_sos or (has_spring and cur_p > tr_mid):
        phase = "Phase D: SOS & Range Breakout Initiation"
        schematic = "ACCUMULATION (Phase D SOS)"
        bias = "BULLISH BREAKOUT"
    elif has_sow or (has_utad and cur_p < tr_mid):
        phase = "Phase D: SOW & Range Breakdown Initiation"
        schematic = "DISTRIBUTION (Phase D SOW)"
        bias = "BEARISH BREAKDOWN"
    elif has_spring and not has_sow:
        phase = "Phase C: Smart Spring & Liquidity Sweep Test"
        schematic = "ACCUMULATION (Phase C Spring)"
        bias = "BULLISH REVERSAL SETUP"
    elif has_utad and not has_sos:
        phase = "Phase C: UTAD Upthrust & Distribution Test"
        schematic = "DISTRIBUTION (Phase C UTAD)"
        bias = "BEARISH REVERSAL SETUP"
    elif (has_sc or has_bc) and len(events) >= 2:
        phase = "Phase B: Building The Cause (Range Oscillation)"
        schematic = "NEUTRAL CONSOLIDATION (Phase B)"
        bias = "RANGE-BOUND"
    else:
        phase = "Phase A: Stopping The Prior Trend"
        schematic = "EARLY STAGE RANGE FORMATION"
        bias = "EQUILIBRIUM"

    is_bullish_struct = (
        "BULLISH" in bias
        or "ACCUMULATION" in schematic
        or (bias in ("RANGE-BOUND", "EQUILIBRIUM") and cur_p >= tr_mid)
    )
    if bias in ("RANGE-BOUND", "EQUILIBRIUM"):
        direction = "NEUTRAL"
    else:
        direction = "LONG" if is_bullish_struct else "SHORT"

    if is_bullish_struct:
        stop_loss = round(min(tr_low, cur_p) - max(0.05, 0.25 * tr_height), 2)
        risk = max(0.05, cur_p - stop_loss)
        tp1 = round(cur_p + (1.0 * risk), 2)
        tp2 = round(max(cur_p + (1.5 * risk), tr_high + tr_height), 2)
        tp3 = round(cur_p + (3.0 * risk), 2)
        measured_move_target = round(tr_high + tr_height, 2)
    else:
        stop_loss = round(max(tr_high, cur_p) + max(0.05, 0.25 * tr_height), 2)
        risk = max(0.05, stop_loss - cur_p)
        tp1 = round(max(0.01, cur_p - (1.0 * risk)), 2)
        tp2 = round(max(0.01, min(cur_p - (1.5 * risk), tr_low - tr_height)), 2)
        tp3 = round(max(0.01, cur_p - (3.0 * risk)), 2)
        measured_move_target = round(max(0.01, tr_low - tr_height), 2)

    return {
        "tr_high": tr_high,
        "tr_low": tr_low,
        "tr_mid": tr_mid,
        "tr_height": tr_height,
        "phase": phase,
        "schematic": schematic,
        "bias": bias,
        "direction": direction,
        "has_spring": has_spring,
        "spring_score": spring_score,
        "has_utad": has_utad,
        "utad_score": utad_score,
        "has_sos": has_sos,
        "has_sow": has_sow,
        "has_sc": has_sc,
        "has_bc": has_bc,
        "events": events[-10:],
        "stop_loss": stop_loss,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "measured_move": measured_move_target,
        "checklist": {
            "Selling Climax (SC)": has_sc,
            "Buying Climax (BC)": has_bc,
            "Spring Liquidity Sweep": has_spring,
            "UTAD Upthrust": has_utad,
            "Sign of Strength (SOS)": has_sos,
            "Sign of Weakness (SOW)": has_sow,
        },
    }
