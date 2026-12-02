# NIFTY 50 EMA 8/20 Backtest Platform

## Run
1. Install Python 3.10+.
2. In this folder run: `pip install -r requirements.txt`
3. Run: `streamlit run app.py`
4. Upload a CSV with `timestamp, open, high, low, close` columns.

## Mobile use
You can deploy this app to Streamlit Community Cloud from a GitHub repository, then open its web app URL on your phone.

## Data
Use a 5-minute NIFTY 50 index OHLC CSV for the period you want to analyze. The app does not download data or place orders. For Zerodha historical API, access requires the appropriate Kite Connect subscription and API setup; check current Zerodha terms and API limits.

## Assumptions
- EMA crossover signal is confirmed on a completed candle.
- Entry is at the next candle open.
- Exit on reverse crossover, optional stop/target, or end of day.
- 4 lots × configurable units per lot is applied to index points. This is an index-point proxy, not an options-premium backtest.
- If SL and target both touch in one candle, stop loss is assumed first.
