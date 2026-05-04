import { Injectable, OnDestroy } from '@angular/core';
import { Observable, Subject } from 'rxjs';
import { ReconnectingWebSocket } from './reconnecting-websocket';

@Injectable({ providedIn: 'root' })
export class LogsWsService implements OnDestroy {
  private readonly rws = new ReconnectingWebSocket('ws://localhost:8000/ws/logs');

  private readonly _lines = new Subject<string>();
  readonly lines$: Observable<string> = this._lines.asObservable();
  readonly connected$ = this.rws.connected$;

  constructor() {
    this.rws.messages$.subscribe((msg) => {
      const line = typeof msg === 'string' ? msg : JSON.stringify(msg);
      this._lines.next(line.trim());
    });
    this.rws.connect();
  }

  ngOnDestroy(): void {
    this.rws.destroy();
  }
}
