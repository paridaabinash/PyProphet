import { Component, OnInit, OnDestroy, ChangeDetectionStrategy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Subscription } from 'rxjs';
import { ModeStore, ModeState } from '../core/stores/mode.store';

@Component({
  selector: 'app-mode-control',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="mode-bar">
      <!-- Left: Logo + Mode Status -->
      <div class="mode-bar-left">
        <span class="logo">ORACLE</span>
        <span class="mode-namespace" *ngIf="state">
          {{ state.brain_mode }}_{{ state.exchange_mode }}
        </span>
      </div>

      <!-- Center: Brain Mode Toggle -->
      <div class="mode-group">
        <span class="mode-label">BRAIN</span>
        <div class="toggle-group">
          <button *ngFor="let mode of brainModes"
            class="toggle-btn"
            [class.active]="state?.brain_mode === mode.id"
            [ngClass]="'brain-' + mode.id"
            (click)="switchBrain(mode.id)">
            {{ mode.label }}
          </button>
        </div>
      </div>

      <!-- Center-Right: Exchange Mode Toggle -->
      <div class="mode-group">
        <span class="mode-label">EXCHANGE</span>
        <div class="toggle-group">
          <button *ngFor="let mode of exchangeModes"
            class="toggle-btn"
            [class.active]="state?.exchange_mode === mode.id"
            [ngClass]="'exchange-' + mode.id"
            (click)="switchExchange(mode.id)">
            <span class="pulse-dot" [ngClass]="mode.id"></span>
            {{ mode.label }}
          </button>
        </div>
      </div>

      <!-- Right: Connection Status -->
      <div class="mode-bar-right">
        <span class="status-indicator" [class.error]="error">
          {{ error || 'READY' }}
        </span>
      </div>
    </div>
  `,
  styles: [`
    :host { display: block; width: 100%; }
    .mode-bar {
      display: flex; align-items: center; justify-content: space-between;
      padding: 6px 16px; gap: 24px;
      background: var(--bg-secondary); border-bottom: 1px solid var(--border-color);
      min-height: 40px;
    }
    .mode-bar-left { display: flex; align-items: center; gap: 12px; }
    .logo {
      font-family: 'JetBrains Mono', monospace; font-weight: 700; font-size: 0.85rem;
      color: var(--accent); letter-spacing: 2px;
    }
    .mode-namespace {
      font-family: 'JetBrains Mono', monospace; font-size: 0.7rem;
      color: var(--text-muted); padding: 2px 8px;
      background: var(--bg-input); border-radius: 4px; border: 1px solid var(--border-color);
    }
    .mode-group { display: flex; align-items: center; gap: 8px; }
    .mode-label {
      font-size: 0.6rem; font-weight: 700; letter-spacing: 1.5px;
      color: var(--text-muted); text-transform: uppercase;
    }
    .toggle-group { display: flex; gap: 2px; }
    .toggle-btn {
      font-family: 'Inter', sans-serif; font-size: 0.7rem; font-weight: 600;
      padding: 4px 12px; border-radius: 4px; cursor: pointer;
      background: transparent; border: 1px solid var(--border-color);
      color: var(--text-secondary); transition: all 0.15s ease;
      text-transform: uppercase; letter-spacing: 0.5px;
    }
    .toggle-btn:hover:not(.disabled) { background: var(--bg-hover); border-color: var(--border-active); }
    .toggle-btn.active.brain-pandas { background: var(--success-dim); border-color: var(--mode-pandas); color: var(--mode-pandas); }
    .toggle-btn.active.brain-claude { background: rgba(168,85,247,0.12); border-color: var(--mode-claude); color: var(--mode-claude); }
    .toggle-btn.active.exchange-testnet { background: var(--warning-dim); border-color: var(--mode-testnet); color: var(--mode-testnet); }
    .toggle-btn.active.exchange-live { background: var(--danger-dim); border-color: var(--mode-live); color: var(--mode-live); }
    .toggle-btn.disabled { opacity: 0.3; cursor: not-allowed; text-decoration: line-through; }
    .pulse-dot {
      display: inline-block; width: 6px; height: 6px; border-radius: 50%; margin-right: 4px;
    }
    .pulse-dot.testnet { background: var(--mode-testnet); }
    .pulse-dot.live { background: var(--mode-live); animation: pulse 1.5s infinite; }
    @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.4; } }
    .mode-bar-right { display: flex; align-items: center; }
    .status-indicator {
      font-family: 'JetBrains Mono', monospace; font-size: 0.65rem;
      color: var(--success); letter-spacing: 0.5px;
    }
    .status-indicator.error { color: var(--danger); }
  `],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ModeControl implements OnInit, OnDestroy {
  state: ModeState | null = null;
  error: string = '';

  brainModes = [
    { id: 'pandas', label: 'Pandas/TA' },
    { id: 'claude', label: 'Claude AI' },
  ];

  exchangeModes = [
    { id: 'testnet', label: 'Testnet' },
    { id: 'live', label: 'Live' },
  ];

  private subs = new Subscription();

  constructor(private mode: ModeStore, private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    this.subs.add(this.mode.state$.subscribe((s) => { this.state = s; this.cdr.markForCheck(); }));
    this.subs.add(this.mode.error$.subscribe((e) => { this.error = e; this.cdr.markForCheck(); }));
  }

  ngOnDestroy() { this.subs.unsubscribe(); }

  switchBrain(brain: string) {
    this.mode.setMode(brain, this.state?.exchange_mode || 'testnet');
  }

  switchExchange(exchange: string) {
    const brain = this.state?.brain_mode || 'pandas';
    this.mode.setMode(brain, exchange);
  }
}
