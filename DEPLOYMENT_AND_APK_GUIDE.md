# Finding Alpha — Zero-Local-Hosting Cloud Deployment & Shareable Android APK Guide

Author: **Ashutosh Kaushik**

This guide lets you run **Finding Alpha** 24/7 in the cloud and distribute a standalone, shareable **`Finding-Alpha.apk`** that works on **any Wi-Fi or 4G/5G network worldwide** — even when your laptop is completely turned off.

---

## Why Cloud Deployment Is Needed for a Standalone Shareable APK

Finding Alpha's Python FastAPI engine performs live queries against SEC EDGAR, Yahoo Finance, NSE/BSE, World Bank, and FRED, runs the 3-Statement DCF & Buffett Screener, and serves your Watchlists & Suggestions database.  
By hosting that backend once on a free cloud service (**Render** or **Railway**), any phone anywhere in the world can install your `Finding-Alpha.apk` and pull live market data over cellular/Wi-Fi without touching your laptop.

---

## Step 1: Put Finding Alpha Online (Free on Render.com — ~5 Minutes, No `git` CLI Needed)

We already generated a clean upload bundle (without `node_modules` or local caches) at:
`c:\Users\DELL\Desktop\stock-dashboard\finding-alpha-cloud-deploy.zip`

1. Extract `finding-alpha-cloud-deploy.zip` to a temporary folder (or keep `finding-alpha/` open).
2. Create a free GitHub repository (e.g., `finding-alpha`) on [github.com/new](https://github.com/new) and upload the contents using GitHub's **"uploading an existing file"** link (make sure `Dockerfile`, `render.yaml`, `.github/workflows/build-android-apk.yml`, `backend/`, and `frontend/` are at the repo root).
3. Sign in to [Render.com](https://render.com) with GitHub → click **New + → Blueprint** (or **New + → Web Service**) and select your `finding-alpha` repository.
   - `render.yaml` (`runtime: docker`, `plan: free`, `healthCheckPath: /health`) is detected automatically.
4. Click **Apply / Deploy** and wait ~4–6 minutes for the Docker image to finish building.
5. Render gives you a permanent HTTPS URL, for example:
   ```
   https://finding-alpha.onrender.com
   ```
   Verify `https://finding-alpha.onrender.com/health` returns `{"status":"ok"}`.

> **Tip for Free Tier Wakeup:** Render's free tier sleeps after 15 minutes of inactivity (~30–50s cold start on first open). You can add a free [UptimeRobot](https://uptimerobot.com) HTTP monitor pinging `https://finding-alpha.onrender.com/health` every 5 minutes to keep it warm.
>
> **Alternative Host:** [Railway.app](https://railway.app) (`railway.json` is pre-configured for `Dockerfile` + `/health`).

---

## Step 2: Build Your Shareable `Finding-Alpha.apk` (Zero Android Studio / Zero Java Required)

Choose either **Option A (Native Capacitor APK via GitHub Actions — Recommended)** or **Option B (Instant PWABuilder APK)**. Both produce a real `.apk` file in the cloud in ~2–3 minutes.

### Option A — Native Capacitor APK via GitHub Actions (1-Click Cloud Build)
Because Java JDK and Android SDK are not needed on your laptop, we pre-configured `.github/workflows/build-android-apk.yml`:
1. Open your GitHub repository → click the **Actions** tab.
2. Click **Build Finding Alpha Android APK** on the left → click **Run workflow**.
3. Paste your Render HTTPS URL into **`cloud_url`** (for example: `https://finding-alpha.onrender.com`) and click **Run workflow**.
4. Wait ~3 minutes for the green checkmark → open the workflow run → download the **`Finding-Alpha-1.0.0-APK`** artifact zip and extract **`Finding-Alpha-1.0.0.apk`**.

### Option B — Instant APK via PWABuilder (Browser-Only, ~2 Minutes)
1. Open [PWABuilder.com](https://www.pwabuilder.com/) and paste your deployed HTTPS URL (`https://finding-alpha.onrender.com`).
2. Click **Start** → **Package For Stores** → **Android** → **Generate Package**.
3. Download the zip and take out the installable **`.apk`** file inside.

> **No Rebuild Needed If Your Cloud URL Ever Changes:** Inside the app, open **Feedback & Suggestions → Cloud Server & Mobile App Connection**, paste any new cloud URL, tap **Save URL**, and tap **Test Connection**.

---

## Step 3: Share & Install on Any Android Phone

1. Send **`Finding-Alpha-1.0.0.apk`** directly via WhatsApp, Telegram, Email, or Google Drive link.
2. On the Android phone, tap the downloaded `.apk` → if Android asks, allow **"Install unknown apps"** once → tap **Install**.
3. Open **Finding Alpha** from the Android app drawer — it launches with your custom dark-terminal icon and connects over any Wi-Fi, 4G, or 5G network worldwide.

---

## Optional: Local Android Studio Build (If You Install Android Studio Later)
If you ever install Android Studio + JDK 21 locally:
```powershell
cd c:\Users\DELL\Desktop\stock-dashboard\finding-alpha\frontend
$env:VITE_API_BASE_URL="https://finding-alpha.onrender.com/api"
node .\node_modules\vite\bin\vite.js build
node .\node_modules\@capacitor\cli\bin\capacitor sync android
cd android
.\gradlew.bat assembleDebug
```
Output APK: `frontend\android\app\build\outputs\apk\debug\app-debug.apk`.
