import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { api } from './services/api';
import { LoginModal } from './components/LoginModal';
import { ProGate } from './components/ProGate';
import { Header } from './components/Header';
import { Sidebar } from './components/Sidebar';
import { DashboardPage } from './pages/DashboardPage';
import { ScreenerPage } from './pages/ScreenerPage';
import { StockDetailPage } from './pages/StockDetailPage';
import { HeatmapPage } from './pages/HeatmapPage';
import { WatchlistPage } from './pages/WatchlistPage';
import { OptionsPage } from './pages/OptionsPage';
import { NewsPage } from './pages/NewsPage';
import { BuffetScreenerPage } from './pages/BuffetScreenerPage';
import { BacktestPage } from './pages/BacktestPage';
import { FeedbackPage } from './pages/FeedbackPage';
import { AdminAccessPage } from './pages/AdminAccessPage';

const PageTracker: React.FC = () => {
  const location = useLocation();
  const { authLoading, tier } = useAuth();
  useEffect(() => {
    if (authLoading) return;
    api.trackPageView(location.pathname).catch(() => {});
  }, [location.pathname, authLoading, tier]);
  return null;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <PageTracker />
        <div className="min-h-screen bg-[#080b11] text-slate-100 flex flex-col font-sans overflow-x-clip max-w-full">
          <Header />
          <div className="flex flex-1 min-w-0 md:overflow-hidden">
            <Sidebar />
            <main className="flex-1 min-w-0 overflow-x-clip md:overflow-y-auto pb-24 md:pb-8">
              <Routes>
                <Route path="/" element={<DashboardPage />} />
                <Route
                  path="/screener"
                  element={
                    <ProGate featureName="Full Equity Screener">
                      <ScreenerPage />
                    </ProGate>
                  }
                />
                <Route
                  path="/buffet"
                  element={
                    <ProGate featureName="Buffett-Style Screen & 3-Statement DCF Engine">
                      <BuffetScreenerPage />
                    </ProGate>
                  }
                />
                <Route
                  path="/backtest"
                  element={
                    <ProGate featureName="Historical Valuation Backtesting Agent">
                      <BacktestPage />
                    </ProGate>
                  }
                />
                <Route path="/stock/:ticker" element={<StockDetailPage />} />
                <Route
                  path="/heatmap"
                  element={
                    <ProGate featureName="Market Cap & Sector Heatmap">
                      <HeatmapPage />
                    </ProGate>
                  }
                />
                <Route path="/watchlist" element={<WatchlistPage />} />
                <Route
                  path="/options"
                  element={
                    <ProGate featureName="Options Chain & Gamma Exposure (GEX)">
                      <OptionsPage />
                    </ProGate>
                  }
                />
                <Route path="/news" element={<NewsPage />} />
                <Route path="/feedback" element={<FeedbackPage />} />
                <Route path="/admin" element={<AdminAccessPage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </main>
          </div>
          <LoginModal />
        </div>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
