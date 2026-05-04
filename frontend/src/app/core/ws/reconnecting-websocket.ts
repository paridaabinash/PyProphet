import { BehaviorSubject, Observable, Subject } from 'rxjs';

export class ReconnectingWebSocket {
  private ws: WebSocket | null = null;
  private reconnectTimer: any = null;
  private destroyed = false;
  private attempts = 0;
  private readonly maxDelayMs = 10_000;

  private readonly _messages = new Subject<unknown>();
  private readonly _connected = new BehaviorSubject<boolean>(false);

  readonly messages$: Observable<unknown> = this._messages.asObservable();
  readonly connected$: Observable<boolean> = this._connected.asObservable();

  constructor(private readonly url: string) {}

  connect(): void {
    if (this.destroyed) return;
    try {
      this.ws = new WebSocket(this.url);
      this.ws.onopen = () => {
        this.attempts = 0;
        this._connected.next(true);
      };
      this.ws.onmessage = (ev) => {
        const raw = ev.data;
        let parsed: unknown = raw;
        if (typeof raw === 'string') {
          try { parsed = JSON.parse(raw); } catch { parsed = raw; }
        }
        this._messages.next(parsed);
      };
      this.ws.onerror = () => { /* close handler will reconnect */ };
      this.ws.onclose = () => {
        this._connected.next(false);
        if (this.destroyed) return;
        const delay = Math.min(1000 * Math.pow(2, this.attempts), this.maxDelayMs);
        this.attempts++;
        this.reconnectTimer = setTimeout(() => this.connect(), delay);
      };
    } catch {
      this._connected.next(false);
    }
  }

  destroy(): void {
    this.destroyed = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    if (this.ws) this.ws.close();
  }
}
