import { Component, ElementRef, ViewChild, AfterViewInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { createChart, IChartApi, ISeriesApi, LineStyle, LineWidth, CrosshairMode, ColorType, IPriceLine } from 'lightweight-charts';

export interface IndicatorConfig {
  id: string;
  type: string;
  length: number;
  color: string;
  lineWidth: number;
}

interface LiqZone {
  type: string;       // "LONG_LIQ" | "SHORT_LIQ"
  price: number;
  leverage: number;
  weight: number;
  proximity_pct: number;
}

@Component({
  selector: 'app-chart',
  template: `
    <div class="panel-header" style="display: flex; justify-content: space-between; align-items: center;">
      <div>
        BTC/USDT <span style="font-weight: normal; font-size: 0.9em; opacity: 0.8; margin-left: 5px;">{{ selectedInterval }}</span>
        <span [class.active]="wsConnected" class="status-dot" title="Websocket Connection"></span>
      </div>
      
      <div style="display: flex; gap: 15px; align-items: center;">
        <!-- Layer Toggles -->
        <div class="layer-filters">
          <label class="layer-toggle" style="--layer-color: #FF6B35;">
            <input type="checkbox" [checked]="showLiqZones" (change)="toggleLiqZones()">
            <span class="layer-icon">◆</span> Liquidation
          </label>
          <label class="layer-toggle" style="--layer-color: #7C4DFF;">
            <input type="checkbox" [checked]="showChannel" (change)="toggleChannel()">
            <span class="layer-icon">◇</span> Channel
          </label>
        </div>

        <!-- Dynamic Indicator Checkboxes -->
        <div class="indicator-filters">
          @for (ind of indicatorsConfig; track ind.id) {
            <label style="font-size: 0.75rem; display: flex; align-items: center; gap: 3px; cursor: pointer;">
              <input type="checkbox" [checked]="indicatorVisibility[ind.id]" (change)="toggleIndicator(ind.id)">
              <span [style.color]="ind.color">{{ ind.id | uppercase }}</span>
            </label>
          }
        </div>
        
        <!-- Standard Time Intervals -->
        <div class="interval-filters">
          <button [class.active]="selectedInterval === '1m'" (click)="onIntervalChange('1m')">1m</button>
          <button [class.active]="selectedInterval === '1h'" (click)="onIntervalChange('1h')">1h</button>
          <button [class.active]="selectedInterval === '4h'" (click)="onIntervalChange('4h')">4h</button>
          <button [class.active]="selectedInterval === '1d'" (click)="onIntervalChange('1d')">1d</button>
        </div>
      </div>
    </div>
    <div #chartContainer class="chart-container"></div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; height: 100%; width: 100%; background: var(--bg-primary); }
    .chart-container { flex-grow: 1; position: relative; }
    .status-dot { display: inline-block; width: 6px; height: 6px; border-radius: 50%; background-color: var(--danger); margin-left: 8px; }
    .status-dot.active { background-color: var(--success); box-shadow: 0 0 6px var(--success); }

    .layer-filters {
      display: flex; gap: 8px; padding-right: 12px;
      border-right: 1px solid var(--border-color);
    }
    .layer-toggle {
      font-size: 0.72rem; display: flex; align-items: center; gap: 4px;
      cursor: pointer; color: var(--text-secondary);
      transition: color 0.15s ease;
    }
    .layer-toggle:hover { color: var(--text-primary); }
    .layer-toggle input[type="checkbox"] { accent-color: var(--layer-color, var(--accent)); width: 12px; height: 12px; }
    .layer-icon { font-size: 0.6rem; color: var(--layer-color, var(--accent)); }

    .indicator-filters { display: flex; gap: 8px; padding-right: 12px; border-right: 1px solid var(--border-color); }
    .indicator-filters label { color: var(--text-secondary); }
    .indicator-filters input[type="checkbox"] { accent-color: var(--accent); }
    .interval-filters { display: flex; gap: 3px; }
    .interval-filters button {
      background: transparent; border: 1px solid var(--border-color); color: var(--text-secondary);
      padding: 2px 10px; border-radius: 4px; cursor: pointer; font-size: 0.7rem;
      font-family: 'JetBrains Mono', monospace; transition: all 0.15s ease;
    }
    .interval-filters button:hover { background: var(--bg-hover); border-color: var(--border-active); }
    .interval-filters button.active { background: var(--accent-dim); color: var(--accent); border-color: var(--accent); }
  `],
  standalone: true,
  imports: [CommonModule]
})
export class Chart implements AfterViewInit, OnDestroy {
  @ViewChild('chartContainer') chartContainer!: ElementRef;

  private chart!: IChartApi;
  private candleSeries!: ISeriesApi<'Candlestick'>;
  private volumeSeries!: ISeriesApi<'Histogram'>;

  // Dynamic Indicator Arrays/Maps explicitly typed
  public indicatorsConfig: IndicatorConfig[] = [];
  public indicatorSeries: { [id: string]: ISeriesApi<'Line'> } = {};
  public indicatorVisibility: { [id: string]: boolean } = {};

  // ─── Layer State ───────────────────────────────────────────────
  public showLiqZones = true;
  public showChannel = true;

  // Channel band LineSeries
  private channelUpperSeries!: ISeriesApi<'Line'>;
  private channelLowerSeries!: ISeriesApi<'Line'>;
  private channelMidSeries!: ISeriesApi<'Line'>;

  // Liquidation zone PriceLines (recreated each cycle)
  private liqPriceLines: IPriceLine[] = [];

  // Track last candle time for channel data point placement
  private lastCandleTime: number = 0;

  private binanceWs!: WebSocket;
  private backendWs!: WebSocket;
  public wsConnected = false;
  public selectedInterval: string = '1m';

  private resizeObserver!: ResizeObserver;

  toggleIndicator(id: string) {
    this.indicatorVisibility[id] = !this.indicatorVisibility[id];
    if (this.indicatorSeries[id]) {
      this.indicatorSeries[id].applyOptions({ visible: this.indicatorVisibility[id] });
    }
  }

  toggleLiqZones() {
    this.showLiqZones = !this.showLiqZones;
    if (!this.showLiqZones) {
      this._clearLiqLines();
    }
  }

  toggleChannel() {
    this.showChannel = !this.showChannel;
    this.channelUpperSeries.applyOptions({ visible: this.showChannel });
    this.channelLowerSeries.applyOptions({ visible: this.showChannel });
    this.channelMidSeries.applyOptions({ visible: this.showChannel });
  }

  onIntervalChange(interval: string) {
    if (this.selectedInterval === interval) return;
    this.selectedInterval = interval;

    // Clear existing data from the chart
    this.candleSeries.setData([]);
    this.volumeSeries.setData([]);

    // Clear indicators data safely
    this.indicatorsConfig.forEach((ind: IndicatorConfig) => {
      if (this.indicatorSeries[ind.id]) {
        this.indicatorSeries[ind.id].setData([]);
      }
    });

    // Clear layer data
    this._clearLiqLines();
    this.channelUpperSeries.setData([]);
    this.channelLowerSeries.setData([]);
    this.channelMidSeries.setData([]);

    // Disconnect old specific WS connection to reconnect with new interval
    if (this.binanceWs) {
      this.binanceWs.close();
    }

    this.fetchHistoricalData().then(() => {
      this.connectBinanceWs();
    });
  }

  ngAfterViewInit() {
    this.initChart();

    // First step: Load indicator config schema so Angular can draw UI Checkboxes and reserve LineSeries!
    this.loadIndicatorsConfig().then(() => {
      this.fetchHistoricalData().then(() => {
        this.connectBinanceWs();
        this.connectBackendWs();
      });
    });
  }

  ngOnDestroy() {
    if (this.binanceWs) this.binanceWs.close();
    if (this.backendWs) this.backendWs.close();
    if (this.resizeObserver) this.resizeObserver.disconnect();
    if (this.chart) this.chart.remove();
  }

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
      rightPriceScale: {
        borderColor: '#1e293b',
      },
      timeScale: {
        borderColor: '#1e293b',
        timeVisible: true,
      },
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
    });

    this.chart.priceScale('').applyOptions({
      scaleMargins: {
        top: 0.8, // highest point of the series will be 80% away from the top
        bottom: 0,
      }
    });

    // ─── Channel Band Series ─────────────────────────────────────
    this.channelUpperSeries = this.chart.addLineSeries({
      color: 'rgba(239, 83, 80, 0.55)',
      lineWidth: 1 as LineWidth,
      lineStyle: LineStyle.Dashed,
      lastValueVisible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
      title: '',
    });

    this.channelLowerSeries = this.chart.addLineSeries({
      color: 'rgba(38, 166, 154, 0.55)',
      lineWidth: 1 as LineWidth,
      lineStyle: LineStyle.Dashed,
      lastValueVisible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
      title: '',
    });

    this.channelMidSeries = this.chart.addLineSeries({
      color: 'rgba(124, 77, 255, 0.7)',
      lineWidth: 1 as LineWidth,
      lineStyle: LineStyle.Dotted,
      lastValueVisible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
      title: '',
    });

    this.resizeObserver = new ResizeObserver(entries => {
      if (entries.length === 0 || entries[0].target !== this.chartContainer.nativeElement) { return; }
      const newRect = entries[0].contentRect;
      this.chart.applyOptions({ height: newRect.height, width: newRect.width });
    });
    this.resizeObserver.observe(this.chartContainer.nativeElement);
  }

  private async loadIndicatorsConfig() {
    try {
      const resp = await fetch(`http://localhost:8000/api/config/indicators`);
      this.indicatorsConfig = await resp.json();

      this.indicatorsConfig.forEach((ind: IndicatorConfig) => {
        // Build the specific chart LineSeries instances
        this.indicatorSeries[ind.id] = this.chart.addLineSeries({
          color: ind.color,
          lineWidth: (ind.lineWidth || 2) as LineWidth,
          visible: false // default off so chart isn't overly spammed
        });
        this.indicatorVisibility[ind.id] = false;
      });
    } catch (e) {
      console.error("Failed to fetch indicators config", e);
    }
  }

  private async fetchHistoricalData() {
    try {
      // Fetch historically pre-calculated data from the LOCAL PyProphet backend rather than Binance
      // This includes the historical Moving Average arrays!
      const response = await fetch(`http://localhost:8000/api/klines?symbol=BTCUSDT&interval=${this.selectedInterval}&limit=300`);
      const data = await response.json();

      const formattedCandles = data.map((d: any) => ({
        time: d.time,
        open: parseFloat(d.open),
        high: parseFloat(d.high),
        low: parseFloat(d.low),
        close: parseFloat(d.close)
      }));

      const formattedVolume = data.map((d: any) => ({
        time: d.time,
        value: parseFloat(d.volume),
        color: parseFloat(d.close) >= parseFloat(d.open) ? 'rgba(38, 166, 154, 0.3)' : 'rgba(239, 83, 80, 0.3)'
      }));

      this.candleSeries.setData(formattedCandles);
      this.volumeSeries.setData(formattedVolume);

      // Track the last candle time for channel data alignment
      if (formattedCandles.length > 0) {
        this.lastCandleTime = formattedCandles[formattedCandles.length - 1].time;
      }

      // We manually loop and map the Historical Lines
      this.indicatorsConfig.forEach((ind: IndicatorConfig) => {
        const indData = data
          .filter((d: any) => d[ind.id] !== undefined && d[ind.id] !== null)
          .map((d: any) => ({ time: d.time as any, value: parseFloat(d[ind.id]) }));

        this.indicatorSeries[ind.id].setData(indData);
      });

    } catch (e) {
      console.error("Failed to load historical PyProphet data", e);
    }
  }

  private connectBinanceWs() {
    this.binanceWs = new WebSocket(`wss://stream.binance.com:9443/ws/btcusdt@kline_${this.selectedInterval}`);
    this.binanceWs.onmessage = (event) => {
      const message = JSON.parse(event.data);
      const kline = message.k;
      const isUp = parseFloat(kline.c) >= parseFloat(kline.o);

      const candleTime = kline.t / 1000;

      this.candleSeries.update({
        time: candleTime as any,
        open: parseFloat(kline.o),
        high: parseFloat(kline.h),
        low: parseFloat(kline.l),
        close: parseFloat(kline.c)
      });

      this.volumeSeries.update({
        time: candleTime as any,
        value: parseFloat(kline.v),
        color: isUp ? 'rgba(38, 166, 154, 0.3)' : 'rgba(239, 83, 80, 0.3)'
      });

      // Track last candle time for channel band alignment
      this.lastCandleTime = candleTime;
    };
  }

  private connectBackendWs() {
    this.backendWs = new WebSocket(`ws://localhost:8000/ws/dashboard`);
    this.backendWs.onopen = () => this.wsConnected = true;
    this.backendWs.onclose = () => this.wsConnected = false;

    this.backendWs.onmessage = (event) => {
      const payload = JSON.parse(event.data);

      // Layer update — liquidation zones + trend channel
      if (payload.type === 'layer_update') {
        console.log("Received layer update from backend", payload);
        this._handleLayerUpdate(payload);
        return;
      }

      // If the backend sent a Dynamic Indicator Update (Live Moving Averages)
      if (payload.type === 'indicator_update') {
        const time = payload.time as any;
        this.indicatorsConfig.forEach((ind: IndicatorConfig) => {
          if (payload[ind.id] !== undefined && payload[ind.id] !== null) {
            this.indicatorSeries[ind.id].update({ time, value: payload[ind.id] });
          }
        });
        return;
      }

      // Otherwise it's a Signal
      this.drawAnalysisLines(payload);

      // We dispatch a custom event to Window so the Chat component can pick up the signal card
      window.dispatchEvent(new CustomEvent('pyprophet-signal', { detail: payload }));
    };
  }

  // ═══════════════════════════════════════════════════════════════════
  // LAYER: UPDATE HANDLER
  // ═══════════════════════════════════════════════════════════════════

  private _handleLayerUpdate(payload: any) {
    // ── Liquidation Zones ──
    if (payload.liq_zones && this.showLiqZones) {
      this._renderLiqZones(payload.liq_zones);
    } else if (!this.showLiqZones) {
      this._clearLiqLines();
    }

    // ── Trend Channel ──
    if (payload.htf_channel && this.lastCandleTime > 0) {
      this._renderChannel(payload.htf_channel);
    }
  }

  // ═══════════════════════════════════════════════════════════════════
  // LAYER: LIQUIDATION ZONES
  // ═══════════════════════════════════════════════════════════════════

  private _renderLiqZones(zones: LiqZone[]) {
    // Clear old lines first
    this._clearLiqLines();

    for (const zone of zones) {
      const isLongLiq = zone.type === 'LONG_LIQ';

      // Color: LONG liquidation (below price) = red/orange, SHORT liq (above) = green/cyan
      const color = isLongLiq
        ? `rgba(255, 107, 53, ${0.3 + zone.weight * 0.5})`   // orange with weight-based opacity
        : `rgba(0, 230, 118, ${0.3 + zone.weight * 0.5})`;    // green with weight-based opacity

      // Proximity label: closer = higher confidence
      const proximityLabel = zone.proximity_pct < 0.5 ? '●'
                           : zone.proximity_pct < 1.0 ? '◉'
                           : '○';

      const title = `${proximityLabel} ${zone.leverage}x ${isLongLiq ? 'Long' : 'Short'} Liq  ${zone.proximity_pct.toFixed(2)}%`;

      const priceLine = this.candleSeries.createPriceLine({
        price: zone.price,
        color: color,
        lineWidth: 1 as LineWidth,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: title,
      });

      this.liqPriceLines.push(priceLine);
    }
  }

  private _clearLiqLines() {
    for (const line of this.liqPriceLines) {
      this.candleSeries.removePriceLine(line);
    }
    this.liqPriceLines = [];
  }

  // ═══════════════════════════════════════════════════════════════════
  // LAYER: TREND CHANNEL
  // ═══════════════════════════════════════════════════════════════════

  private _renderChannel(channel: { upper: number; lower: number; midline: number; slope: number }) {
    if (!this.showChannel) return;

    const time = this.lastCandleTime as any;

    this.channelUpperSeries.update({ time, value: channel.upper });
    this.channelLowerSeries.update({ time, value: channel.lower });
    this.channelMidSeries.update({ time, value: channel.midline });
  }

  // ═══════════════════════════════════════════════════════════════════
  // SIGNAL LINES (existing)
  // ═══════════════════════════════════════════════════════════════════

  private drawAnalysisLines(payload: any) {
    const { tp, sl, entry, direction, signal_tier } = payload;

    // Tier-based styling: EXTENDED = solid 3px green, STRONG = solid 2px gold, SCALP = dashed 1px blue
    const isExtended = signal_tier === 'EXTENDED';
    const isStrong = signal_tier === 'STRONG';
    const entryColor = isExtended ? '#00E676' : isStrong ? '#FFD700' : '#42A5F5';
    const lineWidth = isExtended ? 3 : isStrong ? 2 : 1;
    const entryStyle = isExtended ? LineStyle.Solid : isStrong ? LineStyle.Dotted : LineStyle.Dashed;
    const tierLabel = signal_tier ? ` [${signal_tier}]` : '';

    // Entry Line
    this.candleSeries.createPriceLine({
      price: entry,
      color: entryColor,
      lineWidth: lineWidth,
      lineStyle: entryStyle,
      axisLabelVisible: true,
      title: `ENTRY (${direction})${tierLabel}`,
    });

    // Take Profit Line
    this.candleSeries.createPriceLine({
      price: tp,
      color: direction === 'LONG' ? '#2962FF' : '#EF5350',
      lineWidth: lineWidth,
      lineStyle: LineStyle.Solid,
      axisLabelVisible: true,
      title: 'TP',
    });

    // Stop Loss Line
    this.candleSeries.createPriceLine({
      price: sl,
      color: direction === 'LONG' ? '#EF5350' : '#2962FF',
      lineWidth: lineWidth,
      lineStyle: LineStyle.Solid,
      axisLabelVisible: true,
      title: 'SL',
    });
  }
}
