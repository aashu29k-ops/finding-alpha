import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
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

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-[#0a0d14] text-slate-100 flex flex-col font-sans overflow-x-clip max-w-full">
        <Header />
        <div className="flex flex-1 md:overflow-hidden">
          <Sidebar />
          <main className="flex-1 min-w-0 overflow-x-clip md:overflow-y-auto pb-24 md:pb-8">
            <Routes>
              <Route path="/" element={<DashboardPage />} />
              <Route path="/screener" element={<ScreenerPage />} />
              <Route path="/buffet" element={<BuffetScreenerPage />} />
              <Route path="/backtest" element={<BacktestPage />} />
              <Route path="/stock/:ticker" element={<StockDetailPage />} />
              <Route path="/heatmap" element={<HeatmapPage />} />
              <Route path="/watchlist" element={<WatchlistPage />} />
              <Route path="/options" element={<OptionsPage />} />
              <Route path="/news" element={<NewsPage />} />
              <Route path="/feedback" element={<FeedbackPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </div>
      </div>
    </BrowserRouter>
  );
};

export default App;
