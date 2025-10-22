# ==============================================
# Short-Term Trading Assistant (Streamlit or CLI fallback)
# ----------------------------------------------
# ✅ What this does
# - (Streamlit) Candlestick + EMA20/EMA50 + VWAP chart via Plotly
# - Highest↔Lowest % swing for 1d / 1mo / 1y / 10y
# - Day-trade or 1–3 day swing plan with TP/SL sliders, ATR trailing option
# - Auto “letter” with entry/exit levels for 예약 주문(OCO/브래킷)
# - If Streamlit is NOT installed, runs a **CLI fallback**: prints a letter and runs tests.
#
# 🛠 How to run (always port 8503)
# 1) Create a venv (optional)
# 2) Create `requirements.txt` next to this file:
#      streamlit==1.38.0
#      yfinance==0.2.43
#      plotly==5.24.1
#      pandas==2.2.2
#      numpy==1.26.4
# 3) Install & run Streamlit:
#      pip install -r requirements.txt
#      streamlit run app.py --server.port=8503 --server.runOnSave=true
#
# ▶ If you **cannot install streamlit** in your environment, just run:
#      python app.py
#   It will enter CLI mode, print guidance, execute tests, and (if yfinance is available)
#   print a one-shot “letter”.
#
# ⚠️ Risk note
# Educational use only. No financial advice. Past performance ≠ future results.
# ==============================================

from __future__ import annotations
import math
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Tuple

import numpy as np
import pandas as pd

# Optional deps
try:
    import streamlit as st  # type: ignore
    STREAMLIT_AVAILABLE = True
except Exception:  # ModuleNotFoundError or other import problems
    STREAMLIT_AVAILABLE = False

try:
    import yfinance as yf  # type: ignore
    YF_AVAILABLE = True
except Exception:
    YF_AVAILABLE = False

try:
    import plotly.graph_objects as go  # type: ignore
    PLOTLY_AVAILABLE = True
except Exception:
    PLOTLY_AVAILABLE = False

# --------- TIMEZONE ---------
KST = timezone(timedelta(hours=9))


def to_kst(ts: pd.Timestamp) -> pd.Timestamp:
    if ts.tzinfo is None:
        return ts.tz_localize("UTC").tz_convert("Asia/Seoul")
    return ts.tz_convert("Asia/Seoul")


# --------- INDICATORS ---------
def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range (simple rolling mean of True Range)."""
    high, low, close_prev = df["high"], df["low"], df["close"].shift(1)
    tr1 = (high - low).abs()
    tr2 = (high - close_prev).abs()
    tr3 = (low - close_prev).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def vwap(df: pd.DataFrame) -> pd.Series:
    pv = (df["close"] * df["volume"]).cumsum()
    vv = df["volume"].cumsum().replace(0, np.nan)
    return pv / vv


def pct(a: float, b: float) -> float:
    return (a - b) / b * 100 if b else np.nan


# --------- DATA LOADER ---------
@contextmanager
def _dummy_spinner(msg: str):
    # CLI fallback spinner (no-op)
    yield


if STREAMLIT_AVAILABLE:
    _spinner = st.spinner
else:
    _spinner = _dummy_spinner


def _rename_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={
        "Open": "open", "High": "high", "Low": "low", "Close": "close", "Adj Close": "adj_close", "Volume": "volume"
    })


def load_price(ticker: str, period: str, interval: str) -> pd.DataFrame:
    """Fetch OHLCV via yfinance. Returns empty DF if unavailable or failure."""
    if not YF_AVAILABLE:
        return pd.DataFrame()
    d = yf.download(ticker, period=period, interval=interval, auto_adjust=False, progress=False)
    if d is None or d.empty:
        return pd.DataFrame()
    df = _rename_ohlcv(d)
    df.index = pd.to_datetime(df.index)
    # yfinance returns tz-aware for intraday, naive for daily; normalize to Asia/Seoul for display
    try:
        df.index = df.index.tz_convert("Asia/Seoul")
    except Exception:
        df.index = df.index.tz_localize("UTC").tz_convert("Asia/Seoul")
    return df


# --------- RANGE STATS ---------
def range_stats_yf(ticker: str) -> pd.DataFrame:
    """Compute swing stats using multiple windows. Returns possibly NaNs if data missing."""
    rows: list[Tuple[str, float, float, float, float]] = []
    windows = [
        ("1 day", "2d", "5m"),
        ("1 month", "1mo", "1h"),
        ("1 year", "1y", "1d"),
        ("10 years", "10y", "1wk"),
    ]
    for label, per, itv in windows:
        if not YF_AVAILABLE:
            rows.append((label, np.nan, np.nan, np.nan, np.nan))
            continue
        d = yf.download(ticker, period=per, interval=itv, auto_adjust=False, progress=False)
        if d is None or d.empty:
            rows.append((label, np.nan, np.nan, np.nan, np.nan))
            continue
        hi = float(d["High"].max())
        lo = float(d["Low"].min())
        oc = float(d["Close"].iloc[-1])
        swing_pct = pct(hi, lo)
        dist_from_low = pct(oc, lo)
        rows.append((label, hi, lo, swing_pct, dist_from_low))
    return pd.DataFrame(rows, columns=["Window", "High", "Low", "High↔Low %", "Now vs Low %"])


# --------- CORE SUGGESTION LOGIC (UI-agnostic) ---------
def suggest_levels(df: pd.DataFrame, seed: float, risk_pct: float, target_pct: float, stop_pct: float, use_trailing: bool) -> dict:
    if df.empty:
        return {
            "trend": "Unknown",
            "suggested_entry": np.nan,
            "tp_price": np.nan,
            "sl_price": np.nan,
            "qty": 0,
            "position_value": 0.0,
            "risk_amount": seed * (risk_pct / 100.0),
            "trail_note": "",
        }

    work = df.copy()
    work["ema20"] = ema(work["close"], 20)
    work["ema50"] = ema(work["close"], 50)
    work["atr14"] = atr(work)
    work["vwap"] = vwap(work)

    last = work.iloc[-1]
    if (last["close"] > last["ema20"] > last["ema50"]):
        trend = "Bullish"
        suggested_entry = float(max(last["vwap"], last["ema20"]))
    elif (last["close"] < last["ema20"] < last["ema50"]):
        trend = "Bearish"
        suggested_entry = float(min(last["vwap"], last["ema20"]))
    else:
        trend = "Sideways"
        suggested_entry = float(last["close"])

    tp_price = suggested_entry * (1 + target_pct / 100)
    sl_price = suggested_entry * (1 - stop_pct / 100)

    risk_amount = seed * (risk_pct / 100)
    sl_dist = abs(suggested_entry - sl_price)
    qty = int(max(math.floor(risk_amount / sl_dist), 0)) if sl_dist > 0 else 0
    position_value = qty * suggested_entry

    trail_note = ""
    if use_trailing and not work["atr14"].dropna().empty:
        last_atr = float(work["atr14"].iloc[-1])
        trailing = suggested_entry - 1.5 * last_atr
        trail_note = f"Trailing stop (ATR×1.5) ≈ {trailing:,.2f}."

    return {
        "trend": trend,
        "suggested_entry": suggested_entry,
        "tp_price": tp_price,
        "sl_price": sl_price,
        "qty": qty,
        "position_value": position_value,
        "risk_amount": risk_amount,
        "trail_note": trail_note,
        "df": work,
    }


def build_letter(ticker: str, suggestion: dict, target_pct: float, stop_pct: float) -> str:
    today = datetime.now(KST).strftime("%Y-%m-%d (%a)")
    return (
        f"{today}\n\n"
        f"종목: {ticker}\n"
        f"현재 추세: {suggestion['trend']}\n\n"
        f"● 진입가(예약 매수): 약 {suggestion['suggested_entry']:,.2f}\n"
        f"● 익절가(TP): {suggestion['tp_price']:,.2f}  (목표 수익률 {target_pct:.1f}%)\n"
        f"● 손절가(SL): {suggestion['sl_price']:,.2f}  (허용 손실률 {stop_pct:.1f}%)\n"
        f"● 수량: {suggestion['qty']:,} (거래 금액 약 ₩{suggestion['position_value']:,.0f}, 1회 위험액 약 ₩{suggestion['risk_amount']:,.0f})\n\n"
        f"메모: {suggestion['trail_note'] if suggestion['trail_note'] else '고정 손절 사용. 시가/갭 변동 크면 체결가 조정.'}\n\n"
        f"규칙 요약:\n"
        f"- 매수: 가격이 EMA20/VWAP 부근으로 되돌림 뒤 양봉 마감 시.\n"
        f"- 매도(익절): +{target_pct:.1f}% 도달 시 전량 또는 절반 청산.\n"
        f"- 손절: -{stop_pct:.1f}% 도달 시 청산. (재진입은 추세 유지 시 가능)\n"
        f"- 시간 손절: 체결 후 60~90분 내 목표 미도달·약세 전환 시 청산 고려.\n\n"
        f"참고: 학습/연습용. 실매매 전 모의로 충분히 검증하세요."
    )


# --------- STREAMLIT UI (only if available) ---------

def run_streamlit_app():
    st.set_page_config(page_title="Short-Term Trading Assistant", layout="wide")

    st.sidebar.header("🧭 Controls")
    def_ticker = st.sidebar.text_input("Ticker (e.g., AAPL, MSFT, SPY, ^KS11, 005930.KS)", value="005930.KS")
    period = st.sidebar.selectbox("Data window", ["1d", "5d", "1mo", "3mo", "6mo", "1y"], index=1)
    interval = st.sidebar.selectbox("Candle interval", ["1m", "5m", "15m", "30m", "60m"], index=1)

    st.sidebar.markdown("---")
    st.sidebar.subheader("🎯 Trade Plan")
    seed = st.sidebar.number_input("Seed (₩)", value=800000, min_value=10000, step=10000)
    risk_per_trade_pct = st.sidebar.slider("Risk per trade (%)", 0.2, 2.0, 1.0, 0.1)
    target_pct = st.sidebar.slider("Take‑profit target (%)", 0.3, 2.0, 1.0, 0.1)
    stop_pct = st.sidebar.slider("Stop‑loss (%)", 0.3, 1.5, 0.6, 0.1)
    use_trailing = st.sidebar.checkbox("Use trailing stop (ATR × 1.5)", value=True)

    st.sidebar.markdown("---")
    st.sidebar.subheader("📨 Letter Options")
    want_letter = st.sidebar.checkbox("Generate daily letter", value=True)

    with _spinner("Loading price data…"):
        df = load_price(def_ticker, period=period, interval=interval)

    if df.empty:
        st.error("No data returned (yfinance unavailable or ticker/period/interval issue). Try another ticker or install dependencies.")
        st.stop()

    # Indicators for chart
    work = df.copy()
    work["ema20"] = ema(work["close"], 20)
    work["ema50"] = ema(work["close"], 50)
    work["vwap"] = vwap(work)
    work["atr14"] = atr(work)

    # Header
    left, right = st.columns([0.7, 0.3])
    with left:
        st.markdown(f"## {def_ticker} — Short-Term Trading Assistant")
        st.caption(f"KST now: {datetime.now(KST).strftime('%Y-%m-%d %H:%M')}  |  Period: {period}  |  Interval: {interval}")
    with right:
        last_close = float(work["close"].iloc[-1])
        st.metric("Last Price", f"{last_close:,.2f}")

    # Chart
    if PLOTLY_AVAILABLE:
        fig = go.Figure()
        fig.add_trace(go.Candlestick(x=work.index, open=work["open"], high=work["high"], low=work["low"], close=work["close"], name="Price"))
        fig.add_trace(go.Scatter(x=work.index, y=work["ema20"], mode="lines", name="EMA20"))
        fig.add_trace(go.Scatter(x=work.index, y=work["ema50"], mode="lines", name="EMA50"))
        fig.add_trace(go.Scatter(x=work.index, y=work["vwap"], mode="lines", name="VWAP"))
        fig.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.warning("Plotly not available; skipping chart. Install plotly to enable charts.")

    # Range stats
    stats_df = range_stats_yf(def_ticker)
    st.subheader("Range Statistics (Highest ↔ Lowest)")
    st.dataframe(stats_df, use_container_width=True)

    # Suggestions
    suggestion = suggest_levels(work, seed=seed, risk_pct=risk_per_trade_pct, target_pct=target_pct, stop_pct=stop_pct, use_trailing=use_trailing)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Trend", suggestion["trend"]) 
    col2.metric("Suggested Entry", f"{suggestion['suggested_entry']:,.2f}")
    col3.metric("TP (target)", f"{suggestion['tp_price']:,.2f} / {target_pct:.1f}%")
    col4.metric("SL (stop)", f"{suggestion['sl_price']:,.2f} / {stop_pct:.1f}%")

    st.caption(f"Risk per trade ≈ ₩{suggestion['risk_amount']:,.0f} | Qty ≈ {suggestion['qty']:,} | Position ≈ ₩{suggestion['position_value']:,.0f}")

    if suggestion["trail_note"]:
        st.info(suggestion["trail_note"])

    if want_letter:
        st.subheader("📨 Daily Letter (for 예약 주문)")
        body = build_letter(def_ticker, suggestion, target_pct=target_pct, stop_pct=stop_pct)
        st.code(body)

    with st.expander("How to use these levels with 예약 주문 (OCO)"):
        st.markdown(
            f"""
            **Bracket/OCO 예시** (진입 {suggestion['suggested_entry']:,.2f} 기준):  
            - **Limit Buy**: {suggestion['suggested_entry']:,.2f}  
            - **Take Profit (Limit Sell)**: {suggestion['tp_price']:,.2f} (+{target_pct:.1f}%)  
            - **Stop Loss (Stop/Stop Market)**: {suggestion['sl_price']:,.2f} (-{stop_pct:.1f}%)  

            브로커마다 명칭이 다르므로, "Bracket order" 또는 "OCO"(One‑Cancels‑Other)를 지원하는지 확인하세요.
            """
        )

    st.markdown("\n\n—")
    st.caption("Educational use only. No financial advice. Data by Yahoo Finance (yfinance).")


# --------- TESTS (no external I/O) ---------

def run_tests() -> None:
    """Basic, fast tests for core helpers. ALWAYS ADD tests if none exist."""
    # pct
    assert round(pct(110, 100), 4) == 10.0
    assert np.isnan(pct(1, 0))

    # ema against a simple series
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    e = ema(s, span=2)
    # EMA(2) first two values should be finite and increasing
    assert np.isfinite(e.iloc[0]) and e.iloc[-1] > e.iloc[0]

    # ATR & VWAP on a toy OHLCV set
    toy = pd.DataFrame({
        "open": [10, 10.5, 10.2, 10.8],
        "high": [10.6, 10.8, 10.9, 11.0],
        "low":  [9.9, 10.1, 10.0, 10.5],
        "close":[10.5, 10.2, 10.8, 10.9],
        "volume":[1000, 1200, 800, 1500],
    })
    a = atr(toy, period=2)
    v = vwap(toy)
    assert a.notna().sum() >= 1  # should compute something
    assert v.notna().all()       # VWAP defined once cumulative volume > 0

    # Suggestion basic invariants
    sug = suggest_levels(toy, seed=800000, risk_pct=1.0, target_pct=1.0, stop_pct=0.6, use_trailing=True)
    assert sug["tp_price"] > sug["suggested_entry"] > 0
    assert sug["suggested_entry"] > sug["sl_price"] >= 0
    assert sug["qty"] >= 0

    print("[tests] All tests passed.")


# --------- CLI FALLBACK ---------

def run_cli():
    print("\n[info] Streamlit is not available in this environment.")
    print("- To use the full UI, install dependencies and run Streamlit:")
    print("  pip install -r requirements.txt")
    print("  streamlit run app.py --server.port=8503 --server.runOnSave=true")

    # Always run tests in CLI
    run_tests()

    # Try a quick letter if yfinance is available
    if not YF_AVAILABLE:
        print("\n[warn] yfinance is not available. Skipping live data letter.")
        return

    ticker = "005930.KS"
    period, interval = "5d", "15m"
    print(f"\n[demo] Fetching {ticker} ({period} / {interval}) to build a sample letter…")
    df = load_price(ticker, period=period, interval=interval)
    if df.empty:
        print("[warn] Could not download data (network or API). Letter skipped.")
        return

    suggestion = suggest_levels(df, seed=800000, risk_pct=1.0, target_pct=1.0, stop_pct=0.6, use_trailing=True)
    letter = build_letter(ticker, suggestion, target_pct=1.0, stop_pct=0.6)
    print("\n========== DAILY LETTER ==========")
    print(letter)
    print("=================================\n")


# --------- ENTRYPOINT ---------
if __name__ == "__main__":
    if STREAMLIT_AVAILABLE:
        # When executed by streamlit, this block may still run; guard with attribute check
        # Streamlit runs the script; we call the UI only in Streamlit context
        try:
            run_streamlit_app()
        except Exception as e:
            # In rare cases Streamlit import succeeds but environment lacks plotly/yf
            sys.stderr.write(f"[fatal] Streamlit runtime error: {e}\n")
            run_cli()
    else:
        run_cli()
