import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';
import { ApiClient } from '../http/api-client';

export type BrainMode = 'pandas' | 'claude';
export type ExchangeMode = 'testnet' | 'live';

export interface ModeState {
  brain_mode: BrainMode | string;
  exchange_mode: ExchangeMode | string;
  valid_brain_modes: string[];
  valid_exchange_modes: string[];
}

@Injectable({ providedIn: 'root' })
export class ModeStore {
  private readonly _state = new BehaviorSubject<ModeState | null>(null);
  private readonly _error = new BehaviorSubject<string>('');
  private loading = false;

  readonly state$: Observable<ModeState | null> = this._state.asObservable();
  readonly error$: Observable<string> = this._error.asObservable();

  constructor(private readonly api: ApiClient) {
    this.refresh();
  }

  get current(): ModeState | null {
    return this._state.value;
  }

  async refresh(): Promise<void> {
    if (this.loading) return;
    this.loading = true;
    try {
      const state = await this.api.get<ModeState>('/api/mode');
      this._state.next(state);
      this._error.next('');
    } catch {
      this._error.next('DISCONNECTED');
    } finally {
      this.loading = false;
    }
  }

  async setMode(brain: string, exchange: string): Promise<void> {
    try {
      const state = await this.api.patch<ModeState>('/api/mode', {
        brain_mode: brain,
        exchange_mode: exchange,
      });
      this._state.next(state);
      this._error.next('');
    } catch (e: any) {
      this._error.next(e?.message || 'SWITCH FAILED');
      setTimeout(() => this._error.next(''), 3000);
    }
  }
}
