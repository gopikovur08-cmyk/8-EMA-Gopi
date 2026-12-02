import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import time

st.set_page_config(page_title="NIFTY 50 EMA Backtest", layout="wide")
st.title("NIFTY 50 | 5-Minute EMA 8/20 Backtest")
st.caption("Historical analysis only — no live orders. Upload 5-minute OHLC data as CSV.")

with st.sidebar:
    st.header("Strategy settings")
    lots = st.number_input("Lots", min_value=1, value=4, step=1)
    lot_size = st.number_input("Units per lot (verify current contract size)", min_value=1, value=65, step=1)
    fast_len = st.number_input("Fast EMA", min_value=1, value=8, step=1)
    slow_len = st.number_input("Slow EMA", min_value=2, value=20, step=1)
    sl_points = st.number_input("Stop loss (index points; 0 = off)", min_value=0.0, value=0.0, step=5.0)
    target_points = st.number_input("Target (index points; 0 = off)", min_value=0.0, value=0.0, step=5.0)
    cost_per_trade = st.number_input("Estimated costs per completed trade (₹)", min_value=0.0, value=0.0, step=10.0)
    flatten_eod = st.checkbox("Close positions at 15:25", value=True)
    st.caption("Signals use completed candles; entries are at the next candle open.")

file = st.file_uploader("Upload NIFTY 50 5-minute CSV", type=["csv"])
st.markdown("""
**CSV required columns:** `timestamp, open, high, low, close` (volume optional).  
Timestamp should be India market time or include a timezone. Data must cover the period you want to test.
""")

if file is None:
    st.info("Upload your 5-minute OHLC CSV to calculate results. This app does not invent historical results.")
    st.stop()

raw = pd.read_csv(file)
raw.columns = [str(c).strip().lower() for c in raw.columns]
aliases = {
    "date": "timestamp", "datetime": "timestamp", "time": "timestamp",
    "open price": "open", "high price": "high", "low price": "low", "close price": "close"
}
raw = raw.rename(columns={c: aliases.get(c, c) for c in raw.columns})
required = ["timestamp", "open", "high", "low", "close"]
missing = [c for c in required if c not in raw.columns]
if missing:
    st.error(f"Missing columns: {', '.join(missing)}. Rename your CSV columns to timestamp, open, high, low, close.")
    st.stop()

df = raw[required + (["volume"] if "volume" in raw.columns else [])].copy()
df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
for c in ["open", "high", "low", "close"]:
    df[c] = pd.to_numeric(df[c], errors="coerce")
df = df.dropna(subset=required).sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
if len(df) < max(fast_len, slow_len) + 3:
    st.error("Not enough valid candles for these EMA settings.")
    st.stop()

df["ema_fast"] = df["close"].ewm(span=int(fast_len), adjust=False).mean()
df["ema_slow"] = df["close"].ewm(span=int(slow_len), adjust=False).mean()
df["cross_up"] = (df["ema_fast"] > df["ema_slow"]) & (df["ema_fast"].shift(1) <= df["ema_slow"].shift(1))
df["cross_down"] = (df["ema_fast"] < df["ema_slow"]) & (df["ema_fast"].shift(1) >= df["ema_slow"].shift(1))

qty = int(lots) * int(lot_size)
trades = []
position = 0
entry_price = None
entry_time = None
entry_signal = None

for i in range(1, len(df)):
    row = df.iloc[i]
    prev = df.iloc[i-1]
    ts = row["timestamp"]
    px_open = float(row["open"])
    px_high = float(row["high"])
    px_low = float(row["low"])
    exit_reason = None
    exit_price = None

    # Risk exits checked on the current candle; if both SL and target are touched,
    # use the conservative assumption that stop-loss happened first.
    if position != 0:
        if position == 1:
            if sl_points > 0 and px_low <= entry_price - sl_points:
                exit_price, exit_reason = entry_price - sl_points, "Stop loss"
            elif target_points > 0 and px_high >= entry_price + target_points:
                exit_price, exit_reason = entry_price + target_points, "Target"
            elif bool(prev["cross_down"]):
                exit_price, exit_reason = px_open, "Reverse EMA cross"
        else:
            if sl_points > 0 and px_high >= entry_price + sl_points:
                exit_price, exit_reason = entry_price + sl_points, "Stop loss"
            elif target_points > 0 and px_low <= entry_price - target_points:
                exit_price, exit_reason = entry_price - target_points, "Target"
            elif bool(prev["cross_up"]):
                exit_price, exit_reason = px_open, "Reverse EMA cross"

        if flatten_eod and ts.time() >= time(15, 25) and exit_price is None:
            exit_price, exit_reason = px_open, "End of day"

        if exit_price is not None:
            points = (exit_price - entry_price) * position
            trades.append({
                "Entry time": entry_time, "Exit time": ts,
                "Side": "Long" if position == 1 else "Short",
                "Entry price": entry_price, "Exit price": exit_price,
                "Points": points, "Quantity": qty,
                "Gross P&L (₹)": points * qty,
                "Costs (₹)": float(cost_per_trade),
                "Net P&L (₹)": points * qty - float(cost_per_trade),
                "Exit reason": exit_reason
            })
            position, entry_price, entry_time = 0, None, None

    # Signal from the previous completed candle; execute at this candle's open.
    if position == 0:
        if bool(prev["cross_up"]):
            position, entry_price, entry_time = 1, px_open, ts
        elif bool(prev["cross_down"]):
            position, entry_price, entry_time = -1, px_open, ts

# Close any remaining position at final close
if position != 0:
    last = df.iloc[-1]
    exit_price = float(last["close"])
    points = (exit_price - entry_price) * position
    trades.append({
        "Entry time": entry_time, "Exit time": last["timestamp"],
        "Side": "Long" if position == 1 else "Short",
        "Entry price": entry_price, "Exit price": exit_price,
        "Points": points, "Quantity": qty,
        "Gross P&L (₹)": points * qty,
        "Costs (₹)": float(cost_per_trade),
        "Net P&L (₹)": points * qty - float(cost_per_trade),
        "Exit reason": "End of data"
    })

tr = pd.DataFrame(trades)
if tr.empty:
    st.warning("No EMA crossover trades found in the uploaded data.")
    st.stop()

tr["Exit time"] = pd.to_datetime(tr["Exit time"])
tr["Entry time"] = pd.to_datetime(tr["Entry time"])
tr["Equity (₹)"] = tr["Net P&L (₹)"].cumsum()
wins = tr[tr["Net P&L (₹)"] > 0]
losses = tr[tr["Net P&L (₹)"] < 0]
gross_profit = wins["Net P&L (₹)"].sum()
gross_loss = abs(losses["Net P&L (₹)"].sum())
profit_factor = gross_profit / gross_loss if gross_loss else np.nan
drawdown = tr["Equity (₹)"] - tr["Equity (₹)"].cummax()
total_net = tr["Net P&L (₹)"].sum()

c1,c2,c3,c4,c5 = st.columns(5)
c1.metric("Net P&L (₹)", f"₹{total_net:,.0f}")
c2.metric("Trades", f"{len(tr):,}")
c3.metric("Win rate", f"{len(wins)/len(tr)*100:.1f}%")
c4.metric("Profit factor", f"{profit_factor:.2f}" if np.isfinite(profit_factor) else "∞")
c5.metric("Max trade-equity drawdown", f"₹{abs(drawdown.min()):,.0f}")

st.subheader("Price & EMA")
fig = go.Figure()
fig.add_trace(go.Candlestick(x=df["timestamp"], open=df["open"], high=df["high"], low=df["low"], close=df["close"], name="NIFTY 50"))
fig.add_trace(go.Scatter(x=df["timestamp"], y=df["ema_fast"], name=f"EMA {fast_len}", line=dict(width=1.5)))
fig.add_trace(go.Scatter(x=df["timestamp"], y=df["ema_slow"], name=f"EMA {slow_len}", line=dict(width=1.5)))
fig.update_layout(height=550, xaxis_rangeslider_visible=False)
st.plotly_chart(fig, use_container_width=True)

st.subheader("Equity curve")
eq = go.Figure(go.Scatter(x=tr["Exit time"], y=tr["Equity (₹)"], mode="lines", name="Cumulative net P&L"))
eq.update_layout(height=300, yaxis_title="₹")
st.plotly_chart(eq, use_container_width=True)

st.subheader("Yearly results")
tr["Year"] = tr["Exit time"].dt.year
yearly = tr.groupby("Year").agg(
    Trades=("Net P&L (₹)", "count"),
    Net_PnL=("Net P&L (₹)", "sum"),
    Win_rate=("Net P&L (₹)", lambda s: (s > 0).mean() * 100)
).reset_index()
st.dataframe(yearly, use_container_width=True)

st.subheader("Trade log")
st.dataframe(tr.drop(columns=["Equity (₹)"]), use_container_width=True)
st.download_button("Download trade log CSV", tr.drop(columns=["Equity (₹)"]).to_csv(index=False), "nifty_ema_trade_log.csv", "text/csv")

st.warning("This is an index-point backtest, not an options-premium backtest. It multiplies index points by lots × units per lot. Real option P&L differs due to premium, delta, IV, spread, slippage, expiry and brokerage. Results depend on the uploaded data and assumptions.")
