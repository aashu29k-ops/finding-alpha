import React, { useEffect, useRef } from 'react';
import { createChart, ColorType, IChartApi, ISeriesApi } from 'lightweight-charts';
import { OHLCVBar } from '../types';

interface Props {
  data: OHLCVBar[];
  ticker: string;
  chartType?: 'candlestick' | 'line';
}

export const PriceChart: React.FC<Props> = ({ data, ticker, chartType = 'candlestick' }) => {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<'Candlestick'> | ISeriesApi<'Line'> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);

  useEffect(() => {
    if (!chartContainerRef.current || !data || data.length === 0) return;

    if (chartRef.current) {
      chartRef.current.remove();
      chartRef.current = null;
    }

    const container = chartContainerRef.current;
    const chart = createChart(container, {
      layout: {
        background: { type: ColorType.Solid, color: '#0f1420' },
        textColor: '#94a3b8',
        fontSize: 11,
        fontFamily: 'JetBrains Mono, monospace',
      },
      grid: {
        vertLines: { color: '#1a2234' },
        horzLines: { color: '#1a2234' },
      },
      crosshair: {
        mode: 1,
        vertLine: { color: '#3b82f6', width: 1, style: 3 },
        horzLine: { color: '#3b82f6', width: 1, style: 3 },
      },
      rightPriceScale: {
        borderColor: '#1e293b',
        scaleMargins: {
          top: 0.1,
          bottom: 0.25,
        },
      },
      timeScale: {
        borderColor: '#1e293b',
        timeVisible: true,
        secondsVisible: false,
      },
      width: container.clientWidth,
      height: container.clientHeight || 400,
    });

    chartRef.current = chart;

    const formattedCandles = data
      .map((d) => {
        const timeStr = String(d.Date).split(' ')[0];
        return {
          time: timeStr,
          open: Number(d.Open),
          high: Number(d.High),
          low: Number(d.Low),
          close: Number(d.Close),
        };
      })
      .filter((d) => d.time && !isNaN(d.open) && !isNaN(d.high) && !isNaN(d.low) && !isNaN(d.close))
      .sort((a, b) => (a.time > b.time ? 1 : -1));

    const uniqueCandles: typeof formattedCandles = [];
    const seenTimes = new Set<string>();
    for (const c of formattedCandles) {
      if (!seenTimes.has(c.time)) {
        seenTimes.add(c.time);
        uniqueCandles.push(c);
      }
    }

    if (chartType === 'candlestick') {
      const candleSeries = chart.addCandlestickSeries({
        upColor: '#10b981',
        downColor: '#ef4444',
        borderVisible: false,
        wickUpColor: '#10b981',
        wickDownColor: '#ef4444',
      });
      candleSeries.setData(uniqueCandles as any);
      seriesRef.current = candleSeries;
    } else {
      const lineSeries = chart.addLineSeries({
        color: '#3b82f6',
        lineWidth: 2,
      });
      lineSeries.setData(
        uniqueCandles.map((c) => ({
          time: c.time,
          value: c.close,
        })) as any
      );
      seriesRef.current = lineSeries;
    }

    // Volume Series
    const volumeData = data
      .map((d) => {
        const timeStr = String(d.Date).split(' ')[0];
        const isUp = Number(d.Close) >= Number(d.Open);
        return {
          time: timeStr,
          value: Number(d.Volume || 0),
          color: isUp ? 'rgba(16, 185, 129, 0.25)' : 'rgba(239, 68, 68, 0.25)',
        };
      })
      .filter((d) => d.time && !isNaN(d.value))
      .sort((a, b) => (a.time > b.time ? 1 : -1));

    const uniqueVolumes: typeof volumeData = [];
    const seenVolTimes = new Set<string>();
    for (const v of volumeData) {
      if (!seenVolTimes.has(v.time)) {
        seenVolTimes.add(v.time);
        uniqueVolumes.push(v);
      }
    }

    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    chart.priceScale('').applyOptions({
      scaleMargins: {
        top: 0.8,
        bottom: 0,
      },
    });
    volumeSeries.setData(uniqueVolumes as any);
    volumeSeriesRef.current = volumeSeries;

    chart.timeScale().fitContent();

    const handleResize = () => {
      if (chartContainerRef.current && chartRef.current) {
        chartRef.current.applyOptions({
          width: chartContainerRef.current.clientWidth,
          height: chartContainerRef.current.clientHeight || 400,
        });
      }
    };

    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      if (chartRef.current) {
        chartRef.current.remove();
        chartRef.current = null;
      }
    };
  }, [data, chartType]);

  return (
    <div className="relative w-full h-full min-h-[420px] bg-[#0f1420] rounded-lg border border-[#1f293d] overflow-hidden">
      <div className="absolute top-3 left-4 z-10 flex items-center gap-2 pointer-events-none">
        <span className="text-xs font-mono font-bold text-slate-200 tracking-wider bg-[#161f30]/80 px-2 py-0.5 rounded border border-[#23314a]">
          {ticker}
        </span>
        <span className="text-[11px] font-mono text-slate-400">TradingView Lightweight Charts</span>
      </div>
      <div ref={chartContainerRef} className="w-full h-full min-h-[420px]" />
    </div>
  );
};
