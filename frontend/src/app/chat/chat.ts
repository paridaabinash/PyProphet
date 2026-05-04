import {
  Component,
  OnInit,
  OnDestroy,
  ChangeDetectionStrategy,
  ChangeDetectorRef,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { Subscription } from 'rxjs';
import { SignalStore, LiveTrade } from '../core/stores/signal.store';

@Component({
  selector: 'app-chat',
  standalone: true,
  imports: [CommonModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="panel-header">
      <span>Signal Feed</span>
      <span class="signal-count" *ngIf="items.length">{{ items.length }} signals</span>
    </div>
    <div class="chat-feed" #feed>
      <div class="empty-state" *ngIf="items.length === 0">
        <div class="empty-icon">&#x25CE;</div>
        <div>Waiting for signals...</div>
        <div class="empty-sub">Engine scoring every 2s</div>
      </div>

      <div class="signal-card" *ngFor="let msg of items; trackBy: trackById" [ngClass]="msg.direction.toLowerCase()">
        <div class="card-header">
          <div class="card-left">
            <span class="direction-badge" [ngClass]="msg.direction.toLowerCase()">{{ msg.direction }}</span>
            <span class="pair-name">{{ msg.pair }}</span>
            <span class="tier-badge" [ngClass]="msg.signal_tier.toLowerCase()">{{ msg.signal_tier }}</span>
          </div>
          <div class="score-display">
            <span class="score-value" [ngClass]="msg.score >= 75 ? 'high' : 'mid'">{{ msg.score }}</span>
            <span class="score-label">/100</span>
          </div>
        </div>

        <div class="price-grid">
          <div class="price-item">
            <span class="price-label">ENTRY</span>
            <span class="price-value">\${{ msg.entry | number:'1.2-2' }}</span>
          </div>
          <div class="price-item tp">
            <span class="price-label">TP</span>
            <span class="price-value">{{ msg.tp !== null ? ('$' + (msg.tp | number:'1.2-2')) : 'TRAIL' }}</span>
          </div>
          <div class="price-item sl">
            <span class="price-label">SL</span>
            <span class="price-value">\${{ msg.sl | number:'1.2-2' }}</span>
          </div>
          <div class="price-item" *ngIf="msg.amount_usdt">
            <span class="price-label">SIZE</span>
            <span class="price-value">\${{ msg.amount_usdt | number:'1.0-0' }}</span>
          </div>
        </div>

        <div class="metric-row pnl-row" *ngIf="getPnlUsdt(msg) !== null || getPnlPct(msg) !== null">
          <span class="metric-label">{{ msg.isStale ? 'REALIZED PNL' : 'PNL' }}</span>
          <span class="metric-value pnl-value" [ngClass]="(getPnlUsdt(msg) ?? getPnlPct(msg) ?? 0) >= 0 ? 'bullish' : 'bearish'">
            <ng-container *ngIf="getPnlUsdt(msg) !== null">
              {{ (getPnlUsdt(msg)! >= 0 ? '+' : '') }}{{ getPnlUsdt(msg) | number:'1.2-2' }} USDT
            </ng-container>
            <span *ngIf="getPnlPct(msg) !== null" class="pnl-pct">
              ({{ getPnlPct(msg)! >= 0 ? '+' : '' }}{{ (getPnlPct(msg)! * 100) | number:'1.2-2' }}%)
            </span>
          </span>
        </div>

        <div *ngIf="msg.ob_imbalance !== undefined" class="metric-row">
          <span class="metric-label">OB IMBALANCE</span>
          <div class="ob-gauge">
            <div class="ob-track">
              <div class="ob-fill"
                [style.width.%]="((msg.ob_imbalance + 1) / 2) * 100"
                [ngClass]="msg.ob_imbalance >= 0 ? 'bullish' : 'bearish'">
              </div>
              <div class="ob-center-line"></div>
            </div>
            <span class="metric-value" [ngClass]="msg.ob_imbalance >= 0 ? 'bullish' : 'bearish'">
              {{ msg.ob_imbalance >= 0 ? '+' : '' }}{{ msg.ob_imbalance | number:'1.3-3' }}
            </span>
          </div>
        </div>

        <div *ngIf="msg.tick_momentum !== undefined" class="metric-row">
          <span class="metric-label">TICK MOMENTUM</span>
          <span class="metric-value">{{ msg.tick_momentum | number:'1.1-1' }}</span>
        </div>

        <div class="ttl-row">
          <div class="ttl-bar">
            <div class="ttl-bar-fill"
                 [style.width.%]="msg.progressPct"
                 [class.warn]="msg.remainingMs > 0 && msg.remainingMs < 30000"
                 [class.stale]="msg.isStale">
            </div>
          </div>
          <span class="ttl-text"
                [class.warn]="msg.remainingMs > 0 && msg.remainingMs < 30000"
                [class.stale]="msg.isStale">
            {{ msg.isStale ? (msg.closeStatus || 'STALE') : formatTtl(msg.remainingMs) }}
          </span>
        </div>

        <div class="card-footer">
          <span *ngIf="msg.brain_mode" class="mode-tag">{{ msg.brain_mode }}/{{ msg.exchange_mode }}</span>
          <span class="signal-id">#{{ msg.id }}</span>
        </div>
      </div>
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; height: 100%; width: 100%; background: var(--bg-primary); }
    .chat-feed {
      flex-grow: 1; padding: 8px; overflow-y: auto;
      display: flex; flex-direction: column; gap: 8px;
      background-color: var(--bg-primary);
    }
    .signal-count {
      font-family: 'JetBrains Mono', monospace; font-size: 0.65rem; color: var(--text-muted);
    }

    .empty-state {
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      height: 100%; color: var(--text-muted); font-size: 0.85rem; gap: 4px;
    }
    .empty-icon { font-size: 2rem; opacity: 0.3; }
    .empty-sub { font-size: 0.7rem; opacity: 0.5; }

    .signal-card {
      background: var(--bg-card); border-radius: 6px; padding: 10px 12px;
      border-left: 3px solid var(--border-color);
      animation: slideIn 0.25s ease-out;
      color: var(--text-secondary);
    }
    .signal-card.long { border-left-color: var(--success); }
    .signal-card.short { border-left-color: var(--danger); }

    .card-header {
      display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;
    }
    .card-left { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

    .direction-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.65rem; font-weight: 600;
      padding: 2px 8px; border-radius: 3px; letter-spacing: 0.5px;
    }
    .direction-badge.long { background: var(--success-dim); color: var(--success); }
    .direction-badge.short { background: var(--danger-dim); color: var(--danger); }
    .pair-name { font-size: 0.8rem; color: var(--text-primary); }

    .tier-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; font-weight: 600;
      padding: 1px 6px; border-radius: 3px; letter-spacing: 0.5px;
    }
    .tier-badge.strong { background: var(--tier-strong-bg); color: var(--tier-strong); }
    .tier-badge.scalp { background: var(--tier-scalp-bg); color: var(--tier-scalp); }
    .tier-badge.extended { background: #1b3a2a; color: #00E676; }

    .ttl-row {
      display: flex; align-items: center; gap: 8px;
      margin-top: 6px; padding-top: 6px;
      border-top: 1px solid var(--border-color);
    }
    .ttl-bar {
      flex: 1; height: 4px; background: var(--bg-input);
      border-radius: 2px; overflow: hidden;
    }
    .ttl-bar-fill {
      height: 100%; background: var(--success);
      border-radius: 2px; transition: width 0.5s linear;
    }
    .ttl-bar-fill.warn { background: #f59e0b; }
    .ttl-bar-fill.stale { background: #64748b; }
    .ttl-text {
      font-family: 'JetBrains Mono', monospace; font-size: 0.65rem;
      color: var(--text-secondary); font-variant-numeric: tabular-nums;
      min-width: 56px; text-align: right;
    }
    .ttl-text.warn { color: #f59e0b; font-weight: 600; }
    .ttl-text.stale { color: #64748b; }

    .score-display { display: flex; align-items: baseline; }
    .score-value {
      font-family: 'JetBrains Mono', monospace; font-size: 1rem; font-weight: 600; color: var(--text-secondary);
    }
    .score-value.high { color: var(--success); }
    .score-value.mid { color: var(--tier-scalp); }
    .score-label { font-size: 0.6rem; color: var(--text-muted); margin-left: 2px; }

    .price-grid {
      display: grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap: 6px; margin-bottom: 8px;
    }
    .price-item {
      background: var(--bg-input); padding: 4px 8px; border-radius: 4px;
      display: flex; flex-direction: column;
    }
    .price-label {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem;
      color: var(--text-muted); letter-spacing: 1px;
    }
    .price-value {
      font-family: 'JetBrains Mono', monospace; font-size: 0.75rem;
      color: var(--text-primary);
    }
    .price-item.tp .price-value { color: var(--success); }
    .price-item.sl .price-value { color: var(--danger); }

    .metric-row {
      display: flex; justify-content: space-between; align-items: center;
      padding: 3px 0; border-top: 1px solid var(--border-color);
    }
    .metric-label {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem;
      color: var(--text-muted); letter-spacing: 0.5px;
    }
    .metric-value {
      font-family: 'JetBrains Mono', monospace; font-size: 0.7rem;
      color: var(--text-secondary);
    }
    .metric-value.bullish { color: var(--success); }
    .metric-value.bearish { color: var(--danger); }
    .pnl-value { font-size: 0.78rem; font-weight: 600; font-variant-numeric: tabular-nums; }
    .pnl-pct { margin-left: 4px; opacity: 0.75; font-weight: 500; }

    .ob-gauge { display: flex; align-items: center; gap: 8px; flex: 1; margin-left: 12px; }
    .ob-track {
      position: relative; flex: 1; height: 6px;
      background: var(--bg-input); border-radius: 3px; overflow: hidden;
    }
    .ob-fill { height: 100%; border-radius: 3px; transition: width 0.3s ease; }
    .ob-fill.bullish { background: var(--success); }
    .ob-fill.bearish { background: var(--danger); }
    .ob-center-line {
      position: absolute; left: 50%; top: 0; bottom: 0; width: 1px;
      background: var(--text-muted); opacity: 0.3;
    }

    .card-footer {
      display: flex; justify-content: space-between; align-items: center;
      margin-top: 6px; padding-top: 4px; border-top: 1px solid var(--border-color);
    }
    .mode-tag {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem;
      color: var(--text-muted); padding: 1px 6px;
      background: var(--bg-input); border-radius: 3px;
    }
    .signal-id {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; color: var(--text-muted);
    }

    @keyframes slideIn {
      from { opacity: 0; transform: translateY(8px); }
      to { opacity: 1; transform: translateY(0); }
    }
  `]
})
export class Chat implements OnInit, OnDestroy {
  items: LiveTrade[] = [];
  private sub?: Subscription;
  private prevLength = 0;

  constructor(private signals: SignalStore, private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    this.sub = this.signals.feed$.subscribe((feed) => {
      const grew = feed.length > this.prevLength;
      this.prevLength = feed.length;
      this.items = feed;
      this.cdr.markForCheck();
      if (grew) {
        setTimeout(() => {
          const el = document.querySelector('.chat-feed');
          if (el) el.scrollTop = el.scrollHeight;
        }, 50);
      }
    });
  }

  ngOnDestroy() {
    this.sub?.unsubscribe();
  }

  trackById = (_: number, t: LiveTrade) => t.id;

  getPnlUsdt(t: LiveTrade): number | null {
    if (t.isStale) return t.realized_pnl_usdt ?? null;
    return t.live_pnl_usdt ?? null;
  }

  getPnlPct(t: LiveTrade): number | null {
    if (t.isStale) {
      if (t.realized_pnl_usdt != null && t.amount_usdt) return t.realized_pnl_usdt / t.amount_usdt;
      return null;
    }
    return t.live_pnl_pct ?? null;
  }

  formatTtl(ms: number): string {
    const total = Math.max(0, Math.floor(ms / 1000));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return m > 0 ? `${m}m ${s.toString().padStart(2, '0')}s` : `${s}s`;
  }
}
