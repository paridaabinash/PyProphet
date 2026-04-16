import { Component, OnInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-chat',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="panel-header">
      <span>Signal Feed</span>
      <span class="signal-count" *ngIf="messages.length">{{ messages.length }} signals</span>
    </div>
    <div class="chat-feed" #feed>
      <!-- Empty state -->
      <div class="empty-state" *ngIf="messages.length === 0">
        <div class="empty-icon">&#x25CE;</div>
        <div>Waiting for signals...</div>
        <div class="empty-sub">Engine scoring every 2s</div>
      </div>

      <!-- Signal cards -->
      <div class="signal-card" *ngFor="let msg of messages" [ngClass]="msg.direction?.toLowerCase()">
        <!-- Card Header -->
        <div class="card-header">
          <div class="card-left">
            <span class="direction-badge" [ngClass]="msg.direction?.toLowerCase()">
              {{ msg.direction }}
            </span>
            <span class="pair-name">{{ msg.pair }}</span>
            <span *ngIf="msg.signal_tier" class="tier-badge" [ngClass]="msg.signal_tier?.toLowerCase()">
              {{ msg.signal_tier }}
            </span>
          </div>
          <div class="score-display">
            <span class="score-value" [ngClass]="msg.score >= 75 ? 'high' : 'mid'">{{ msg.score }}</span>
            <span class="score-label">/100</span>
          </div>
        </div>

        <!-- Price Levels -->
        <div class="price-grid">
          <div class="price-item">
            <span class="price-label">ENTRY</span>
            <span class="price-value">\${{ msg.entry | number:'1.2-2' }}</span>
          </div>
          <div class="price-item tp">
            <span class="price-label">TP</span>
            <span class="price-value">\${{ msg.tp | number:'1.2-2' }}</span>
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

        <!-- OB Imbalance Gauge -->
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

        <!-- Tick Momentum -->
        <div *ngIf="msg.tick_momentum !== undefined" class="metric-row">
          <span class="metric-label">TICK MOMENTUM</span>
          <span class="metric-value">{{ msg.tick_momentum | number:'1.1-1' }}</span>
        </div>

        <!-- Mode + ID footer -->
        <div class="card-footer">
          <span *ngIf="msg.brain_mode" class="mode-tag">{{ msg.brain_mode }}/{{ msg.exchange_mode }}</span>
          <span class="signal-id">#{{ msg.id }}</span>
        </div>
      </div>
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; height: 100%; width: 100%; }
    .chat-feed {
      flex-grow: 1; padding: 8px; overflow-y: auto;
      display: flex; flex-direction: column; gap: 8px;
      background-color: var(--bg-primary);
    }
    .signal-count {
      font-family: 'JetBrains Mono', monospace; font-size: 0.65rem; color: var(--text-muted);
    }

    /* Empty state */
    .empty-state {
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      height: 100%; color: var(--text-muted); font-size: 0.85rem; gap: 4px;
    }
    .empty-icon { font-size: 2rem; opacity: 0.3; }
    .empty-sub { font-size: 0.7rem; opacity: 0.5; }

    /* Signal card */
    .signal-card {
      background: var(--bg-card); border-radius: 6px; padding: 10px 12px;
      border-left: 3px solid var(--border-color);
      animation: slideIn 0.25s ease-out;
    }
    .signal-card.long { border-left-color: var(--success); }
    .signal-card.short { border-left-color: var(--danger); }

    /* Card header */
    .card-header {
      display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;
    }
    .card-left { display: flex; align-items: center; gap: 6px; }
    .direction-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.65rem; font-weight: 700;
      padding: 2px 8px; border-radius: 3px; letter-spacing: 0.5px;
    }
    .direction-badge.long { background: var(--success-dim); color: var(--success); }
    .direction-badge.short { background: var(--danger-dim); color: var(--danger); }
    .pair-name { font-size: 0.8rem; font-weight: 600; color: var(--text-primary); }
    .tier-badge {
      font-family: 'JetBrains Mono', monospace; font-size: 0.55rem; font-weight: 700;
      padding: 1px 6px; border-radius: 3px; letter-spacing: 0.5px;
    }
    .tier-badge.strong { background: var(--tier-strong-bg); color: var(--tier-strong); }
    .tier-badge.scalp { background: var(--tier-scalp-bg); color: var(--tier-scalp); }
    .tier-badge.extended { background: #1b3a2a; color: #00E676; }

    /* Score */
    .score-display { display: flex; align-items: baseline; }
    .score-value {
      font-family: 'JetBrains Mono', monospace; font-size: 1.1rem; font-weight: 700; color: var(--text-secondary);
    }
    .score-value.high { color: var(--success); }
    .score-value.mid { color: var(--tier-scalp); }
    .score-label { font-size: 0.6rem; color: var(--text-muted); margin-left: 2px; }

    /* Price grid */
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
      color: var(--text-primary); font-weight: 500;
    }
    .price-item.tp .price-value { color: var(--success); }
    .price-item.sl .price-value { color: var(--danger); }

    /* Metrics */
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

    /* OB Gauge */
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

    /* Footer */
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
  messages: any[] = [];
  private boundHandler: any;

  constructor(private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    this.boundHandler = this.onSignal.bind(this);
    window.addEventListener('pyprophet-signal', this.boundHandler);
  }

  ngOnDestroy() {
    window.removeEventListener('pyprophet-signal', this.boundHandler);
  }

  private onSignal(event: any) {
    this.messages.push(event.detail);
    this.cdr.detectChanges();

    setTimeout(() => {
      const feedEl = document.querySelector('.chat-feed');
      if (feedEl) feedEl.scrollTop = feedEl.scrollHeight;
    }, 100);
  }
}
