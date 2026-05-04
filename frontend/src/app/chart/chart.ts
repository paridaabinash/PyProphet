import { Component, ElementRef, ViewChild, AfterViewInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { createChart, IChartApi, ISeriesApi, LineStyle, LineWidth, CrosshairMode, ColorType, IPriceLine } from 'lightweight-charts';
import { Subscription } from 'rxjs';
import { SignalStore, LiveTrade } from '../core/stores/signal.store';
import { ApiClient } from '../core/http/api-client';

@Component({
  selector: 'app-chart',
  template: `
    <div class="panel-header">
      <div class="header-left">
        <span class="pair">BTC/USDT</span>
        <span class="interval-tag">{{ selectedInterval }}</span>
        <span class="status-dot" [class.active]="wsConnected" title="Binance Stream"></span>
      </div>
      <div class="interval-filters">
        <button [class.active]="selectedInterval === '1m'" (click)="onIntervalChange('1m')">1m</button>
        <button [class.active]="selectedInterval === '1h'" (click)="onIntervalChange('1h')">1h</button>
        <button [class.active]="selectedInterval === '4h'" (click)="onIntervalChange('4h')">4h</button>
        <button [class.active]="selectedInterval === '1d'" (click)="onIntervalChange('1d')">1d</button>
      </div>
    </div>
    <div #chartContainer class="chart-container"></div>
  `,
  styleUrl: './chart.css',
  standalone: true,
  imports: [CommonModule]
})
export class Chart implements AfterViewInit, OnDestroy {
  @ViewChild('chartContainer') chartContainer!: ElementRef;

  private chart!: IChartApi;
  private candleSeries!: ISeriesApi<'Candlestick'>;
  private volumeSeries!: ISeriesApi<'Histogram'>;

  // Per-trade chart price lines, keyed by trade id.
  // Stored as a structured ref so SL can be repositioned in-place when the
  // backend ratchets a trailing stop, instead of being torn down + rebuilt.
  private tradeLines = new Map<number, TradeLineRefs>();

  private liveTradesSub?: Subscription;

  private binanceWs!: WebSocket;
  public wsConnected = false;
  public selectedInterval: string = '1m';

  private resizeObserver!: ResizeObserver;

  // Shift chart timestamps so the x-axis shows IST (UTC+5:30) instead of UTC.
  // lightweight-charts renders supplied unix-seconds verbatim as UTC, so we
  // add the offset on ingestion rather than reformatting every label.
  private static readonly IST_OFFSET_S = 5 * 3600 + 30 * 60;

  constructor(
    private signals: SignalStore,
    private api: ApiClient,
    private cdr: ChangeDetectorRef,
  ) { }

  // ─── Lifecycle ──────────────────────────────────────────────────
  ngAfterViewInit() {
    this.initChart();
    this.fetchHistoricalData().then(() => this.connectBinanceWs());

    this.liveTradesSub = this.signals.liveTrades$.subscribe((trades) => {
      this.syncTradeLines(trades);
    });
  }

  ngOnDestroy() {
    if (this.binanceWs) this.binanceWs.close();
    if (this.resizeObserver) this.resizeObserver.disconnect();
    if (this.liveTradesSub) this.liveTradesSub.unsubscribe();
    if (this.chart) this.chart.remove();
  }

  // ─── Interval switch ────────────────────────────────────────────
  onIntervalChange(interval: string) {
    if (this.selectedInterval === interval) return;
    this.selectedInterval = interval;
    this.candleSeries.setData([]);
    this.volumeSeries.setData([]);
    if (this.binanceWs) this.binanceWs.close();
    this.fetchHistoricalData().then(() => this.connectBinanceWs());
  }

  // ─── Chart setup ────────────────────────────────────────────────
  private initChart() {
    this.chart = createChart(this.chartContainer.nativeElement, {
      width: this.chartContainer.nativeElement.clientWidth,
      height: this.chartContainer.nativeElement.clientHeight,
      layout: {
        background: { type: ColorType.Solid, color: '#0a0e17' },
        textColor: '#94a3b8',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: '#1e293b' },
        horzLines: { color: '#1e293b' },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: '#334155', style: 3, labelBackgroundColor: '#1e293b' },
        horzLine: { color: '#334155', style: 3, labelBackgroundColor: '#1e293b' },
      },
      rightPriceScale: { borderColor: '#1e293b' },
      timeScale: { borderColor: '#1e293b', timeVisible: true },
    });

    this.candleSeries = this.chart.addCandlestickSeries({
      upColor: '#22c55e',
      downColor: '#ef4444',
      borderDownColor: '#ef4444',
      borderUpColor: '#22c55e',
      wickDownColor: '#ef4444',
      wickUpColor: '#22c55e',
    });

    this.volumeSeries = this.chart.addHistogramSeries({
      color: 'rgba(59, 130, 246, 0.15)',
      priceFormat: { type: 'volume' },
      priceScaleId: '',
      lastValueVisible: false,
      priceLineVisible: false,
    });
    this.chart.priceScale('').applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
    });

    this.resizeObserver = new ResizeObserver(entries => {
      if (!entries.length || entries[0].target !== this.chartContainer.nativeElement) return;
      const r = entries[0].contentRect;
      this.chart.applyOptions({ height: r.height, width: r.width });
    });
    this.resizeObserver.observe(this.chartContainer.nativeElement);
  }

  private async fetchHistoricalData() {
    try {
      const data = await this.api.get<any[]>(
        `/api/klines?symbol=BTCUSDT&interval=${this.selectedInterval}&limit=300`,
      );
      this.candleSeries.setData(data.map((d: any) => ({
        time: d.time + Chart.IST_OFFSET_S,
        open: parseFloat(d.open),
        high: parseFloat(d.high),
        low: parseFloat(d.low),
        close: parseFloat(d.close),
      })));
      this.volumeSeries.setData(data.map((d: any) => ({
        time: d.time + Chart.IST_OFFSET_S,
        value: parseFloat(d.volume),
        color: parseFloat(d.close) >= parseFloat(d.open) ? 'rgba(38, 166, 154, 0.3)' : 'rgba(239, 83, 80, 0.3)',
      })));
    } catch (e) {
      console.error('Failed to load historical data', e);
    }
  }

  private connectBinanceWs() {
    this.binanceWs = new WebSocket(`wss://stream.binance.com:9443/ws/btcusdt@kline_${this.selectedInterval}`);
    this.binanceWs.onopen = () => { this.wsConnected = true; this.cdr.markForCheck(); };
    this.binanceWs.onclose = () => { this.wsConnected = false; this.cdr.markForCheck(); };
    this.binanceWs.onmessage = (event) => {
      const k = JSON.parse(event.data).k;
      const isUp = parseFloat(k.c) >= parseFloat(k.o);
      const t = k.t / 1000 + Chart.IST_OFFSET_S;
      this.candleSeries.update({
        time: t as any,
        open: parseFloat(k.o), high: parseFloat(k.h), low: parseFloat(k.l), close: parseFloat(k.c),
      });
      this.volumeSeries.update({
        time: t as any,
        value: parseFloat(k.v),
        color: isUp ? 'rgba(38, 166, 154, 0.3)' : 'rgba(239, 83, 80, 0.3)',
      });
    };
  }

  // ─── Trade lines: one entry/TP/SL set per active trade ──────────
  private syncTradeLines(trades: LiveTrade[]) {
    if (!this.candleSeries) return;

    const activeIds = new Set(trades.filter((t) => !t.isStale).map((t) => t.id));

    // Drop lines for trades no longer active or now stale
    for (const [id, refs] of this.tradeLines) {
      if (!activeIds.has(id)) {
        for (const line of [refs.entry, refs.tp, refs.sl]) {
          if (!line) continue;
          try { this.candleSeries.removePriceLine(line); } catch { /* series gone */ }
        }
        this.tradeLines.delete(id);
      }
    }

    // Add or reposition lines for active trades
    for (const t of trades) {
      if (!activeIds.has(t.id)) continue;
      const existing = this.tradeLines.get(t.id);
      if (!existing) {
        this.tradeLines.set(t.id, this.createTradeLines(t));
        continue;
      }
      // Reposition SL when the backend ratchets a trailing stop. Cheap —
      // applyOptions just updates the line's price; no series teardown.
      if (existing.lastSl !== t.sl) {
        existing.sl.applyOptions({
          price: t.sl,
          title: `SL${t.trail_active ? '↑' : ''} #${t.id}`,
        });
        existing.lastSl = t.sl;
      }
      if (existing.lastTp !== (t.tp ?? null)) {
        if (t.tp !== null && existing.tp) {
          existing.tp.applyOptions({ price: t.tp });
        }
        existing.lastTp = t.tp ?? null;
      }
    }
  }

  private createTradeLines(t: LiveTrade): TradeLineRefs {
    const isExtended = t.signal_tier === 'EXTENDED';
    const isStrong = t.signal_tier === 'STRONG';
    const entryColor = isExtended ? '#00E676' : isStrong ? '#FFD700' : '#42A5F5';
    const lineWidth = (isExtended ? 2 : 1) as LineWidth;
    const entryStyle = isExtended ? LineStyle.Solid : isStrong ? LineStyle.Dotted : LineStyle.Dashed;

    const entry = this.candleSeries.createPriceLine({
      price: t.entry,
      color: entryColor,
      lineWidth,
      lineStyle: entryStyle,
      axisLabelVisible: true,
      title: `${t.signal_tier} ${t.direction} #${t.id}`,
    });

    const tp = t.tp !== null
      ? this.candleSeries.createPriceLine({
        price: t.tp,
        color: t.direction === 'LONG' ? '#2962FF' : '#EF5350',
        lineWidth,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
        title: `TP #${t.id}`,
      })
      : null;

    const sl = this.candleSeries.createPriceLine({
      price: t.sl,
      color: t.direction === 'LONG' ? '#EF5350' : '#2962FF',
      lineWidth,
      lineStyle: LineStyle.Solid,
      axisLabelVisible: true,
      title: `SL${t.trail_active ? '↑' : ''} #${t.id}`,
    });

    return { entry, tp, sl, lastSl: t.sl, lastTp: t.tp ?? null };
  }
}

interface TradeLineRefs {
  entry: IPriceLine;
  tp: IPriceLine | null;
  sl: IPriceLine;
  lastSl: number;
  lastTp: number | null;
}
