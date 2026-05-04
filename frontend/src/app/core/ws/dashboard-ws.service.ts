import { Injectable, OnDestroy } from '@angular/core';
import { Observable, Subject } from 'rxjs';
import { ReconnectingWebSocket } from './reconnecting-websocket';

export interface SignalPayload {
  id: number;
  pair: string;
  direction: 'LONG' | 'SHORT' | string;
  score: number;
  entry: number;
  tp: number | null;
  sl: number;
  signal_tier: 'EXTENDED' | 'STRONG' | 'SCALP' | string;
  exit_strategy?: string;
  brain_mode?: string;
  exchange_mode?: string;
  amount_usdt?: number;
  quantity?: number;
  trade_duration_s: number;
  emitted_at: string;
  ob_imbalance?: number;
  tick_momentum?: number;
}

export interface LayerPayload {
  type: 'layer_update';
  price: number;
  timestamp: number;
  liq_zones?: {
    buy_side: number[];
    sell_side: number[];
    nearest_below?: number;
    nearest_above?: number;
  };
}

export interface TradeClosePayload {
  type: 'trade_close';
  id: number;
  status: string;
  close_price: number;
  closed_at: string;
  realized_pnl_usdt: number | null;
  fee_usdt: number | null;
  reason?: string | null;
}

export interface TradeUpdatePayload {
  type: 'trade_update';
  id: number;
  sl?: number;
  tp?: number | null;
  trail_active?: boolean;
}

@Injectable({ providedIn: 'root' })
export class DashboardWsService implements OnDestroy {
  private readonly rws = new ReconnectingWebSocket('ws://localhost:8000/ws/dashboard');

  private readonly _signals = new Subject<SignalPayload>();
  private readonly _layers = new Subject<LayerPayload>();
  private readonly _closes = new Subject<TradeClosePayload>();
  private readonly _updates = new Subject<TradeUpdatePayload>();

  readonly signals$: Observable<SignalPayload> = this._signals.asObservable();
  readonly layers$: Observable<LayerPayload> = this._layers.asObservable();
  readonly closes$: Observable<TradeClosePayload> = this._closes.asObservable();
  readonly updates$: Observable<TradeUpdatePayload> = this._updates.asObservable();
  readonly connected$ = this.rws.connected$;

  constructor() {
    this.rws.messages$.subscribe((msg) => this.dispatch(msg));
    this.rws.connect();
  }

  ngOnDestroy(): void {
    this.rws.destroy();
  }

  private dispatch(msg: any): void {
    if (msg == null || typeof msg !== 'object') return;
    switch (msg.type) {
      case 'layer_update':
        this._layers.next(msg as LayerPayload);
        return;
      case 'trade_close':
        this._closes.next(msg as TradeClosePayload);
        return;
      case 'trade_update':
        this._updates.next(msg as TradeUpdatePayload);
        return;
      case 'indicator_update':
        return;
      default:
        if (typeof msg.id === 'number' && typeof msg.entry === 'number') {
          this._signals.next(msg as SignalPayload);
        }
        return;
    }
  }
}
