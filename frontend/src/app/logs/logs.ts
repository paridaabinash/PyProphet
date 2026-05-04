import { Component, OnDestroy, OnInit, ChangeDetectorRef, ChangeDetectionStrategy, ViewChild, ElementRef, AfterViewChecked } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Subscription } from 'rxjs';
import { LogStore } from '../core/stores/log.store';

@Component({
  selector: 'app-logs',
  standalone: true,
  imports: [CommonModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="panel-header">
      <span>System Logs</span>
      <span class="ws-status" [class.connected]="wsConnected">{{ wsConnected ? '● LIVE' : '● OFFLINE' }}</span>
    </div>
    <div class="terminal" #terminal>
      @for (log of logs; track $index) {
        <pre>{{ shiftToIst(log) }}</pre>
      }
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; height: 100%; width: 100%; background: var(--bg-primary); }
    .panel-header {
      display: flex; justify-content: space-between; align-items: center;
      padding: 6px 12px; background: var(--bg-secondary);
      border-bottom: 1px solid var(--border-color);
      color: var(--text-primary); font-size: 0.75rem;
    }
    .ws-status {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      letter-spacing: 0.5px; color: var(--danger);
    }
    .ws-status.connected { color: var(--success); }
    .terminal {
      flex-grow: 1; padding: 8px 12px; overflow-y: auto;
      background-color: var(--bg-primary); color: #94a3b8;
      font-family: 'JetBrains Mono', 'Consolas', monospace; font-size: 0.72rem;
      line-height: 1.5;
    }
    pre { margin: 0; white-space: pre-wrap; word-wrap: break-word; }
  `]
})
export class Logs implements OnInit, OnDestroy, AfterViewChecked {
  @ViewChild('terminal') terminalRef!: ElementRef<HTMLElement>;

  logs: string[] = [];
  wsConnected = false;

  private subs = new Subscription();
  private pendingScroll = false;
  private prevLength = 0;

  constructor(private store: LogStore, private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    this.subs.add(this.store.lines$.subscribe((lines) => {
      this.logs = lines;
      if (lines.length !== this.prevLength) {
        this.prevLength = lines.length;
        this.pendingScroll = true;
      }
      this.cdr.markForCheck();
    }));
    this.subs.add(this.store.connected$.subscribe((c) => {
      this.wsConnected = c;
      this.cdr.markForCheck();
    }));
  }

  ngAfterViewChecked() {
    if (this.pendingScroll && this.terminalRef) {
      const el = this.terminalRef.nativeElement;
      el.scrollTop = el.scrollHeight;
      this.pendingScroll = false;
    }
  }

  ngOnDestroy() {
    this.subs.unsubscribe();
  }

  // Backend logs prepend `[HH:MM:SS]` in container time (UTC). Rewrite that
  // prefix to IST so it matches the user's wall clock.
  shiftToIst(line: string): string {
    return line.replace(/^\[(\d{2}):(\d{2}):(\d{2})\]/, (_, h, m, s) => {
      const total = ((+h * 3600 + +m * 60 + +s) + 5 * 3600 + 30 * 60) % 86400;
      const hh = Math.floor(total / 3600);
      const mm = Math.floor((total % 3600) / 60);
      const ss = total % 60;
      const pad = (n: number) => n.toString().padStart(2, '0');
      return `[${pad(hh)}:${pad(mm)}:${pad(ss)}]`;
    });
  }
}
