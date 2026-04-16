import { Component, OnDestroy, OnInit, ChangeDetectorRef, ChangeDetectionStrategy } from '@angular/core';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-logs',
  standalone: true,
  imports: [CommonModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="panel-header" style="background-color: transparent">
      <span>System Logs</span>
      <span class="ws-status" [class.connected]="wsConnected">{{ wsConnected ? '● LIVE' : '● OFFLINE' }}</span>
    </div>
    <div class="terminal" #terminal>
      @for (log of logs; track $index) {
        <pre>{{ log }}</pre>
      }
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; height: 100%; width: 100%; }
    .panel-header { display: flex; justify-content: space-between; align-items: center; }
    .ws-status {
      font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; font-weight: 600;
      letter-spacing: 0.5px;
    }
    .ws-status { color: var(--danger); }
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
export class Logs implements OnInit, OnDestroy {
  logs: string[] = ["> Initializing PyProphet Logging Daemon..."];
  wsConnected = false;

  private ws!: WebSocket;
  private reconnectTimer: any = null;
  private reconnectAttempts = 0;
  private maxReconnectDelay = 10000; // Cap at 10 seconds
  private destroyed = false;

  constructor(private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    this.connect();
  }

  ngOnDestroy() {
    this.destroyed = true;
    clearTimeout(this.reconnectTimer);
    if (this.ws) {
      this.ws.close();
    }
  }

  private connect() {
    if (this.destroyed) return;

    console.log(`[LOGS] Connecting to ws://localhost:8000/ws/logs (attempt ${this.reconnectAttempts + 1})...`);
    this.ws = new WebSocket(`ws://localhost:8000/ws/logs`);

    this.ws.onopen = () => {
      console.log('[LOGS] ✅ Connected');
      this.wsConnected = true;
      this.reconnectAttempts = 0; // Reset backoff on successful connection
      this.logs.push('> Connected to PyProphet Logging Daemon.');
      this.cdr.detectChanges();
      this.scrollToBottom();
    };

    this.ws.onmessage = (event) => {
      this.scrollToBottom();
      const msg = event.data;
      this.logs.push(msg.trim());

      // Keep buffer manageable (last 200 lines max for ultra-fast rendering)
      if (this.logs.length > 200) {
        this.logs.splice(0, this.logs.length - 100);
      }
      this.cdr.detectChanges();
      this.scrollToBottom();
    };

    this.ws.onerror = (error) => {
      console.error('[LOGS] ❌ WebSocket error:', error);
    };

    this.ws.onclose = (event) => {
      console.log(`[LOGS] WebSocket closed. Code: ${event.code}, Clean: ${event.wasClean}`);
      this.wsConnected = false;

      // Auto-reconnect with exponential backoff (1s, 2s, 4s, 8s, 10s cap)
      if (!this.destroyed) {
        const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), this.maxReconnectDelay);
        this.reconnectAttempts++;
        this.logs.push(`> [Connection lost. Reconnecting in ${delay / 1000}s...]`);
        this.cdr.detectChanges();
        this.scrollToBottom();

        this.reconnectTimer = setTimeout(() => this.connect(), delay);
      }
    };
  }

  private scrollToBottom(force: boolean = false) {
    setTimeout(() => {
      const el = document.querySelector('.terminal');
      if (el) {
        const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
        if (distanceFromBottom < 100 || force) {
          el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
        }
      }
    }, 50);
  }
}
