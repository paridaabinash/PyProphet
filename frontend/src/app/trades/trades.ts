import { Component, OnInit, ElementRef, ViewChild, AfterViewInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { createChart, IChartApi, ISeriesApi, ColorType, LineStyle } from 'lightweight-charts';

interface Trade {
  id: number;
  direction: string;
  status: string;
  signal_tier: string;
  score: number;
  entry_price: number;
  close_price: number | null;
  amount_usdt: number;
  realized_pnl_usdt: number | null;
  fee_usdt: number | null;
  opened_at: string | null;
  closed_at: string | null;
}

interface EquityPoint {
  closed_at: string;
  pnl: number;
  cumulative_pnl: number;
  balance: number;
  status: string;
}

interface Analytics {
  data: {
    win_rate_percentage: number;
    trade_breakdown: { wins_tp: number; losses_sl: number; active_mid_trade: number; auto_invalidated: number };
    usdt_metrics: {
      starting_balance: number;
      total_pnl_usdt: number;
      total_fees_usdt: number;
      current_balance_usdt: number;
      profit_factor: number | string;
      avg_win_usdt: number;
      avg_loss_usdt: number;
      max_drawdown_usdt: number;
      avg_trade_duration_s: number;
    };
  };
}

@Component({
  selector: 'app-trades',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="trades-container">
      <!-- Stats Bar -->
      <div class="stats-bar">
        <div class="stat">
          <span class="stat-label">BALANCE</span>
          <span class="stat-value" [ngClass]="pnlClass(metrics?.current_balance_usdt - (metrics?.starting_balance || 0))">
            \${{ metrics?.current_balance_usdt | number:'1.2-2' }}
          </span>
        </div>
        <div class="stat">
          <span class="stat-label">P&L</span>
          <span class="stat-value" [ngClass]="pnlClass(metrics?.total_pnl_usdt)">
            {{ metrics?.total_pnl_usdt >= 0 ? '+' : '' }}\${{ metrics?.total_pnl_usdt | number:'1.4-4' }}
          </span>
        </div>
        <div class="stat">
          <span class="stat-label">WIN RATE</span>
          <span class="stat-value">{{ winRate | number:'1.1-1' }}%</span>
        </div>
        <div class="stat">
          <span class="stat-label">PROFIT FACTOR</span>
          <span class="stat-value">{{ metrics?.profit_factor }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">FEES</span>
          <span class="stat-value fee">\${{ metrics?.total_fees_usdt | number:'1.4-4' }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">MAX DD</span>
          <span class="stat-value loss">\${{ metrics?.max_drawdown_usdt | number:'1.4-4' }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">AVG DURATION</span>
          <span class="stat-value">{{ metrics?.avg_trade_duration_s | number:'1.0-0' }}s</span>
        </div>
      </div>

      <!-- Equity Chart -->
      <div class="equity-section">
        <div class="section-header">EQUITY CURVE</div>
        <div #equityChart class="equity-chart"></div>
      </div>

      <!-- Trade History Table -->
      <div class="table-section">
        <div class="section-header">
          TRADE HISTORY
          <span class="trade-count">{{ trades.length }} trades</span>
        </div>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>DIR</th>
                <th>TIER</th>
                <th>SCORE</th>
                <th>ENTRY</th>
                <th>EXIT</th>
                <th>SIZE</th>
                <th>P&L</th>
                <th>FEES</th>
                <th>DURATION</th>
                <th>STATUS</th>
              </tr>
            </thead>
            <tbody>
              <tr *ngFor="let t of trades" [ngClass]="statusClass(t.status)">
                <td class="mono">{{ t.id }}</td>
                <td><span class="dir-badge" [ngClass]="t.direction.toLowerCase()">{{ t.direction }}</span></td>
                <td><span class="tier-badge" [ngClass]="t.signal_tier.toLowerCase()">{{ t.signal_tier }}</span></td>
                <td class="mono">{{ t.score }}</td>
                <td class="mono">\${{ t.entry_price | number:'1.2-2' }}</td>
                <td class="mono">{{ t.close_price ? ('$' + (t.close_price | number:'1.2-2')) : '—' }}</td>
                <td class="mono">\${{ t.amount_usdt | number:'1.0-0' }}</td>
                <td class="mono" [ngClass]="pnlClass(t.realized_pnl_usdt)">
                  {{ t.realized_pnl_usdt !== null ? ((t.realized_pnl_usdt >= 0 ? '+' : '') + (t.realized_pnl_usdt | number:'1.4-4')) : '—' }}
                </td>
                <td class="mono fee">{{ t.fee_usdt ? ('$' + (t.fee_usdt | number:'1.4-4')) : '—' }}</td>
                <td class="mono">{{ formatDuration(t.opened_at, t.closed_at) }}</td>
                <td><span class="status-badge" [ngClass]="t.status.toLowerCase()">{{ shortStatus(t.status) }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; height: 100%; width: 100%; overflow: hidden; }
    .trades-container { display: flex; flex-direction: column; height: 100%; background: var(--bg-primary); }

    /* Stats bar */
    .stats-bar {
      display: flex; gap: 2px; padding: 8px; background: var(--bg-secondary);
      border-bottom: 1px solid var(--border-color); flex-wrap: wrap;
    }
    .stat {
      flex: 1; min-width: 90px; padding: 6px 10px; background: var(--bg-card); border-radius: 4px;
      display: flex; flex-direction: column; gap: 2px;
    }
    .stat-label { font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; color: var(--text-muted); letter-spacing: 1px; }
    .stat-value { font-family: 'JetBrains Mono', monospace; font-size: 0.8rem; font-weight: 600; color: var(--text-primary); }
    .stat-value.win { color: var(--success); }
    .stat-value.loss { color: var(--danger); }
    .stat-value.fee { color: var(--warning); }

    /* Equity chart */
    .equity-section { flex: 0 0 180px; display: flex; flex-direction: column; }
    .section-header {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 700;
      letter-spacing: 1px; color: var(--text-muted); padding: 6px 12px;
      background: var(--bg-secondary); border-bottom: 1px solid var(--border-color);
      display: flex; justify-content: space-between; align-items: center;
    }
    .equity-chart { flex: 1; }

    /* Table */
    .table-section { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
    .trade-count { font-weight: 400; color: var(--text-muted); }
    .table-scroll { flex: 1; overflow-y: auto; }
    table { width: 100%; border-collapse: collapse; font-size: 0.72rem; }
    thead { position: sticky; top: 0; z-index: 1; }
    th {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      letter-spacing: 0.5px; color: var(--text-muted); padding: 6px 8px;
      background: var(--bg-secondary); border-bottom: 1px solid var(--border-color);
      text-align: left; white-space: nowrap;
    }
    td {
      padding: 5px 8px; border-bottom: 1px solid var(--border-color);
      color: var(--text-secondary); white-space: nowrap;
    }
    tr:hover { background: var(--bg-hover); }
    tr.row-win { border-left: 2px solid var(--success); }
    tr.row-loss { border-left: 2px solid var(--danger); }
    tr.row-invalidated { border-left: 2px solid var(--text-muted); opacity: 0.7; }
    tr.row-active { border-left: 2px solid var(--accent); }
    .mono { font-family: 'JetBrains Mono', monospace; }
    .win { color: var(--success); }
    .loss { color: var(--danger); }

    /* Badges */
    .dir-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 700;
      padding: 1px 6px; border-radius: 3px;
    }
    .dir-badge.long { background: var(--success-dim); color: var(--success); }
    .dir-badge.short { background: var(--danger-dim); color: var(--danger); }
    .tier-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; font-weight: 600;
      padding: 1px 5px; border-radius: 3px;
    }
    .tier-badge.strong { background: var(--tier-strong-bg); color: var(--tier-strong); }
    .tier-badge.scalp { background: var(--tier-scalp-bg); color: var(--tier-scalp); }
    .tier-badge.extended { background: #1b3a2a; color: #00E676; }
    .status-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; font-weight: 600;
      padding: 1px 5px; border-radius: 3px;
    }
    .status-badge.closed_tp { background: var(--success-dim); color: var(--success); }
    .status-badge.closed_sl { background: var(--danger-dim); color: var(--danger); }
    .status-badge.invalidated { background: rgba(100,116,139,0.15); color: var(--text-muted); }
    .status-badge.active { background: var(--accent-dim); color: var(--accent); }
  `]
})
export class Trades implements OnInit, AfterViewInit {
  @ViewChild('equityChart') equityChartEl!: ElementRef;

  trades: Trade[] = [];
  metrics: any = null;
  winRate = 0;

  private chart!: IChartApi;
  private equitySeries!: ISeriesApi<'Area'>;

  async ngOnInit() {
    await Promise.all([this.loadTrades(), this.loadAnalytics()]);
  }

  ngAfterViewInit() {
    this.initEquityChart();
    this.loadEquityCurve();
  }

  private async loadTrades() {
    try {
      const resp = await fetch('http://localhost:8000/api/trades?limit=200');
      const data = await resp.json();
      this.trades = data.trades;
    } catch { }
  }

  private async loadAnalytics() {
    try {
      const resp = await fetch('http://localhost:8000/api/analytics');
      const data = await resp.json();
      this.metrics = data.data?.usdt_metrics;
      this.winRate = data.data?.win_rate_percentage || 0;
    } catch { }
  }

  private initEquityChart() {
    if (!this.equityChartEl) return;
    this.chart = createChart(this.equityChartEl.nativeElement, {
      width: this.equityChartEl.nativeElement.clientWidth,
      height: 150,
      layout: { background: { type: ColorType.Solid, color: '#0a0e17' }, textColor: '#64748b', fontSize: 10 },
      grid: { vertLines: { color: '#1e293b' }, horzLines: { color: '#1e293b' } },
      rightPriceScale: { borderColor: '#1e293b' },
      timeScale: { borderColor: '#1e293b', timeVisible: true },
    });

    this.equitySeries = this.chart.addAreaSeries({
      lineColor: '#3b82f6',
      topColor: 'rgba(59, 130, 246, 0.3)',
      bottomColor: 'rgba(59, 130, 246, 0.02)',
      lineWidth: 2,
    });

    new ResizeObserver(entries => {
      if (entries[0]) {
        this.chart.applyOptions({ width: entries[0].contentRect.width });
      }
    }).observe(this.equityChartEl.nativeElement);
  }

  private async loadEquityCurve() {
    try {
      const resp = await fetch('http://localhost:8000/api/equity-curve');
      const data = await resp.json();
      if (data.curve?.length && this.equitySeries) {
        const chartData = data.curve.map((p: EquityPoint) => ({
          time: Math.floor(new Date(p.closed_at).getTime() / 1000) as any,
          value: p.balance,
        }));
        this.equitySeries.setData(chartData);
        this.chart.timeScale().fitContent();
      }
    } catch { }
  }

  pnlClass(val: number | null): string {
    if (val === null || val === undefined) return '';
    return val >= 0 ? 'win' : 'loss';
  }

  statusClass(status: string): string {
    if (status === 'CLOSED_TP') return 'row-win';
    if (status === 'CLOSED_SL') return 'row-loss';
    if (status === 'INVALIDATED') return 'row-invalidated';
    if (status === 'ACTIVE') return 'row-active';
    return '';
  }

  shortStatus(status: string): string {
    return status?.replace('CLOSED_', '') || status;
  }

  formatDuration(opened: string | null, closed: string | null): string {
    if (!opened || !closed) return '—';
    const ms = new Date(closed).getTime() - new Date(opened).getTime();
    const s = Math.round(ms / 1000);
    if (s < 60) return `${s}s`;
    return `${Math.floor(s / 60)}m ${s % 60}s`;
  }
}
