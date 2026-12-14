import React, { useState, useMemo, useRef, useEffect } from 'react';

import {
  Activity,
  Search,
  Star,
  Download,
  LayoutGrid,
  Columns,
  CheckCircle2,
  XCircle,
  Calculator,
  Database,
  Upload,
  RefreshCw,
  FileJson,
  X,
  AlertCircle
} from 'lucide-react';

interface Candle {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

interface StockSetup {
  ticker: string;
  name: string;
  sector: string;
  close: number;
  changePct: number;
  status: 'BREAKOUT' | 'FORMING' | string;
  tradeStyle?: 'INTRADAY' | 'POSITIONAL' | string;
  setupScore?: number;
  contractions: number[];
  pivot: number;
  stopLoss: number;
  distToPivot: number;
  volRatio: number;
  rsRating: number;
  trendScore: number;
  side?: 'LONG' | 'SHORT'; strategyLabel?: string; histWinRate?: number;
  sma50: number;
  sma150: number;
  sma200: number;
  high52w: number;
  low52w: number;
  candles?: Candle[];
}

const FEED_URL =
  'https://raw.githubusercontent.com/viru-git/nse-vcp-scanner/main/vcp_results.json';


// --- SEED / DEMO DATA (SIMULATED NSE VCP SETUPS) ---
const DEMO_STOCKS: StockSetup[] = [
  {
    ticker: 'TRENT',
    name: 'Trent Ltd',
    sector: 'Consumer Retail',
    close: 7420.5,
    changePct: 3.45,
    status: 'BREAKOUT',
    contractions: [18.4, 9.2, 3.8],
    pivot: 7350.0,
    stopLoss: 7070.0,
    distToPivot: -0.96,
    volRatio: 2.15,
    rsRating: 96,
    trendScore: 8,
    sma50: 6910.2,
    sma150: 6120.4,
    sma200: 5580.1,
    high52w: 7510.0,
    low52w: 3820.0,
    candles: []
  },
  {
    ticker: 'BEL',
    name: 'Bharat Electronics',
    sector: 'Defence & Aerospace',
    close: 314.8,
    changePct: 1.12,
    status: 'FORMING',
    contractions: [16.5, 8.1, 3.2],
    pivot: 319.5,
    stopLoss: 309.2,
    distToPivot: 1.47,
    volRatio: 0.62,
    rsRating: 91,
    trendScore: 8,
    sma50: 298.4,
    sma150: 274.1,
    sma200: 252.8,
    high52w: 325.0,
    low52w: 178.5,
    candles: []
  },
  {
    ticker: 'DIXON',
    name: 'Dixon Technologies',
    sector: 'EMS & Electronics',
    close: 15890.0,
    changePct: 2.84,
    status: 'BREAKOUT',
    contractions: [21.0, 10.4, 4.1],
    pivot: 15680.0,
    stopLoss: 15035.0,
    distToPivot: -1.34,
    volRatio: 1.82,
    rsRating: 95,
    trendScore: 8,
    sma50: 14420.0,
    sma150: 12650.0,
    sma200: 11290.0,
    high52w: 16050.0,
    low52w: 7450.0,
    candles: []
  },
  {
    ticker: 'CDSL',
    name: 'Central Depository Services',
    sector: 'Capital Markets',
    close: 1642.3,
    changePct: 0.45,
    status: 'FORMING',
    contractions: [19.2, 9.8, 4.5],
    pivot: 1675.0,
    stopLoss: 1599.0,
    distToPivot: 1.95,
    volRatio: 0.54,
    rsRating: 89,
    trendScore: 8,
    sma50: 1540.6,
    sma150: 1380.2,
    sma200: 1245.0,
    high52w: 1710.0,
    low52w: 890.0,
    candles: []
  },
  {
    ticker: 'PERSISTENT',
    name: 'Persistent Systems',
    sector: 'IT Services',
    close: 5820.0,
    changePct: -0.32,
    status: 'FORMING',
    contractions: [14.8, 7.6, 2.9],
    pivot: 5890.0,
    stopLoss: 5718.0,
    distToPivot: 1.19,
    volRatio: 0.58,
    rsRating: 92,
    trendScore: 8,
    sma50: 5490.0,
    sma150: 4980.0,
    sma200: 4520.0,
    high52w: 5940.0,
    low52w: 3290.0,
    candles: []
  },
  {
    ticker: 'HAL',
    name: 'Hindustan Aeronautics',
    sector: 'Defence & Aerospace',
    close: 4685.0,
    changePct: 0.88,
    status: 'FORMING',
    contractions: [22.4, 11.2, 5.4],
    pivot: 4790.0,
    stopLoss: 4530.0,
    distToPivot: 2.19,
    volRatio: 0.71,
    rsRating: 87,
    trendScore: 7,
    sma50: 4510.0,
    sma150: 4290.0,
    sma200: 3980.0,
    high52w: 5120.0,
    low52w: 2810.0,
    candles: []
  },
  {
    ticker: 'POLYCAB',
    name: 'Polycab India',
    sector: 'Cables & Electricals',
    close: 7180.0,
    changePct: 2.15,
    status: 'BREAKOUT',
    contractions: [17.5, 8.9, 3.6],
    pivot: 7110.0,
    stopLoss: 6850.0,
    distToPivot: -0.98,
    volRatio: 1.64,
    rsRating: 90,
    trendScore: 8,
    sma50: 6790.0,
    sma150: 6320.0,
    sma200: 5890.0,
    high52w: 7320.0,
    low52w: 4480.0,
    candles: []
  },
  {
    ticker: 'KPITTECH',
    name: 'KPIT Technologies',
    sector: 'Auto Tech & ER&D',
    close: 1795.4,
    changePct: 0.18,
    status: 'FORMING',
    contractions: [20.1, 10.5, 6.2],
    pivot: 1855.0,
    stopLoss: 1740.0,
    distToPivot: 3.21,
    volRatio: 0.67,
    rsRating: 84,
    trendScore: 7,
    sma50: 1730.0,
    sma150: 1640.0,
    sma200: 1520.0,
    high52w: 1928.0,
    low52w: 1180.0,
    candles: []
  }
];

function generateSyntheticCandles(stock: StockSetup): Candle[] {
  if (stock.candles && stock.candles.length >= 20) {
    return stock.candles;
  }

  const totalBars = 70;
  const candles: Candle[] = [];
  let seed = stock.ticker.split('').reduce((acc, c) => acc + c.charCodeAt(0), 0);
  const rand = () => {
    seed = (seed * 9301 + 49297) % 233280;
    return seed / 233280;
  };

  const c1 = (stock.contractions[0] || 18) / 100;
  const c2 = (stock.contractions[1] || 9) / 100;
  const c3 = (stock.contractions[2] || 4) / 100;
  const pivot = stock.pivot;

  for (let i = 0; i < totalBars; i++) {
    let targetMid: number;
    let bandPct: number;
    let volMult: number;

    if (i < 15) {
      const progress = i / 15;
      targetMid = pivot * (0.82 + 0.15 * progress);
      bandPct = 0.025;
      volMult = 1.25;
    } else if (i < 38) {
      const phase = ((i - 15) / 23) * Math.PI * 2;
      targetMid = pivot * (1 - (c1 / 2) * (1 - Math.cos(phase)));
      bandPct = c1 * 0.22;
      volMult = 1.05 - 0.25 * ((i - 15) / 23);
    } else if (i < 56) {
      const phase = ((i - 38) / 18) * Math.PI * 2;
      targetMid = pivot * (1 - (c2 / 2) * (1 - Math.cos(phase)));
      bandPct = c2 * 0.25;
      volMult = 0.8 - 0.2 * ((i - 38) / 18);
    } else {
      const phase = ((i - 56) / 14) * Math.PI * 1.8;
      targetMid = pivot * (1 - (c3 / 2) * (1 - Math.cos(phase)));
      bandPct = c3 * 0.28;
      volMult = 0.55;
    }

    if (i === totalBars - 1) {
      targetMid = stock.close;
      volMult = stock.volRatio;
    }

    const noise = (rand() - 0.5) * bandPct * pivot;
    const open = i === 0 ? targetMid * 0.99 : candles[i - 1].close;
    const close = i === totalBars - 1 ? stock.close : Math.max(open * 0.95, targetMid + noise);
    const wickUp = Math.abs(rand() * bandPct * pivot * 0.65);
    const wickDown = Math.abs(rand() * bandPct * pivot * 0.65);
    const high = Math.min(
      i < totalBars - 1 ? pivot * 1.002 : stock.close * 1.01,
      Math.max(open, close) + wickUp
    );
    const low = Math.min(open, close) - wickDown;

    const d = new Date();
    d.setDate(d.getDate() - (totalBars - i));

    candles.push({
      date: d.toISOString().slice(0, 10),
      open: Number(open.toFixed(2)),
      high: Number(high.toFixed(2)),
      low: Number(low.toFixed(2)),
      close: Number(close.toFixed(2)),
      volume: Math.round(450000 * volMult * (0.8 + rand() * 0.4))
    });
  }

  return candles;
}

interface VcpSvgChartProps {
  stock: StockSetup;
  showEnvelopes: boolean;
  showSmas: boolean;
  showLevels: boolean;
  compact?: boolean;
}

function VcpSvgChart({
  stock,
  showEnvelopes,
  showSmas,
  showLevels,
  compact = false
}: VcpSvgChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const candles = useMemo(() => generateSyntheticCandles(stock), [stock]);

  const width = compact ? 420 : 760;
  const height = compact ? 230 : 370;
  const padLeft = 14;
  const padRight = 64;
  const padTop = 18;
  const volHeight = compact ? 42 : 68;
  const priceBottom = height - volHeight - 16;

  const allHighs = candles.map((c) => c.high);
  const allLows = candles.map((c) => c.low);
  const maxPrice = Math.max(...allHighs, stock.pivot * 1.015);
  const minPrice = Math.min(...allLows, stock.stopLoss * 0.985);
  const priceRange = Math.max(maxPrice - minPrice, 1);

  const maxVol = Math.max(...candles.map((c) => c.volume), 1);
  const plotWidth = width - padLeft - padRight;
  const stepX = plotWidth / candles.length;
  const candleWidth = Math.max(2.5, stepX * 0.62);

  const priceToY = (p: number) =>
    padTop + ((maxPrice - p) / priceRange) * (priceBottom - padTop);

  const volToY = (v: number) => height - 8 - (v / maxVol) * (volHeight - 8);

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const scaleX = width / rect.width;
    const mouseX = (e.clientX - rect.left) * scaleX - padLeft;
    const idx = Math.floor(mouseX / stepX);
    if (idx >= 0 && idx < candles.length) {
      setHoverIdx(idx);
    } else {
      setHoverIdx(null);
    }
  };

  const maFastPoints = candles
    .map((_, idx) => {
      const slice = candles.slice(Math.max(0, idx - 9), idx + 1);
      const avg = slice.reduce((a, b) => a + b.close, 0) / slice.length;
      return `${padLeft + idx * stepX + stepX / 2},${priceToY(avg)}`;
    })
    .join(' ');

  const maSlowPoints = candles
    .map((_, idx) => {
      const slice = candles.slice(Math.max(0, idx - 24), idx + 1);
      const avg = slice.reduce((a, b) => a + b.close, 0) / slice.length;
      return `${padLeft + idx * stepX + stepX / 2},${priceToY(avg)}`;
    })
    .join(' ');

  const n = candles.length;
  const envelopeZones = [
    { start: Math.floor(n * 0.2), end: Math.floor(n * 0.54), depth: stock.contractions[0] },
    { start: Math.floor(n * 0.54), end: Math.floor(n * 0.8), depth: stock.contractions[1] },
    { start: Math.floor(n * 0.8), end: n - 1, depth: stock.contractions[2] }
  ].filter((z) => z.depth !== undefined);

  const hoveredCandle = hoverIdx !== null ? candles[hoverIdx] : candles[candles.length - 1];

  return (
    <div className="relative select-none">
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 text-xs border-b border-slate-800/80 bg-slate-950/60 font-mono">
        <div className="flex items-center gap-3 text-slate-300">
          <span className="text-slate-500">{hoveredCandle.date}</span>
          <span>
            O <b className="text-slate-100">{hoveredCandle.open}</b>
          </span>
          <span>
            H <b className="text-emerald-400">{hoveredCandle.high}</b>
          </span>
          <span>
            L <b className="text-rose-400">{hoveredCandle.low}</b>
          </span>
          <span>
            C <b className="text-slate-100">{hoveredCandle.close}</b>
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-slate-400">Vol: {(hoveredCandle.volume / 1000).toFixed(0)}K</span>
          {stock.contractions.map((c, i) => (
            <span
              key={i}
              className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 text-[11px]"
            >
              T{i + 1}: -{c}%
            </span>
          ))}
        </div>
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto block cursor-crosshair bg-[#090d16]"
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoverIdx(null)}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((t, idx) => {
          const p = minPrice + t * priceRange;
          const y = priceToY(p);
          return (
            <g key={idx}>
              <line
                x1={padLeft}
                y1={y}
                x2={width - padRight}
                y2={y}
                stroke="#1e293b"
                strokeWidth="0.7"
                strokeDasharray="3 3"
              />
              <text
                x={width - padRight + 6}
                y={y + 3}
                fill="#64748b"
                fontSize="10"
                fontFamily="monospace"
              >
                {p.toFixed(0)}
              </text>
            </g>
          );
        })}

        {showEnvelopes &&
          envelopeZones.map((zone, idx) => {
            const slice = candles.slice(zone.start, zone.end + 1);
            if (!slice.length) return null;
            const zHigh = Math.max(...slice.map((c) => c.high));
            const zLow = Math.min(...slice.map((c) => c.low));
            const x1 = padLeft + zone.start * stepX + stepX / 2;
            const x2 = padLeft + zone.end * stepX + stepX / 2;
            const yTop = priceToY(zHigh);
            const yBot = priceToY(zLow);
            const midX = (x1 + x2) / 2;
            const midY = (yTop + yBot) / 2;

            return (
              <g key={idx}>
                <polygon
                  points={`${x1},${yTop} ${x2},${yTop} ${x2},${yBot} ${x1},${yBot}`}
                  fill="rgba(99, 102, 241, 0.08)"
                  stroke="rgba(129, 140, 248, 0.35)"
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />
                {!compact && (
                  <text
                    x={midX}
                    y={midY}
                    textAnchor="middle"
                    fill="#a5b4fc"
                    fontSize="10"
                    fontWeight="bold"
                    fontFamily="monospace"
                  >
                    -{zone.depth}%
                  </text>
                )}
              </g>
            );
          })}

        {showSmas && (
          <>
            <polyline
              fill="none"
              stroke="#38bdf8"
              strokeWidth="1.3"
              points={maFastPoints}
              opacity="0.85"
            />
            <polyline
              fill="none"
              stroke="#f59e0b"
              strokeWidth="1.3"
              points={maSlowPoints}
              opacity="0.85"
            />
          </>
        )}

        {showLevels && (
          <>
            <line
              x1={padLeft}
              y1={priceToY(stock.pivot)}
              x2={width - padRight}
              y2={priceToY(stock.pivot)}
              stroke="#10b981"
              strokeWidth="1.4"
              strokeDasharray="5 3"
            />
            <rect
              x={width - padRight + 2}
              y={priceToY(stock.pivot) - 8}
              width={58}
              height={16}
              rx={3}
              fill="#059669"
            />
            <text
              x={width - padRight + 6}
              y={priceToY(stock.pivot) + 3}
              fill="#ffffff"
              fontSize="9.5"
              fontFamily="monospace"
              fontWeight="bold"
            >
              P:{stock.pivot.toFixed(0)}
            </text>

            <line
              x1={padLeft}
              y1={priceToY(stock.stopLoss)}
              x2={width - padRight}
              y2={priceToY(stock.stopLoss)}
              stroke="#f43f5e"
              strokeWidth="1.2"
              strokeDasharray="4 3"
            />
            <rect
              x={width - padRight + 2}
              y={priceToY(stock.stopLoss) - 8}
              width={58}
              height={16}
              rx={3}
              fill="#e11d48"
            />
            <text
              x={width - padRight + 6}
              y={priceToY(stock.stopLoss) + 3}
              fill="#ffffff"
              fontSize="9.5"
              fontFamily="monospace"
              fontWeight="bold"
            >
              SL:{stock.stopLoss.toFixed(0)}
            </text>
          </>
        )}

        {candles.map((c, idx) => {
          const xCenter = padLeft + idx * stepX + stepX / 2;
          const isUp = c.close >= c.open;
          const color = isUp ? '#10b981' : '#f43f5e';
          const yOpen = priceToY(c.open);
          const yClose = priceToY(c.close);
          const bodyTop = Math.min(yOpen, yClose);
          const bodyHeight = Math.max(1.5, Math.abs(yClose - yOpen));
          const vTop = volToY(c.volume);

          return (
            <g key={idx}>
              <line
                x1={xCenter}
                y1={priceToY(c.high)}
                x2={xCenter}
                y2={priceToY(c.low)}
                stroke={color}
                strokeWidth="1.1"
              />
              <rect
                x={xCenter - candleWidth / 2}
                y={bodyTop}
                width={candleWidth}
                height={bodyHeight}
                fill={color}
              />
              <rect
                x={xCenter - candleWidth / 2}
                y={vTop}
                width={candleWidth}
                height={Math.max(1, height - 8 - vTop)}
                fill={isUp ? 'rgba(16, 185, 129, 0.35)' : 'rgba(244, 63, 94, 0.35)'}
              />
            </g>
          );
        })}

        {hoverIdx !== null && (
          <line
            x1={padLeft + hoverIdx * stepX + stepX / 2}
            y1={padTop}
            x2={padLeft + hoverIdx * stepX + stepX / 2}
            y2={height - 8}
            stroke="#94a3b8"
            strokeWidth="0.8"
            strokeDasharray="2 2"
          />
        )}
      </svg>
    </div>
  );
}

export default function App() {
  
  const [stocks, setStocks] = useState<StockSetup[]>(DEMO_STOCKS);
  const [dataSourceLabel, setDataSourceLabel] = useState<string>('Simulated Demo');
  const [lastUpdated, setLastUpdated] = useState<string>('Sample Snapshot');

  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [maxDepthFilter, setMaxDepthFilter] = useState<number>(10);
  const [sectorFilter, setSectorFilter] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [watchlist, setWatchlist] = useState<string[]>(['BEL', 'TRENT']);
  const [viewMode, setViewMode] = useState<'SPLIT' | 'GRID'>('SPLIT');
  const [selectedTicker, setSelectedTicker] = useState<string>(DEMO_STOCKS[0].ticker);

  const [showEnvelopes, setShowEnvelopes] = useState<boolean>(true);
  const [showSmas, setShowSmas] = useState<boolean>(true);
  const [showLevels, setShowLevels] = useState<boolean>(true);

  const [capital, setCapital] = useState<number>(500000);
  const [riskPct, setRiskPct] = useState<number>(1.0);

  const [isDataModalOpen, setIsDataModalOpen] = useState<boolean>(false);
  const [apiUrl, setApiUrl] = useState<string>(FEED_URL);
  const [isLoadingApi, setIsLoadingApi] = useState<boolean>(false);
  const [dataError, setDataError] = useState<string>('');
  const [styleFilter, setStyleFilter] = useState<'ALL' | 'INTRADAY' | 'POSITIONAL'>('ALL');

  const sectors = useMemo(() => {
    const s = new Set(stocks.map((st) => st.sector));
    return ['ALL', ...Array.from(s)];
  }, [stocks]);

const filteredStocks = useMemo(() => {
    return stocks
      .filter((st) => {
        if (statusFilter === 'BREAKOUT' && st.status !== 'BREAKOUT') return false;
        if (statusFilter === 'FORMING' && st.status !== 'FORMING') return false;
        if (statusFilter === 'WATCHLIST' && !watchlist.includes(st.ticker)) return false;
        if (styleFilter !== 'ALL' && st.tradeStyle !== styleFilter) return false;

        const finalDepth = st.contractions[st.contractions.length - 1] || 0;
        if (finalDepth > maxDepthFilter) return false;
        if (sectorFilter !== 'ALL' && st.sector !== sectorFilter) return false;

        if (searchQuery.trim() !== '') {
          const q = searchQuery.toLowerCase();
          if (
            !st.ticker.toLowerCase().includes(q) &&
            !st.name.toLowerCase().includes(q) &&
            !st.sector.toLowerCase().includes(q)
          ) {
            return false;
          }
        }
        return true;
      })
      .sort((a, b) => {
        if (a.status === 'BREAKOUT' && b.status !== 'BREAKOUT') return -1;
        if (a.status !== 'BREAKOUT' && b.status === 'BREAKOUT') return 1;
        return (b.setupScore ?? 0) - (a.setupScore ?? 0);
      });
  }, [stocks, styleFilter, statusFilter, maxDepthFilter, sectorFilter, searchQuery, watchlist]);
  
  const activeStock = useMemo(() => {
    return (
      filteredStocks.find((s) => s.ticker === selectedTicker) ||
      filteredStocks[0] ||
      stocks[0]
    );
  }, [filteredStocks, selectedTicker, stocks]);

  const toggleWatchlist = (ticker: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setWatchlist((prev) =>
      prev.includes(ticker) ? prev.filter((t) => t !== ticker) : [...prev, ticker]
    );
  };

const riskMetrics = useMemo(() => {
    if (!activeStock) return null;
    const entry = activeStock.status === 'BREAKOUT' ? activeStock.close : activeStock.pivot;
    const stop = activeStock.stopLoss;
    const isShort = activeStock.side === 'SHORT';
    const isIntraday = activeStock.tradeStyle === 'INTRADAY';
    const riskPerShare = Math.max(0.05, Math.abs(entry - stop));
    const target2R = isShort
      ? entry - 2 * riskPerShare
      : entry + 2 * riskPerShare;
    const target3R = isShort
      ? entry - 3 * riskPerShare
      : entry + 3 * riskPerShare;
    const maxRupeeRisk = (capital * riskPct) / 100;
    const shares = Math.floor(maxRupeeRisk / riskPerShare);
    const positionValue = shares * entry;
    const marginRequired = isIntraday ? positionValue / 5 : positionValue;
    const allocPct = ((marginRequired / capital) * 100).toFixed(1);

    return {
      entry,
      stop,
      isShort,
      isIntraday,
      riskPerShare,
      maxRupeeRisk,
      shares,
      positionValue,
      marginRequired,
      allocPct,
      target2R,
      target3R
    };
  }, [activeStock, capital, riskPct]);
  {riskMetrics.isShort ? 'Short Trigger' : 'Buy Trigger'}
  
  const checklistData = useMemo(() => {
    if (!activeStock) return null;
    const isShort = activeStock.side === 'SHORT';
    const isIntraday = activeStock.tradeStyle === 'INTRADAY';
    const lastContraction = activeStock.contractions?.[activeStock.contractions.length - 1] ?? 99;

    if (isIntraday && isShort) {
      const items = [
        { label: 'Weak Trend (Price < 50-SMA / VWAP)', passed: activeStock.close <= activeStock.sma50 },
        { label: 'Downtrend Structure (50 < 200 SMA)', passed: activeStock.sma50 < activeStock.sma200 || activeStock.close < activeStock.sma200 },
        { label: 'Tight ORB / Inside Coil (≤ 3.5%)', passed: lastContraction <= 3.5 },
        { label: 'Intraday Volatility (ATR ≥ 1.8%)', passed: (activeStock.atrPct ?? 0) >= 1.8 },
        { label: 'Near / Below Breakdown Trigger', passed: activeStock.distToPivot <= 1.0 },
        { label: 'RVOL / Breakdown Volume Confirmation', passed: activeStock.volRatio >= 1.2 || activeStock.status === 'BREAKOUT' },
      ];
      return {
        title: 'INTRADAY SHORT CHECKLIST',
        accentClass: 'text-rose-400',
        items,
        passedCount: items.filter((i) => i.passed).length,
      };
    }

    if (isIntraday && !isShort) {
      const items = [
        { label: 'Bullish Trend (Price ≥ 50-SMA / VWAP)', passed: activeStock.close >= activeStock.sma50 },
        { label: 'Stage 2 Alignment (50 > 150 > 200 SMA)', passed: activeStock.sma50 > activeStock.sma150 && activeStock.sma150 > activeStock.sma200 },
        { label: 'Tight ORB / Inside Coil (≤ 3.5%)', passed: lastContraction <= 3.5 },
        { label: 'Intraday Volatility (ATR ≥ 1.8%)', passed: (activeStock.atrPct ?? 0) >= 1.8 },
        { label: 'Near / Above Breakout Trigger', passed: activeStock.distToPivot <= 1.0 },
        { label: 'RVOL / Breakout Volume Confirmation', passed: activeStock.volRatio >= 1.2 || activeStock.status === 'BREAKOUT' },
      ];
      return {
        title: 'INTRADAY LONG CHECKLIST',
        accentClass: 'text-emerald-400',
        items,
        passedCount: items.filter((i) => i.passed).length,
      };
    }

    const c = activeStock.contractions || [];
    const progressive = c.length >= 2 && c[c.length - 2] > c[c.length - 1];
    const items = [
      { label: 'Price > 50-Day SMA', passed: activeStock.close > activeStock.sma50 },
      { label: '50 SMA > 150 SMA > 200 SMA', passed: activeStock.sma50 > activeStock.sma150 && activeStock.sma150 > activeStock.sma200 },
      { label: 'Price ≥ 25% above 52W Low', passed: activeStock.close >= activeStock.low52w * 1.25 },
      { label: 'Price within 25% of 52W High', passed: activeStock.close >= activeStock.high52w * 0.75 },
      { label: 'Progressive Contractions (T1 > T2 > T3)', passed: progressive },
      { label: 'Tight Final Contraction (≤ 8%)', passed: lastContraction <= 8.0 },
      { label: 'RS Rating ≥ 85', passed: activeStock.rsRating >= 85 },
      { label: 'Volume Dry-Up (< 0.85x Avg)', passed: activeStock.volRatio < 0.85 || activeStock.status === 'BREAKOUT' },
    ];
    return {
      title: 'STAGE 2 VCP CHECKLIST',
      accentClass: 'text-indigo-400',
      items,
      passedCount: items.filter((i) => i.passed).length,
    };
  }, [activeStock]);

const handleFetchLiveApi = async () => {
  setIsLoadingApi(true);
  setDataError('');
  try {
    // Cache-busting query (?t=...) ensures Chrome always loads the latest daily scan
    const res = await fetch(`${FEED_URL}?t=${Date.now()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status} — check that the repo is Public`);
    const payload = await res.json();
    const incoming: StockSetup[] = Array.isArray(payload) ? payload : payload.data;

    if (!Array.isArray(incoming) || incoming.length === 0) {
      throw new Error('Scan completed, but 0 Nifty 500 stocks passed all VCP filters today.');
    }

    setStocks(incoming);
    setSelectedTicker(incoming[0].ticker);
    setDataSourceLabel('Nifty 500 Live Feed');
    setLastUpdated(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));
    setIsDataModalOpen(false);
  } catch (err: any) {
    setDataError(err?.message || 'Could not load GitHub VCP feed');
  } finally {
    setIsLoadingApi(false);
  }
};

  
  useEffect(() => {
    handleFetchLiveApi();
  }, []);
     

  const handleJsonUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setDataError('');
    const reader = new FileReader();
    reader.onload = (evt) => {
      try {
        const parsed = JSON.parse(String(evt.target?.result || '{}'));
        const incoming = Array.isArray(parsed) ? parsed : parsed.data;
        if (!Array.isArray(incoming) || incoming.length === 0) {
          throw new Error('JSON file must contain an array of stock objects or { "data": [...] }.');
        }
        setStocks(incoming);
        setSelectedTicker(incoming[0].ticker);
        setDataSourceLabel(`JSON (${file.name})`);
        setLastUpdated(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));
        setIsDataModalOpen(false);
      } catch (err: any) {
        setDataError(`Invalid JSON format: ${err?.message || 'Parse error'}`);
      }
    };
    reader.readAsText(file);
  };

  const handleExportCsv = () => {
    const headers = [
      'Ticker',
      'Name',
      'Sector',
      'Status',
      'Close',
      'Pivot',
      'StopLoss',
      'DistToPivot%',
      'Contractions',
      'VolRatio',
      'RS'
    ];
    const rows = filteredStocks.map((s) => [
      s.ticker,
      `"${s.name}"`,
      `"${s.sector}"`,
      s.status,
      s.close,
      s.pivot,
      s.stopLoss,
      s.distToPivot,
      `"${s.contractions.join(' -> ')}%"`,
      s.volRatio,
      s.rsRating
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `vcp_nse_scan_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
  };

  const handleDownloadTemplate = () => {
    const blob = new Blob([JSON.stringify({ data: DEMO_STOCKS.slice(0, 2) }, null, 2)], {
      type: 'application/json'
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'vcp_scan_template.json';
    a.click();
  };

  return (
    <div className="min-h-screen bg-[#060911] text-slate-100 font-sans selection:bg-indigo-500/30">
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-[#090d16]/95 backdrop-blur px-4 py-3">
        <div className="max-w-[1600px] mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-indigo-500 to-emerald-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Activity className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="font-bold text-base tracking-tight text-white">
                  VCP PULSE <span className="text-indigo-400 font-mono text-xs">// NSE</span>
                </h1>
                <span
                  className={`px-2 py-0.5 text-[11px] font-mono rounded-full border ${
                    dataSourceLabel === 'Simulated Demo'
                      ? 'bg-amber-500/10 text-amber-300 border-amber-500/30'
                      : 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                  }`}
                >
                  {dataSourceLabel}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Minervini Volatility Contraction Scanner • Updated: {lastUpdated}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setIsDataModalOpen(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition shadow-sm"
            >
              <Database className="w-3.5 h-3.5" />
              Load Live Data
            </button>

            <div className="flex items-center rounded-lg bg-slate-900 p-0.5 border border-slate-800">
              <button
                onClick={() => setViewMode('SPLIT')}
                className={`flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-medium transition ${
                  viewMode === 'SPLIT'
                    ? 'bg-slate-800 text-white shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Columns className="w-3.5 h-3.5" />
                Split
              </button>
              <button
                onClick={() => setViewMode('GRID')}
                className={`flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-medium transition ${
                  viewMode === 'GRID'
                    ? 'bg-slate-800 text-white shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <LayoutGrid className="w-3.5 h-3.5" />
                Grid
              </button>
            </div>

            <button
              onClick={handleExportCsv}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 text-xs transition"
            >
              <Download className="w-3.5 h-3.5" />
              CSV
            </button>
          </div>
        </div>
      </header>
      <div className="flex gap-1.5 mb-2">
        {(['ALL', 'INTRADAY', 'POSITIONAL'] as const).map((mode) => (
          <button
            key={mode}
            onClick={() => setStyleFilter(mode)}
            className={`px-3 py-1 rounded-lg text-xs font-semibold ${
              styleFilter === mode
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                : 'bg-slate-900 text-slate-400 border border-slate-800'
            }`}
          >
            {mode === 'ALL' ? 'All Horizons' : mode === 'INTRADAY' ? '⚡ Intraday' : '📈 Positional / Swing'}
          </button>
        ))}
      </div>
      <div className="border-b border-slate-800/80 bg-[#0b101b] px-4 py-2.5">
        <div className="max-w-[1600px] mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              { id: 'ALL', label: `All Setups (${stocks.length})` },
              {
                id: 'BREAKOUT',
                label: `Breakout (${stocks.filter((s) => s.status === 'BREAKOUT').length})`
              },
              {
                id: 'FORMING',
                label: `Forming (${stocks.filter((s) => s.status === 'FORMING').length})`
              },
              { id: 'WATCHLIST', label: `Watchlist ★ (${watchlist.length})` }
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setStatusFilter(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                  statusFilter === tab.id
                    ? 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/40'
                    : 'bg-slate-900/80 text-slate-400 border border-slate-800 hover:text-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search NSE symbol..."
                className="pl-8 pr-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 w-44"
              />
            </div>

            <select
              value={maxDepthFilter}
              onChange={(e) => setMaxDepthFilter(Number(e.target.value))}
              className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-300 focus:outline-none"
            >
              <option value={10}>Final Tightness ≤ 10%</option>
              <option value={7}>Final Tightness ≤ 7%</option>
              <option value={5}>Ultra-Tight ≤ 5%</option>
            </select>

            <select
              value={sectorFilter}
              onChange={(e) => setSectorFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-300 focus:outline-none"
            >
              {sectors.map((sec) => (
                <option key={sec} value={sec}>
                  {sec === 'ALL' ? 'All Sectors' : sec}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      <main className="max-w-[1600px] mx-auto p-4">
        {filteredStocks.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-12 text-center">
            <p className="text-slate-400 text-sm">No NSE setups match your active filters.</p>
            <button
              onClick={() => {
                setStatusFilter('ALL');
                setMaxDepthFilter(10);
                setSectorFilter('ALL');
                setSearchQuery('');
              }}
              className="mt-3 px-4 py-1.5 rounded-lg bg-indigo-600 text-xs font-medium text-white"
            >
              Reset Filters
            </button>
          </div>
        ) : viewMode === 'GRID' ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {filteredStocks.map((stock) => (
              <div
                key={stock.ticker}
                onClick={() => {
                  setSelectedTicker(stock.ticker);
                  setViewMode('SPLIT');
                }}
                className="rounded-xl border border-slate-800 bg-[#0b101b] overflow-hidden hover:border-indigo-500/50 transition cursor-pointer"
              >
                <div className="p-3 border-b border-slate-800/80 flex items-center justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm text-white">{stock.ticker}</span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold ${
                          stock.status === 'BREAKOUT'
                            ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                            : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                        }`}
                      >
                        {stock.status}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-400">{stock.sector}</p>
                  </div>
                  <div className="text-right font-mono">
                    <div className="text-sm font-bold text-white">₹{stock.close}</div>
                    <div className="text-[11px] text-emerald-400">Pivot: ₹{stock.pivot}</div>
                  </div>
                </div>
                <VcpSvgChart
                  stock={stock}
                  showEnvelopes={showEnvelopes}
                  showSmas={showSmas}
                  showLevels={showLevels}
                  compact
                />
              </div>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-5 rounded-xl border border-slate-800 bg-[#0b101b] overflow-hidden flex flex-col">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-slate-800 text-[11px] font-mono uppercase text-slate-400 bg-slate-950/60">
                      <th className="py-2.5 px-3">Symbol</th>
                      <th className="py-2.5 px-2">Stage</th>
                      <th className="py-2.5 px-2 text-right">LTP / Pivot</th>
                      <th className="py-2.5 px-2">Contractions</th>
                      <th className="py-2.5 px-3 text-right">Vol</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-xs">
                    {filteredStocks.map((st) => {
                      const isSelected = activeStock?.ticker === st.ticker;
                      const isStarred = watchlist.includes(st.ticker);
                      return (
                        <tr
                          key={st.ticker}
                          onClick={() => setSelectedTicker(st.ticker)}
                          className={`cursor-pointer transition ${
                            isSelected ? 'bg-indigo-500/15' : 'hover:bg-slate-900/80'
                          }`}
                        >
                          <td className="py-2.5 px-3">
                            <div className="flex items-center gap-2">
                              <button
                                onClick={(e) => toggleWatchlist(st.ticker, e)}
                                className="text-slate-500 hover:text-amber-400"
                              >
                                <Star
                                  className={`w-3.5 h-3.5 ${
                                    isStarred ? 'fill-amber-400 text-amber-400' : ''
                                  }`}
                                />
                              </button>
                              <div>
                                <div className="font-bold text-slate-100 flex items-center">
                                  <span>{st.ticker}</span>
                                  <span
                                    className={`ml-1.5 px-1.5 py-0.5 text-[9px] font-bold rounded ${
                                    st.side === 'SHORT'
                                    ? 'bg-rose-500/20 text-rose-400 border border-rose-500/30'
                                    : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                                    }`}
                                  >
                                    {st.side === 'SHORT' ? 'SHORT' : 'LONG'}
                                  </span>
                              </div>
                              <div className="text-[10px] text-slate-500 truncate max-w-[110px]">
                                {st.sector}
                              </div>
                              </div>
                            </div>
                          </td>
                          <td className="py-2.5 px-2">
                            <span
                              className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold ${
                                st.status === 'BREAKOUT'
                                  ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                                  : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                              }`}
                            >
                              {st.status}
                            </span>
                          </td>
                          <td className="py-2.5 px-2 text-right font-mono">
                            <div className="text-slate-100 font-semibold">₹{st.close}</div>
                            <div className="text-[10px] text-slate-400">
                              P: ₹{st.pivot} ({st.distToPivot > 0 ? `-${st.distToPivot}%` : 'Above'})
                            </div>
                          </td>
                          <td className="py-2.5 px-2 font-mono text-[11px] text-indigo-300">
                            {st.contractions.map((d) => `${d}%`).join('→')}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono">
                            <span
                              className={
                                st.volRatio >= 1.4
                                  ? 'text-emerald-400 font-bold'
                                  : st.volRatio <= 0.75
                                  ? 'text-sky-400'
                                  : 'text-slate-300'
                              }
                            >
                              {st.volRatio}x
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {activeStock && (
              <div className="lg:col-span-7 space-y-4">
                <div className="rounded-xl border border-slate-800 bg-[#0b101b] overflow-hidden">
                  <div className="p-3.5 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2.5">
                        <h2 className="text-lg font-bold text-white">{activeStock.ticker}</h2>
                        <span className="text-xs text-slate-400">{activeStock.name}</span>
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-[11px] font-mono text-indigo-300">
                          RS {activeStock.rsRating}
                        </span>
                        {activeStock.histWinRate !== undefined && (
                          <span className="px-2 py-0.5 text-[10px] font-bold rounded bg-cyan-500/15 text-cyan-400 border border-cyan-500/30">
                            Winnable: {activeStock.histWinRate}%
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 text-[11px]">
                      <button
                        onClick={() => setShowEnvelopes(!showEnvelopes)}
                        className={`px-2 py-1 rounded border transition ${
                          showEnvelopes
                            ? 'bg-indigo-500/20 border-indigo-500/40 text-indigo-300'
                            : 'bg-slate-900 border-slate-800 text-slate-500'
                        }`}
                      >
                        VCP Envelopes
                      </button>
                      <button
                        onClick={() => setShowSmas(!showSmas)}
                        className={`px-2 py-1 rounded border transition ${
                          showSmas
                            ? 'bg-sky-500/20 border-sky-500/40 text-sky-300'
                            : 'bg-slate-900 border-slate-800 text-slate-500'
                        }`}
                      >
                        MAs
                      </button>
                      <button
                        onClick={() => setShowLevels(!showLevels)}
                        className={`px-2 py-1 rounded border transition ${
                          showLevels
                            ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                            : 'bg-slate-900 border-slate-800 text-slate-500'
                        }`}
                      >
                        Pivot / SL
                      </button>
                    </div>
                  </div>

                  <VcpSvgChart
                    stock={activeStock}
                    showEnvelopes={showEnvelopes}
                    showSmas={showSmas}
                    showLevels={showLevels}
                  />
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {riskMetrics && (
                    <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 mt-4">
                      <div className="flex items-center justify-between mb-3">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            Position Risk Planner
                          </span>
                          <span
                            className={`px-2 py-0.5 text-[10px] font-bold rounded ${
                            riskMetrics.isShort
                            ? 'bg-rose-500/20 text-rose-400 border border-rose-500/30'
                            : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                            }`}
                          >
                            {riskMetrics.isShort ? 'SHORT SELL (MIS)' : riskMetrics.isIntraday ? 'INTRADAY LONG' : 'SWING CNC'}
                          </span>
                      </div>
                        <span className="text-[11px] text-slate-400">
                          Risk/Sh: ₹{riskMetrics.riskPerShare.toFixed(2)}
                        </span>
                      </div>

                      {/* Entry, Stop-Loss, Quantity & Margin Grid */}
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                        <div className="bg-slate-950/70 border border-slate-800/80 rounded-lg p-2.5">
                          <div className="text-[10px] text-slate-400">
                            {riskMetrics.isShort ? 'Short Trigger (Sell)' : 'Buy Trigger (Entry)'}
                          </div>
                          <div
                            className={`text-sm font-bold mt-0.5 ${
                            riskMetrics.isShort ? 'text-rose-400' : 'text-emerald-400'
                            }`}
                          >
                            ₹{riskMetrics.entry.toFixed(2)}
                          </div>
                      </div>

                      <div className="bg-slate-950/70 border border-slate-800/80 rounded-lg p-2.5">
                        <div className="text-[10px] text-slate-400">
                          {riskMetrics.isShort ? 'Cover Stop-Loss (SL)' : 'Hard Stop-Loss (SL)'}
                        </div>
                          <div className="text-sm font-bold text-amber-400 mt-0.5">
                            ₹{riskMetrics.stop.toFixed(2)}
                          </div>
                        </div>

                      <div className="bg-slate-950/70 border border-slate-800/80 rounded-lg p-2.5">
                        <div className="text-[10px] text-slate-400">
                          {riskMetrics.isShort ? 'Short Qty (Shares)' : 'Buy Qty (Shares)'}
                        </div>
                          <div className="text-sm font-bold text-slate-100 mt-0.5">
                            {riskMetrics.shares} <span className="text-[10px] font-normal text-slate-400">sh</span>
                          </div>
                        </div>

                        <div className="bg-slate-950/70 border border-slate-800/80 rounded-lg p-2.5">
                          <div className="text-[10px] text-slate-400">
                            {riskMetrics.isIntraday ? '5x Margin Needed' : 'CNC Capital Needed'}
                          </div>
                          <div className="text-sm font-bold text-indigo-400 mt-0.5">
                            ₹{Math.round(riskMetrics.marginRequired).toLocaleString('en-IN')}{' '}
                            <span className="text-[10px] font-normal text-slate-400">({riskMetrics.allocPct}%)</span>
                          </div>
                        </div>
                    </div>

                    {/* Downside / Upside Targets */}
                    <div className="grid grid-cols-2 gap-2.5 mt-2.5 text-xs">
                      <div className="bg-slate-950/50 border border-slate-800/60 rounded-lg px-3 py-2 flex justify-between items-center">
                        <span className="text-[11px] text-slate-400">
                          {riskMetrics.isShort ? '2R Cover Target' : '2R Profit Target'}
                        </span>
                        <span className="font-bold text-cyan-400">₹{riskMetrics.target2R.toFixed(2)}</span>
                      </div>
                    <div className="bg-slate-950/50 border border-slate-800/60 rounded-lg px-3 py-2 flex justify-between items-center">
                      <span className="text-[11px] text-slate-400">
                        {riskMetrics.isShort ? '3R Cover Target' : '3R Profit Target'}
                      </span>
                      <span className="font-bold text-cyan-400">₹{riskMetrics.target3R.toFixed(2)}</span>
                    </div>
                  </div>
                </div>
              )}

                  {checklistData && (
                    <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 mt-4">
                      <div className="flex items-center justify-between mb-3">
                        <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
                          {checklistData.title}
                        </span>
                        <span className={`text-xs font-bold ${checklistData.accentClass}`}>
                          {checklistData.passedCount}/{checklistData.items.length} Passed
                        </span>
                      </div>

                      <div className="space-y-2 text-xs">
                        {checklistData.items.map((item, idx) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between py-1 border-b border-slate-800/50 last:border-none"
                        >
                          <span className="text-slate-300">{item.label}</span>
                          {item.passed ? (
                          <span className="text-emerald-400 font-bold">✓</span>
                          ) : (
                          <span className="text-rose-400 font-bold">✕</span>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </main>

      {isDataModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-[#0d1320] p-5 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <Database className="w-4 h-4 text-indigo-400" />
                <h2 className="font-bold text-sm text-white">Connect Live NSE Data</h2>
              </div>
              <button
                onClick={() => setIsDataModalOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-4 mt-4 text-xs">
              <div className="p-3.5 rounded-xl bg-slate-900/90 border border-slate-800">
                <label className="block font-semibold text-slate-200 mb-1.5">
                  1. Fetch from Python FastAPI Scanner
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={apiUrl}
                    onChange={(e) => setApiUrl(e.target.value)}
                    className="flex-1 px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono text-slate-200 focus:outline-none focus:border-indigo-500"
                  />
                  <button
                    onClick={handleFetchLiveApi}
                    disabled={isLoadingApi}
                    className="px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-medium flex items-center gap-1.5"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isLoadingApi ? 'animate-spin' : ''}`} />
                    Fetch
                  </button>
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-slate-900/90 border border-slate-800">
                <div className="flex items-center justify-between mb-2">
                  <span className="font-semibold text-slate-200">
                    2. Upload Scan JSON File (Ideal for Mobile)
                  </span>
                  <button
                    onClick={handleDownloadTemplate}
                    className="text-indigo-400 hover:underline flex items-center gap-1"
                  >
                    <FileJson className="w-3.5 h-3.5" />
                    Sample JSON
                  </button>
                </div>
                <label className="flex items-center justify-center gap-2 w-full py-3 rounded-lg border border-dashed border-slate-700 hover:border-indigo-500 bg-slate-950/60 cursor-pointer text-slate-300 transition">
                  <Upload className="w-4 h-4 text-indigo-400" />
                  <span>Tap to select .json scan output</span>
                  <input
                    type="file"
                    accept=".json,application/json"
                    onChange={handleJsonUpload}
                    className="hidden"
                  />
                </label>
              </div>

              {dataError && (
                <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{dataError}</span>
                </div>
              )}

              <div className="flex items-center justify-between pt-2">
                <button
                  onClick={() => {
                    setStocks(DEMO_STOCKS);
                    setDataSourceLabel('Simulated Demo');
                    setLastUpdated('Sample Snapshot');
                    setIsDataModalOpen(false);
                  }}
                  className="text-slate-400 hover:text-slate-200 underline"
                >
                  Reset to Demo Data
                </button>
                <button
                  onClick={() => setIsDataModalOpen(false)}
                  className="px-4 py-1.5 rounded-lg bg-slate-800 text-slate-200"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
