import { Injectable, OnDestroy } from '@angular/core';
import { BehaviorSubject, Observable, Subscription } from 'rxjs';
import { ApiClient } from '../http/api-client';
import { DashboardWsService, TradeClosePayload } from '../ws/dashboard-ws.service';

export interface Trade {
  id: number;
  signal_id: number | null;
  pair: string;
  direction: string;
  status: string;
  invalidation_reason: string | null;
  signal_tier: string;
  score: number | null;
  entry_price: number;
  tp: number | null;
  sl: number | null;
  close_price: number | null;
  amount_usdt: number;
  quantity: number | null;
  realized_pnl_usdt: number | null;
  fee_usdt: number | null;
  opened_at: string | null;
  closed_at: string | null;
}

export interface TradesSnapshot {
  trades: Trade[];
  totalTrades: number;
  activeTrades: Trade[];
  metrics: any | null;
  breakdown: any | null;
  winRate: number;
  closedCount: number;
  pnlPct: number;
  feesPct: number;
  minDurationS: number | null;
  maxDurationS: number | null;
  loadedAt: number;
  loading: boolean;
  error: string | null;
  needsRefresh: boolean;
}

const EMPTY: TradesSnapshot = {
  trades: [],
  totalTrades: 0,
  activeTrades: [],
  metrics: null,
  breakdown: null,
  winRate: 0,
  closedCount: 0,
  pnlPct: 0,
  feesPct: 0,
  minDurationS: null,
  maxDurationS: null,
  loadedAt: 0,
  loading: false,
  error: null,
  needsRefresh: false,
};

@Injectable({ providedIn: 'root' })
export class TradeHistoryStore implements OnDestroy {
  private readonly _snapshot = new BehaviorSubject<TradesSnapshot>(EMPTY);
  readonly snapshot$: Observable<TradesSnapshot> = this._snapshot.asObservable();

  private readonly subs = new Subscription();

  constructor(private readonly api: ApiClient, ws: DashboardWsService) {
    this.subs.add(ws.closes$.subscribe((p) => this.applyClose(p)));
  }

  ngOnDestroy(): void {
    this.subs.unsubscribe();
  }

  async ensureLoaded(): Promise<void> {
    if (this._snapshot.value.loadedAt > 0 || this._snapshot.value.loading) return;
    await this.refresh();
  }

  async refresh(): Promise<void> {
    const cur = this._snapshot.value;
    this._snapshot.next({ ...cur, loading: true });
    try {
      const [tradesRes, analyticsRes] = await Promise.all([
        this.api.get<any>('/api/trades?limit=200'),
        this.api.get<any>('/api/analytics'),
      ]);

      const trades: Trade[] = tradesRes.trades || [];
      const totalTrades = tradesRes.pagination?.total ?? trades.length;
      const activeTrades = trades.filter((t) => t.status === 'ACTIVE');

      const metrics = analyticsRes.data?.usdt_metrics || null;
      const breakdown = analyticsRes.data?.trade_breakdown || null;
      const winRate = analyticsRes.data?.win_rate_percentage || 0;
      const closedCount =
        (breakdown?.wins_tp || 0) + (breakdown?.wins_trail || 0) + (breakdown?.losses_sl || 0);

      let pnlPct = 0;
      let feesPct = 0;
      if (metrics) {
        const start = metrics.starting_balance || 1;
        pnlPct = (metrics.total_pnl_usdt / start) * 100;
        const absPnl = Math.abs(metrics.total_pnl_usdt) || 0.0001;
        feesPct = ((metrics.total_fees_usdt || 0) / absPnl) * 100;
      }

      const { minDurationS, maxDurationS } = computeDurationStats(trades);

      this._snapshot.next({
        trades,
        totalTrades,
        activeTrades,
        metrics,
        breakdown,
        winRate,
        closedCount,
        pnlPct,
        feesPct,
        minDurationS,
        maxDurationS,
        loadedAt: Date.now(),
        loading: false,
        error: null,
        needsRefresh: false,
      });
    } catch (err: any) {
      this._snapshot.next({
        ...this._snapshot.value,
        loading: false,
        error: err?.message || 'Failed to load trade data',
      });
    }
  }

  private applyClose(p: TradeClosePayload): void {
    const cur = this._snapshot.value;
    const idx = cur.trades.findIndex((t) => t.id === p.id);
    if (idx < 0) {
      this._snapshot.next({ ...cur, needsRefresh: true });
      return;
    }
    const updated: Trade = {
      ...cur.trades[idx],
      status: p.status,
      close_price: p.close_price,
      closed_at: p.closed_at,
      realized_pnl_usdt: p.realized_pnl_usdt,
      fee_usdt: p.fee_usdt,
      invalidation_reason: p.reason ?? cur.trades[idx].invalidation_reason,
    };
    const trades = [...cur.trades];
    trades[idx] = updated;
    this._snapshot.next({
      ...cur,
      trades,
      activeTrades: trades.filter((t) => t.status === 'ACTIVE'),
      needsRefresh: true,
    });
  }
}

function computeDurationStats(trades: Trade[]): { minDurationS: number | null; maxDurationS: number | null } {
  let min: number | null = null;
  let max: number | null = null;
  for (const t of trades) {
    if (t.opened_at && t.closed_at) {
      const ms = new Date(t.closed_at).getTime() - new Date(t.opened_at).getTime();
      const s = ms / 1000;
      if (s < 0) continue;
      if (min === null || s < min) min = s;
      if (max === null || s > max) max = s;
    }
  }
  return { minDurationS: min, maxDurationS: max };
}
