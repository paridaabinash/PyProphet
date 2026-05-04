import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';
import { ApiClient } from '../http/api-client';

export interface ReportFilter {
  fromTs?: string;
  toTs?: string;
  brain: 'pandas' | 'claude';
  exchange: 'testnet' | 'live';
}

export interface BacktestState {
  report: any | null;
  staticConfig: { raw: string; snapshot: Record<string, any> } | null;
  staticPlan: { available: boolean; content: string } | null;
  filter: ReportFilter;
  loading: boolean;
  error: string | null;
  loadedAt: number;
}

const DEFAULT_FILTER: ReportFilter = {
  fromTs: undefined,
  toTs: undefined,
  brain: 'pandas',
  exchange: 'testnet',
};

const EMPTY: BacktestState = {
  report: null,
  staticConfig: null,
  staticPlan: null,
  filter: DEFAULT_FILTER,
  loading: false,
  error: null,
  loadedAt: 0,
};

@Injectable({ providedIn: 'root' })
export class BacktestStore {
  private readonly _state = new BehaviorSubject<BacktestState>(EMPTY);
  readonly state$: Observable<BacktestState> = this._state.asObservable();

  constructor(private readonly api: ApiClient) {}

  get current(): BacktestState { return this._state.value; }

  setFilter(patch: Partial<ReportFilter>) {
    const filter = { ...this._state.value.filter, ...patch };
    this._state.next({ ...this._state.value, filter });
  }

  async ensureLoaded(): Promise<void> {
    if (this._state.value.loadedAt > 0 || this._state.value.loading) return;
    await this.refreshAll();
  }

  async refreshAll(): Promise<void> {
    await Promise.all([
      this.refreshReport(),
      this.refreshStaticConfig(),
      this.refreshStaticPlan(),
    ]);
  }

  async refreshReport(): Promise<void> {
    const cur = this._state.value;
    this._state.next({ ...cur, loading: true, error: null });
    try {
      const f = cur.filter;
      const params = new URLSearchParams();
      if (f.fromTs) params.set('from_ts', f.fromTs);
      if (f.toTs) params.set('to_ts', f.toTs);
      params.set('brain', f.brain);
      params.set('exchange', f.exchange);
      const report = await this.api.get<any>(`/api/backtest/v2/report?${params.toString()}`);
      this._state.next({
        ...this._state.value,
        report,
        loading: false,
        loadedAt: Date.now(),
      });
    } catch (e: any) {
      this._state.next({
        ...this._state.value,
        loading: false,
        error: e?.message || 'Report load failed',
      });
    }
  }

  async refreshStaticConfig(): Promise<void> {
    try {
      const staticConfig = await this.api.get<any>('/api/backtest/v2/static/config');
      this._state.next({ ...this._state.value, staticConfig });
    } catch (e: any) {
      this._state.next({ ...this._state.value, error: e?.message || 'Config load failed' });
    }
  }

  async refreshStaticPlan(): Promise<void> {
    try {
      const staticPlan = await this.api.get<any>('/api/backtest/v2/static/plan');
      this._state.next({ ...this._state.value, staticPlan });
    } catch (e: any) {
      this._state.next({ ...this._state.value, error: e?.message || 'Plan load failed' });
    }
  }
}
