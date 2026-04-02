# bloombergAPI-codex-win

Windows-based Bloomberg Desktop API demos and a reusable Taiwan industry analysis pipeline built with Python.

## What this repo does

This project sets up a local Python `venv`, connects to the Bloomberg Desktop API on Windows, and provides:

- basic Bloomberg API demos for reference data, historical data, intraday bars, and instrument search
- a reusable analysis script that ranks Taiwan TAIEX industry indexes by current market cap
- daily historical price exports for the selected top 12 industries
- cleaned CSV outputs for return analysis

## Project files

- [blpapi_demo.py](C:/Users/User/bloomberg_project/blpapi_demo.py): minimal Bloomberg request demos
- [taiwan_industry_analysis.py](C:/Users/User/bloomberg_project/taiwan_industry_analysis.py): Taiwan industry ranking and historical export pipeline
- [requirements.txt](C:/Users/User/bloomberg_project/requirements.txt): Python dependency source for Bloomberg `blpapi`
- [output](C:/Users/User/bloomberg_project/output): generated CSV analysis outputs

## Requirements

- Windows
- Bloomberg Terminal/Desktop API entitlement
- Bloomberg local service reachable on `127.0.0.1:8194`
- Python 3.11

If Bloomberg is not already listening locally, start:

```powershell
Start-Process -FilePath 'C:\blp\DAPI\bbcomm.exe'
```

## Setup

Create the virtual environment:

```powershell
C:\Users\User\AppData\Local\Programs\Python\Python311\python.exe -m venv .venv
```

Install dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Bloomberg demo commands

Reference data:

```powershell
.\.venv\Scripts\python.exe .\blpapi_demo.py reference
```

Historical data:

```powershell
.\.venv\Scripts\python.exe .\blpapi_demo.py historical
```

Intraday bar data:

```powershell
.\.venv\Scripts\python.exe .\blpapi_demo.py intraday-bar --start-datetime 2026-04-01T09:30:00-04:00 --end-datetime 2026-04-01T11:30:00-04:00
```

Instrument search:

```powershell
.\.venv\Scripts\python.exe .\blpapi_demo.py instrument-search "Taiwan Taiex" --max-results 50
```

## Taiwan industry analysis

Run the full Taiwan industry export:

```powershell
.\.venv\Scripts\python.exe .\taiwan_industry_analysis.py
```

Optional arguments:

```powershell
.\.venv\Scripts\python.exe .\taiwan_industry_analysis.py --start-date 20010101 --end-date 20251231 --top-n 12 --output-dir output
```

## Methodology

The analysis script:

1. pulls a predefined Bloomberg universe of Taiwan TAIEX industry indexes
2. requests `CUR_MKT_CAP` and `NAME`
3. ranks the universe by current market cap on the run date
4. keeps the top 12 industries
5. downloads daily `PX_LAST` history from `2001-01-01` to `2025-12-31`
6. computes:
   - daily return
   - cumulative return
   - total return
   - CAGR
   - annualized volatility
   - max drawdown
   - best and worst daily return
   - annual return by calendar year

## Output files

Generated files are written to [output](C:/Users/User/bloomberg_project/output):

- [taiwan_industry_candidate_ranking_2026-04-02.csv](C:/Users/User/bloomberg_project/output/taiwan_industry_candidate_ranking_2026-04-02.csv)
  Current market-cap ranking for the Taiwan industry universe, with a `selected_top_n` flag.
- [taiwan_top12_industry_prices_long_2001_2025.csv](C:/Users/User/bloomberg_project/output/taiwan_top12_industry_prices_long_2001_2025.csv)
  Long-format daily history. Best for Python, R, SQL, or BI tools.
- [taiwan_top12_industry_prices_wide_2001_2025.csv](C:/Users/User/bloomberg_project/output/taiwan_top12_industry_prices_wide_2001_2025.csv)
  Wide-format price table. Best for Excel-style analysis.
- [taiwan_top12_industry_summary_2001_2025.csv](C:/Users/User/bloomberg_project/output/taiwan_top12_industry_summary_2001_2025.csv)
  One-row-per-industry summary metrics.
- [taiwan_top12_industry_annual_returns_2001_2025.csv](C:/Users/User/bloomberg_project/output/taiwan_top12_industry_annual_returns_2001_2025.csv)
  Annual return table by industry and year.

## Notes about the data

- The current implementation uses `PX_LAST`, so returns are price returns, not total returns with dividends.
- Some Taiwan industry indexes in Bloomberg do not have history all the way back to `2001-01-02`.
- In the current exported top 12 set, several industries begin around `2007-06-29` or `2007-07-02`.
- Missing values in the wide CSV before an index launch date are expected.

## Example selected top 12 industries

Based on the current run in this workspace, the selected industries were:

- Electronics
- Semiconductors
- Electronic Components
- Financial & Insurance
- Computer & Peripheral Equipment
- Other Electronics
- Communications & Internet
- Shipping & Transportation
- Electric Machinery
- Optoelectronics
- Plastics
- Biotechnology & Medical Care

## Troubleshooting

If Bloomberg cannot connect:

- make sure Bloomberg Terminal is logged in
- make sure `bbcomm.exe` is running
- confirm `127.0.0.1:8194` is reachable

If Python cannot import `blpapi`:

- verify you are using `.\.venv\Scripts\python.exe`
- reinstall with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`

If `git` is missing on Windows:

- install Git for Windows first, then rerun the repo initialization and push commands

## Next ideas

- add total return fields if your Bloomberg entitlement supports them
- export rolling return and rolling volatility tables
- add factor or correlation analysis on top of the existing CSV outputs
