import { Injectable, OnDestroy } from '@angular/core';
import { BehaviorSubject, Observable, Subscription } from 'rxjs';
import {
  DashboardWsService,
  SignalPayload,
  TradeClosePayload,
  TradeUpdatePayload,
} from '../ws/dashboard-ws.service';
import { ClockService } from '../time/clock.service';

export interface LiveTrade {
  id: number;
  pair: string;
  direction: 'LONG' | 'SHORT';
  signal_tier: 'EXTENDED' | 'STRONG' | 'SCALP';
  score: number;
  entry: number;
  tp: number | null;
  sl: number;
  amount_usdt?: number;
  brain_mode?: string;
  exchange_mode?: string;
  ob_imbalance?: number;
  tick_momentum?: number;
  emittedAtMs: number;
  receivedAtMs: number;
  durationMs: number;
  remainingMs: number;
  progressPct: number;
  isStale: boolean;
  staleSinceMs: number | null;
  closeStatus?: string;
  realized_pnl_usdt?: number | null;
  live_pnl_usdt?: number | null;
  live_pnl_pct?: number | null;
  trail_active?: boolean;
}

const MAX_ACTIVE = 6;
const FEED_MAX = 100;
const STALE_LINGER_MS = 15_000;

const TIER_FALLBACK_S: Record<string, number> = {
  SCALP: 180,
  STRONG: 300,
  EXTENDED: 600,
};

@Injectable({ providedIn: 'root' })
export class SignalStore implements OnDestroy {
  private readonly trades = new Map<number, LiveTrade>();
  private feedOrder: number[] = [];

  private readonly _liveTrades = new BehaviorSubject<LiveTrade[]>([]);
  private readonly _feed = new BehaviorSubject<LiveTrade[]>([]);
  private readonly _latest = new BehaviorSubject<LiveTrade | null>(null);

  readonly liveTrades$: Observable<LiveTrade[]> = this._liveTrades.asObservable();
  readonly feed$: Observable<LiveTrade[]> = this._feed.asObservable();
  readonly latest$: Observable<LiveTrade | null> = this._latest.asObservable();
  readonly connected$;

  private readonly subs = new Subscription();
  private markPrice: number | null = null;

  constructor(private readonly ws: DashboardWsService, private readonly clock: ClockService) {
    this.connected$ = ws.connected$;
    this.subs.add(ws.signals$.subscribe((p) => this.upsert(p)));
    this.subs.add(ws.updates$.subscribe((p) => this.applyUpdate(p)));
    this.subs.add(ws.closes$.subscribe((p) => this.applyClose(p)));
    this.subs.add(ws.layers$.subscribe((p) => {
      if (typeof p.price === 'number' && isFinite(p.price)) {
        this.markPrice = p.price;
        this.recompute();
      }
    }));
    this.subs.add(this.clock.tick$.subscribe(() => this.recompute()));
  }

  ngOnDestroy(): void {
    this.subs.unsubscribe();
  }

  get currentLiveTrades(): LiveTrade[] {
    return this._liveTrades.value;
  }

  private upsert(p: SignalPayload): void {
    const tier = (p.signal_tier || 'SCALP').toUpperCase() as LiveTrade['signal_tier'];
    const direction = (p.direction || 'LONG').toUpperCase() as LiveTrade['direction'];
    const durationS =
      typeof p.trade_duration_s === 'number'
        ? p.trade_duration_s
        : (TIER_FALLBACK_S[tier] ?? 180);
    const emittedParsed = p.emitted_at ? Date.parse(p.emitted_at) : Date.now();
    const now = Date.now();

    const trade: LiveTrade = {
      id: p.id,
      pair: p.pair,
      direction,
      signal_tier: tier,
      score: p.score ?? 0,
      entry: p.entry,
      tp: p.tp ?? null,
      sl: p.sl,
      amount_usdt: p.amount_usdt,
      brain_mode: p.brain_mode,
      exchange_mode: p.exchange_mode,
      ob_imbalance: p.ob_imbalance,
      tick_momentum: p.tick_momentum,
      emittedAtMs: isNaN(emittedParsed) ? now : emittedParsed,
      receivedAtMs: now,
      durationMs: durationS * 1000,
      remainingMs: durationS * 1000,
      progressPct: 100,
      isStale: false,
      staleSinceMs: null,
    };

    if (!this.trades.has(p.id)) {
      this.feedOrder.push(p.id);
    }
    this.trades.set(p.id, trade);

    while (this.feedOrder.length > FEED_MAX) {
      const evicted = this.feedOrder.shift();
      if (evicted !== undefined) this.trades.delete(evicted);
    }

    this._latest.next(trade);
    this.recompute();
  }

  private applyUpdate(p: TradeUpdatePayload): void {
    const t = this.trades.get(p.id);
    if (!t) return;
    let dirty = false;
    if (typeof p.sl === 'number' && p.sl !== t.sl) { t.sl = p.sl; dirty = true; }
    if (p.tp !== undefined && p.tp !== t.tp) { t.tp = p.tp; dirty = true; }
    if (typeof p.trail_active === 'boolean' && p.trail_active !== t.trail_active) {
      t.trail_active = p.trail_active;
      dirty = true;
    }
    if (dirty) this.recompute();
  }

  private applyClose(p: TradeClosePayload): void {
    const t = this.trades.get(p.id);
    if (!t) return;
    const now = Date.now();
    t.isStale = true;
    t.remainingMs = 0;
    t.progressPct = 0;
    t.staleSinceMs = t.staleSinceMs ?? now;
    t.closeStatus = p.status;
    t.realized_pnl_usdt = p.realized_pnl_usdt;
    this.recompute();
  }

  private recompute(): void {
    const now = Date.now();
    const evicting: number[] = [];

    for (const t of this.trades.values()) {
      if (!t.isStale) {
        const elapsed = now - t.receivedAtMs;
        const newRemaining = Math.max(0, t.durationMs - elapsed);
        t.remainingMs = newRemaining;
        t.progressPct = Math.max(0, Math.min(100, (newRemaining / t.durationMs) * 100));
        if (newRemaining <= 0) {
          t.isStale = true;
          t.staleSinceMs = now;
        }
      }
      if (!t.isStale && this.markPrice !== null && t.entry > 0) {
        const dirSign = t.direction === 'LONG' ? 1 : -1;
        const pct = ((this.markPrice - t.entry) / t.entry) * dirSign;
        t.live_pnl_pct = pct;
        t.live_pnl_usdt = typeof t.amount_usdt === 'number' ? pct * t.amount_usdt : null;
      }
      if (t.isStale && t.staleSinceMs !== null && now - t.staleSinceMs > STALE_LINGER_MS) {
        evicting.push(t.id);
      }
    }

    for (const id of evicting) {
      this.trades.delete(id);
      const idx = this.feedOrder.indexOf(id);
      if (idx >= 0) this.feedOrder.splice(idx, 1);
    }

    const ordered = this.feedOrder.map((id) => this.trades.get(id)!).filter(Boolean);
    const active = ordered.filter((t) => !t.isStale).slice(-MAX_ACTIVE);
    const feed = ordered.slice(-FEED_MAX);

    this._liveTrades.next(active);
    this._feed.next(feed);
  }
}
