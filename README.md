# Finding Alpha - Professional Equity Research Terminal

**Finding Alpha** is a full-stack, institutional-grade stock market research platform inspired by Finviz with original UI, branding, architecture, and real-market data integration.

---

## Key Capabilities

1. **Market Overview**: Real-time / delayed tracking of major global indices (S&P 500, Nasdaq, Dow Jones, Russell 2000, VIX, FTSE, DAX, Nikkei), US 10Y/2Y Treasury Yields, Gold, Crude Oil, and Bitcoin.
2. **Stock Screener**: Multi-factor quantitative screening inspired by Finviz with presets (*S&P 500 Mega-Cap, Tech & Semiconductors, High Growth Momentum, Dividend Aristocrats, Financials, Healthcare, Energy*), numeric valuation filters (P/E, ROE, RSI), column sorting, and CSV export.
3. **Comprehensive Stock Detail (`/stock/:ticker`)**:
   - **TradingView Lightweight Charts**: Interactive Candlestick and Line charts across 1D, 5D, 1M, 3M, 6M, YTD, 1Y, 5Y, and MAX intervals with volume histogram overlay.
   - **Fundamentals Matrix**: Valuation metrics (P/E, Forward P/E, PEG, P/S, P/B, EV/EBITDA), profitability ratios (Gross/Operating/Net margins, ROE, ROA, ROIC), and balance sheet health.
   - **Financial Statements**: SEC-sourced Income Statement, Balance Sheet, and Cash Flow Statement with Annual and Quarterly toggles.
   - **Options Chain & Greeks**: Real-time options feed with Black-Scholes Delta, Gamma, Theta, Vega, and Implied Volatility.
   - **Insider Trading Feed**: SEC Form 4 insider transactions with buyer/seller relationships and transaction values.
   - **Stock News**: Company-specific headlines and press releases.
4. **Market Heatmap**: Interactive treemap organized by market capitalization and sector performance with color-coded intensity.
5. **Watchlists**: Persistent SQLite-backed watchlists (*My Stocks, High Growth, Dividends, etc.*) with custom naming, live quotes, and stock additions/removals.
6. **Options Flow & Gamma Exposure (GEX)**: Institutional market maker positioning, Call Wall strike, Put Wall strike, Net Gamma profile, and GEX by strike bar visualization.
7. **Global Financial Wire**: Real-time aggregated financial headlines from WSJ, CNBC, Reuters, MarketWatch, Bloomberg, and FT with keyword search and source filtering.
8. **Data Freshness Indicators**: Strict adherence to no fake data. Clear badges displaying `LIVE`, `DELAYED (~15M)`, or `EOD` alongside UTC timestamps.
9. **Mobile PWA & Android APK**: Responsive terminal interface with bottom navigation, standalone manifest, and Capacitor integration for Android APK builds.

---

## System Architecture

```
                    ┌──────────────────────────────────────────┐
                    │          React + TypeScript Frontend     │
                    │        (Vite + Tailwind + Lightweight)   │
                    └────────────────────┬─────────────────────┘
                                         │ REST API / JSON
                    ┌────────────────────▼─────────────────────┐
                    │           Python FastAPI Backend         │
                    │       (Routers, Black-Scholes Engine)    │
                    └──────────────┬──────────────────┬────────┘
                                   │                  │
                ┌──────────────────▼──────┐    ┌──────▼──────────────────┐
                │   Finviz / YFinance     │    │   SQLite Database       │
                │   Modular Data Provider │    │ (Watchlists, Screens)   │
                └─────────────────────────┘    └─────────────────────────┘
```

---

## 1-Click Launch

Double-click `run_finding_alpha.bat` in the root folder or in `finding-alpha/`.

The script automatically:
1. Detects your laptop's local Wi-Fi IP address.
2. Starts the **FastAPI Backend** on port `8000`.
3. Starts the **Vite Frontend** on port `5173`.
4. Launches your default web browser to `http://localhost:5173`.

---

## Manual Execution

### Backend
```bash
cd backend
C:\Users\DELL\Desktop\stock-dashboard\pyenv\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000
```
- Interactive Swagger API Docs: `http://localhost:8000/docs`

### Frontend
```bash
cd frontend
npm run dev
```
- Web Terminal: `http://localhost:5173`

---

## Mobile & LAN Access (Same Wi-Fi)

To access Finding Alpha from your iPhone, Android, or tablet connected to the same Wi-Fi network:
1. Find your laptop's local IP address (e.g., `192.168.1.15`).
2. Open your mobile browser and navigate to:
   ```
   http://<YOUR_LAPTOP_IP>:5173
   ```
3. **PWA Installation**:
   - **Android Chrome**: Tap the menu (three dots) -> **"Add to Home screen"** or **"Install app"**.
   - **iOS Safari**: Tap the Share button -> **"Add to Home Screen"**.

---

## Building Android APK (Capacitor)

The repository is configured for Capacitor packaging into a standalone Android `.apk`:

```bash
cd frontend
npm install @capacitor/core @capacitor/cli @capacitor/android
npx cap init "Finding Alpha" "com.findingalpha.terminal" --web-dir dist
npm run build
npx cap add android
npx cap open android
```
In Android Studio:
1. Go to **Build** -> **Build Bundle(s) / APK(s)** -> **Build APK(s)**.
2. The generated APK will be in `android/app/build/outputs/apk/debug/app-debug.apk`.
