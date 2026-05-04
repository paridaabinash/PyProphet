import { Component, OnInit, OnDestroy, ChangeDetectorRef, ChangeDetectionStrategy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Subscription } from 'rxjs';
import { TradeHistoryStore, Trade, TradesSnapshot } from '../core/stores/trade-history.store';
import { ModeStore, ModeState } from '../core/stores/mode.store';
import { ClockService } from '../core/time/clock.service';
import { API_BASE } from '../core/http/api-client';

@Component({
  selector: 'app-trades',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="trades-container">
      <!-- Header / Mode banner -->
      <div class="header-bar">
        <div class="header-left">
          <span class="title">TRADE DASHBOARD</span>
          <span class="mode-pill" [ngClass]="'mode-' + (mode?.exchange_mode || 'unknown')">
            <span class="dot" [ngClass]="mode?.exchange_mode"></span>
            {{ (mode?.exchange_mode || 'UNKNOWN') | uppercase }}
          </span>
          <span class="brain-pill" *ngIf="mode">{{ mode.brain_mode | uppercase }}</span>
        </div>
        <div class="header-right">
          <span class="last-refresh" *ngIf="lastRefresh">refreshed {{ lastRefreshText }}</span>
          <button class="refresh-btn" (click)="refreshAll()" [disabled]="loading">↻ refresh</button>
        </div>
      </div>

      <!-- Connection error banner -->
      <div class="error-banner" *ngIf="error">
        ⚠ {{ error }} — verify backend is running at {{ apiBase }}
      </div>

      <!-- Stats grid -->
      <div class="stats-bar">
        <div class="stat">
          <span class="stat-label">BALANCE</span>
          <span class="stat-value">\${{ totalCapitalDeployed | number:'1.0-0' }}</span>
          <span class="stat-sub">
            {{ closedCount }} closed + {{ activeTrades.length }} active × \${{ tradeAmount }}
          </span>
        </div>
        <div class="stat">
          <span class="stat-label">TOTAL P&amp;L</span>
          <span class="stat-value" [ngClass]="pnlClass(metrics?.total_pnl_usdt)">
            {{ (metrics?.total_pnl_usdt || 0) >= 0 ? '+' : '' }}\${{ metrics?.total_pnl_usdt | number:'1.4-4' }}
          </span>
          <span class="stat-sub">{{ pnlPct | number:'1.2-2' }}%</span>
        </div>
        <div class="stat">
          <span class="stat-label">TOTAL TRADES</span>
          <span class="stat-value">{{ totalTrades }}</span>
          <span class="stat-sub">
            <span class="win">{{ (breakdown?.wins_tp || 0) + (breakdown?.wins_trail || 0) }}W</span> /
            <span class="loss">{{ breakdown?.losses_sl || 0 }}L</span> /
            <span class="muted">{{ breakdown?.auto_invalidated || 0 }}I</span>
          </span>
        </div>
        <div class="stat">
          <span class="stat-label">WIN RATE</span>
          <span class="stat-value">{{ winRate | number:'1.1-1' }}%</span>
          <span class="stat-sub">PF {{ metrics?.profit_factor }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">AVG WIN / LOSS</span>
          <span class="stat-value">
            <span class="win">+{{ metrics?.avg_win_usdt | number:'1.2-2' }}</span> /
            <span class="loss">{{ metrics?.avg_loss_usdt | number:'1.2-2' }}</span>
          </span>
          <span class="stat-sub">USDT per trade</span>
        </div>
        <div class="stat">
          <span class="stat-label">FEES</span>
          <span class="stat-value fee">\${{ metrics?.total_fees_usdt | number:'1.4-4' }}</span>
          <span class="stat-sub">{{ feesPct | number:'1.2-2' }}% of P&amp;L</span>
        </div>
        <div class="stat">
          <span class="stat-label">MAX DD</span>
          <span class="stat-value loss">\${{ metrics?.max_drawdown_usdt | number:'1.4-4' }}</span>
          <span class="stat-sub">trough</span>
        </div>
        <div class="stat">
          <span class="stat-label">DURATION</span>
          <span class="stat-value">{{ formatSeconds(metrics?.avg_trade_duration_s) }}</span>
          <span class="stat-sub">
            min {{ formatSeconds(minDurationS) }} · max {{ formatSeconds(maxDurationS) }}
          </span>
        </div>
      </div>

      <!-- Active trades panel -->
      <div class="active-section" *ngIf="activeTrades.length > 0">
        <div class="section-header">
          ACTIVE TRADES
          <span class="trade-count">{{ activeTrades.length }} running</span>
        </div>
        <div class="active-grid">
          <div class="active-card" *ngFor="let t of activeTrades" [ngClass]="t.direction.toLowerCase()">
            <div class="active-row top">
              <span class="dir-badge" [ngClass]="t.direction.toLowerCase()">{{ t.direction }}</span>
              <span class="tier-badge" [ngClass]="t.signal_tier?.toLowerCase()">{{ t.signal_tier }}</span>
              <span class="pair">{{ t.pair }}</span>
              <span class="trade-id">#{{ t.id }}</span>
              <span class="score-pill" *ngIf="t.score !== null">{{ t.score }}</span>
              <span class="duration-live">⏱ {{ liveDuration(t.opened_at) }}</span>
            </div>
            <div class="active-row prices">
              <div class="price-cell">
                <span class="price-label">ENTRY</span>
                <span class="price-value">\${{ t.entry_price | number:'1.2-2' }}</span>
              </div>
              <div class="price-cell tp">
                <span class="price-label">TP</span>
                <span class="price-value">{{ t.tp ? ('$' + (t.tp | number:'1.2-2')) : 'TRAIL' }}</span>
                <span class="price-delta" *ngIf="t.tp">
                  {{ pricePct(t.entry_price, t.tp, t.direction) | number:'1.2-2' }}%
                </span>
              </div>
              <div class="price-cell sl">
                <span class="price-label">SL</span>
                <span class="price-value">\${{ t.sl | number:'1.2-2' }}</span>
                <span class="price-delta">
                  {{ pricePct(t.entry_price, t.sl, t.direction) | number:'1.2-2' }}%
                </span>
              </div>
              <div class="price-cell">
                <span class="price-label">SIZE</span>
                <span class="price-value">\${{ t.amount_usdt | number:'1.0-0' }}</span>
              </div>
              <div class="price-cell">
                <span class="price-label">R:R</span>
                <span class="price-value">{{ riskReward(t) | number:'1.2-2' }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Trade History Table -->
      <div class="table-section">
        <div class="section-header">
          TRADE HISTORY
          <span class="trade-count">{{ trades.length }} of {{ totalTrades }} shown · latest first</span>
        </div>
        <div class="table-scroll" *ngIf="trades.length > 0">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>PAIR</th>
                <th>DIR</th>
                <th>TIER</th>
                <th>SCORE</th>
                <th>ENTRY</th>
                <th>TP</th>
                <th>SL</th>
                <th>EXIT</th>
                <th>SIZE</th>
                <th>P&amp;L</th>
                <th>FEES</th>
                <th>DURATION</th>
                <th>STATUS</th>
              </tr>
            </thead>
            <tbody>
              <tr *ngFor="let t of trades; trackBy: trackById" [ngClass]="statusClass(t.status)">
                <td class="mono">{{ t.id }}</td>
                <td class="mono">{{ t.pair }}</td>
                <td><span class="dir-badge" [ngClass]="t.direction?.toLowerCase()">{{ t.direction }}</span></td>
                <td><span class="tier-badge" [ngClass]="t.signal_tier?.toLowerCase()">{{ t.signal_tier }}</span></td>
                <td class="mono">{{ t.score }}</td>
                <td class="mono">\${{ t.entry_price | number:'1.2-2' }}</td>
                <td class="mono">{{ t.tp ? ('$' + (t.tp | number:'1.2-2')) : '—' }}</td>
                <td class="mono">{{ t.sl ? ('$' + (t.sl | number:'1.2-2')) : '—' }}</td>
                <td class="mono">{{ t.close_price ? ('$' + (t.close_price | number:'1.2-2')) : '—' }}</td>
                <td class="mono">\${{ t.amount_usdt | number:'1.0-0' }}</td>
                <td class="mono" [ngClass]="pnlClass(t.realized_pnl_usdt)">
                  {{ t.realized_pnl_usdt !== null ? ((t.realized_pnl_usdt >= 0 ? '+' : '') + (t.realized_pnl_usdt | number:'1.4-4')) : '—' }}
                </td>
                <td class="mono fee">{{ t.fee_usdt ? ('$' + (t.fee_usdt | number:'1.4-4')) : '—' }}</td>
                <td class="mono">{{ formatDuration(t.opened_at, t.closed_at) }}</td>
                <td>
                  <span class="status-badge" [ngClass]="t.status?.toLowerCase()">{{ shortStatus(t.status) }}</span>
                  <span class="inval-reason" *ngIf="t.invalidation_reason" [title]="t.invalidation_reason">·</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="empty-state" *ngIf="trades.length === 0 && !loading && !error">
          No trades yet for <b>{{ mode?.brain_mode }} / {{ mode?.exchange_mode }}</b>.
          Trades will appear here as the engine generates signals.
        </div>
        <div class="empty-state" *ngIf="loading && trades.length === 0">Loading trades…</div>
      </div>
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; height: 100%; width: 100%; overflow: hidden; }
    .trades-container { display: flex; flex-direction: column; height: 100%; background: var(--bg-primary); overflow: hidden; }

    /* Header */
    .header-bar {
      display: flex; justify-content: space-between; align-items: center;
      padding: 6px 12px; background: var(--bg-secondary); border-bottom: 1px solid var(--border-color);
      flex: 0 0 auto;
    }
    .header-left { display: flex; align-items: center; gap: 10px; }
    .header-right { display: flex; align-items: center; gap: 10px; }
    .title { font-family: 'JetBrains Mono', monospace; font-size: 0.7rem; font-weight: 600; letter-spacing: 1.5px; color: var(--text-primary); }
    .mode-pill, .brain-pill {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      padding: 2px 8px; border-radius: 3px; letter-spacing: 1px;
      display: inline-flex; align-items: center; gap: 4px;
    }
    .mode-pill.mode-testnet { background: var(--warning-dim, rgba(234,179,8,0.15)); color: var(--warning, #eab308); border: 1px solid var(--warning, #eab308); }
    .mode-pill.mode-live { background: var(--danger-dim, rgba(239,68,68,0.15)); color: var(--danger, #ef4444); border: 1px solid var(--danger, #ef4444); }
    .mode-pill.mode-unknown { background: rgba(100,116,139,0.15); color: var(--text-muted); }
    .dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
    .dot.testnet { background: var(--warning, #eab308); }
    .dot.live { background: var(--danger, #ef4444); animation: pulse 1.5s infinite; }
    @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.4; } }
    .brain-pill { background: var(--bg-input, #1e293b); color: var(--text-secondary); border: 1px solid var(--border-color); }
    .ws-indicator {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; font-weight: 600;
      padding: 2px 6px; border-radius: 3px; letter-spacing: 1px;
    }
    .ws-indicator.connected { background: var(--success-dim, rgba(34,197,94,0.15)); color: var(--success, #22c55e); }
    .ws-indicator.connecting { background: rgba(100,116,139,0.15); color: var(--text-muted); }
    .ws-indicator.disconnected { background: var(--danger-dim, rgba(239,68,68,0.15)); color: var(--danger, #ef4444); }
    .last-refresh { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; color: var(--text-muted); }
    .refresh-btn {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      padding: 3px 10px; background: var(--bg-input, #1e293b); border: 1px solid var(--border-color);
      color: var(--text-secondary); border-radius: 3px; cursor: pointer; letter-spacing: 1px;
    }
    .refresh-btn:hover:not(:disabled) { background: var(--bg-hover); color: var(--text-primary); }
    .refresh-btn:disabled { opacity: 0.5; cursor: not-allowed; }

    /* Error banner */
    .error-banner {
      padding: 6px 12px; background: var(--danger-dim, rgba(239,68,68,0.12));
      color: var(--danger, #ef4444); font-family: 'JetBrains Mono', monospace; font-size: 0.7rem;
      border-bottom: 1px solid var(--danger, #ef4444);
    }

    /* Stats bar */
    .stats-bar {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 4px; padding: 6px; background: var(--bg-secondary); border-bottom: 1px solid var(--border-color);
      flex: 0 0 auto;
    }
    .stat {
      padding: 6px 10px; background: var(--bg-card, #0f1620); border-radius: 4px;
      display: flex; flex-direction: column; gap: 2px;
    }
    .stat-label { font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; color: var(--text-muted); letter-spacing: 1px; }
    .stat-value { font-family: 'JetBrains Mono', monospace; font-size: 0.85rem; font-weight: 600; color: var(--text-primary); }
    .stat-sub { font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; color: var(--text-muted); }
    .stat-value.win, .win { color: var(--success, #22c55e); }
    .stat-value.loss, .loss { color: var(--danger, #ef4444); }
    .stat-value.fee, .fee { color: var(--warning, #eab308); }
    .stat-sub .muted { color: var(--text-muted); }

    /* Active trades */
    .active-section { flex: 0 0 auto; display: flex; flex-direction: column; max-height: 35%; }
    .section-header {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      letter-spacing: 1px; color: var(--text-muted); padding: 6px 12px;
      background: var(--bg-secondary); border-bottom: 1px solid var(--border-color);
      display: flex; justify-content: space-between; align-items: center;
    }
    .active-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
      gap: 6px; padding: 6px; overflow-y: auto;
    }
    .active-card {
      padding: 8px 10px; background: var(--bg-card, #0f1620); border-radius: 4px;
      border-left: 3px solid var(--text-muted);
    }
    .active-card.long { border-left-color: var(--success, #22c55e); }
    .active-card.short { border-left-color: var(--danger, #ef4444); }
    .active-row { display: flex; align-items: center; gap: 8px; }
    .active-row.top { margin-bottom: 6px; flex-wrap: wrap; }
    .active-row.prices { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }
    .pair { font-family: 'JetBrains Mono', monospace; font-size: 0.75rem; color: var(--text-primary); font-weight: 600; }
    .trade-id { font-family: 'JetBrains Mono', monospace; font-size: 0.65rem; color: var(--text-muted); }
    .score-pill {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      padding: 1px 6px; border-radius: 3px; background: var(--accent-dim, rgba(59,130,246,0.15));
      color: var(--accent, #3b82f6);
    }
    .duration-live { font-family: 'JetBrains Mono', monospace; font-size: 0.65rem; color: var(--text-muted); margin-left: auto; }
    .price-cell { display: flex; flex-direction: column; gap: 1px; }
    .price-label { font-family: 'JetBrains Mono', monospace; font-size: 0.5rem; color: var(--text-muted); letter-spacing: 1px; }
    .price-value { font-family: 'JetBrains Mono', monospace; font-size: 0.75rem; font-weight: 600; color: var(--text-primary); }
    .price-cell.tp .price-value { color: var(--success, #22c55e); }
    .price-cell.sl .price-value { color: var(--danger, #ef4444); }
    .price-delta { font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; color: var(--text-muted); }

    /* Table */
    .table-section { flex: 1; display: flex; flex-direction: column; overflow: hidden; min-height: 0; }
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
    tr.row-win { border-left: 2px solid var(--success, #22c55e); }
    tr.row-loss { border-left: 2px solid var(--danger, #ef4444); }
    tr.row-invalidated { border-left: 2px solid var(--text-muted); opacity: 0.7; }
    tr.row-active { border-left: 2px solid var(--accent, #3b82f6); }
    tr.row-trail { border-left: 2px solid var(--success, #22c55e); }
    .mono { font-family: 'JetBrains Mono', monospace; }

    /* Badges */
    .dir-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      padding: 1px 6px; border-radius: 3px;
    }
    .dir-badge.long { background: var(--success-dim, rgba(34,197,94,0.15)); color: var(--success, #22c55e); }
    .dir-badge.short { background: var(--danger-dim, rgba(239,68,68,0.15)); color: var(--danger, #ef4444); }
    .tier-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; font-weight: 600;
      padding: 1px 5px; border-radius: 3px;
    }
    .tier-badge.strong { background: var(--tier-strong-bg, rgba(168,85,247,0.15)); color: var(--tier-strong, #a855f7); }
    .tier-badge.scalp { background: var(--tier-scalp-bg, rgba(59,130,246,0.15)); color: var(--tier-scalp, #3b82f6); }
    .tier-badge.extended { background: #1b3a2a; color: #00E676; }
    .status-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; font-weight: 600;
      padding: 1px 5px; border-radius: 3px;
    }
    .status-badge.closed_tp { background: var(--success-dim, rgba(34,197,94,0.15)); color: var(--success, #22c55e); }
    .status-badge.closed_sl { background: var(--danger-dim, rgba(239,68,68,0.15)); color: var(--danger, #ef4444); }
    .status-badge.closed_trail { background: var(--success-dim, rgba(34,197,94,0.15)); color: var(--success, #22c55e); }
    .status-badge.invalidated { background: rgba(100,116,139,0.15); color: var(--text-muted); }
    .status-badge.active { background: var(--accent-dim, rgba(59,130,246,0.15)); color: var(--accent, #3b82f6); }
    .inval-reason { color: var(--text-muted); font-size: 0.7rem; margin-left: 2px; cursor: help; }

    .empty-state {
      padding: 40px 20px; text-align: center; color: var(--text-muted);
      font-family: 'JetBrains Mono', monospace; font-size: 0.75rem;
    }
  `]
  ,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Trades implements OnInit, OnDestroy {
  // View model — populated from store snapshots.
  trades: Trade[] = [];
  activeTrades: Trade[] = [];
  metrics: any = null;
  breakdown: any = null;
  mode: ModeState | null = null;
  winRate = 0;
  totalTrades = 0;
  closedCount = 0;
  pnlPct = 0;
  feesPct = 0;
  minDurationS: number | null = null;
  maxDurationS: number | null = null;

  loading = false;
  error: string = '';
  lastRefresh: number = 0;
  lastRefreshText = '';
  apiBase = API_BASE;
  tradeAmount = 100;
  totalCapitalDeployed = 0;

  private subs = new Subscription();

  constructor(
    private store: TradeHistoryStore,
    private modeStore: ModeStore,
    private clock: ClockService,
    private cdr: ChangeDetectorRef,
  ) {}

  ngOnInit() {
    this.subs.add(this.store.snapshot$.subscribe((snap) => this.applySnapshot(snap)));
    this.subs.add(this.modeStore.state$.subscribe((m) => { this.mode = m; this.cdr.markForCheck(); }));
    // Drives the live-duration label without a per-component setInterval.
    this.subs.add(this.clock.tick$.subscribe(() => {
      if (this.activeTrades.length > 0) {
        this.updateLastRefreshText();
        this.cdr.markForCheck();
      }
    }));
    this.store.ensureLoaded();
  }

  ngOnDestroy() {
    this.subs.unsubscribe();
  }

  refreshAll() { this.store.refresh(); }

  private applySnapshot(snap: TradesSnapshot) {
    this.trades = snap.trades;
    this.activeTrades = snap.activeTrades;
    this.metrics = snap.metrics;
    this.breakdown = snap.breakdown;
    this.winRate = snap.winRate;
    this.totalTrades = snap.totalTrades;
    this.closedCount = snap.closedCount;
    this.pnlPct = snap.pnlPct;
    this.feesPct = snap.feesPct;
    this.minDurationS = snap.minDurationS;
    this.maxDurationS = snap.maxDurationS;
    this.totalCapitalDeployed = (this.closedCount + this.activeTrades.length) * this.tradeAmount;
    this.loading = snap.loading;
    this.error = snap.error || '';
    if (snap.loadedAt > 0 && snap.loadedAt !== this.lastRefresh) {
      this.lastRefresh = snap.loadedAt;
      this.updateLastRefreshText();
    }
    this.cdr.markForCheck();
  }

  // ─── Display helpers ────────────────────────────────────────────
  trackById = (_: number, t: Trade) => t.id;

  pnlClass(val: number | null | undefined): string {
    if (val === null || val === undefined || isNaN(val)) return '';
    return val >= 0 ? 'win' : 'loss';
  }

  statusClass(status: string): string {
    if (status === 'CLOSED_TP') return 'row-win';
    if (status === 'CLOSED_TRAIL') return 'row-trail';
    if (status === 'CLOSED_SL') return 'row-loss';
    if (status === 'INVALIDATED') return 'row-invalidated';
    if (status === 'ACTIVE') return 'row-active';
    return '';
  }

  shortStatus(status: string): string {
    if (!status) return status;
    return status.replace('CLOSED_', '');
  }

  formatDuration(opened: string | null, closed: string | null): string {
    if (!opened || !closed) return '—';
    const s = Math.round((new Date(closed).getTime() - new Date(opened).getTime()) / 1000);
    return this.formatSeconds(s);
  }

  formatSeconds(s: number | null | undefined): string {
    if (s === null || s === undefined || isNaN(s)) return '—';
    const sec = Math.round(s);
    if (sec < 60) return `${sec}s`;
    if (sec < 3600) return `${Math.floor(sec / 60)}m ${sec % 60}s`;
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return `${h}h ${m}m`;
  }

  liveDuration(opened: string | null): string {
    if (!opened) return '—';
    const s = Math.round((Date.now() - new Date(opened).getTime()) / 1000);
    return this.formatSeconds(s);
  }

  pricePct(entry: number, target: number | null, direction: string): number {
    if (!entry || target === null) return 0;
    const sign = direction === 'SHORT' ? -1 : 1;
    return ((target - entry) / entry) * 100 * sign;
  }

  riskReward(t: Trade): number {
    if (!t.tp || !t.sl || !t.entry_price) return 0;
    const reward = Math.abs(t.tp - t.entry_price);
    const risk = Math.abs(t.entry_price - t.sl);
    return risk > 0 ? reward / risk : 0;
  }

  private updateLastRefreshText() {
    const update = () => {
      const ago = Math.round((Date.now() - this.lastRefresh) / 1000);
      this.lastRefreshText = ago < 5 ? 'just now' : `${ago}s ago`;
    };
    update();
  }
}
