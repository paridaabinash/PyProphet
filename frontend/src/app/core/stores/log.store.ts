import { Injectable, OnDestroy } from '@angular/core';
import { BehaviorSubject, Observable, Subscription } from 'rxjs';
import { LogsWsService } from '../ws/logs-ws.service';

const LOG_MAX = 200;
const LOG_KEEP_AFTER_TRIM = 100;
const INITIAL: string[] = ['> Initializing PyProphet Logging Daemon...'];

@Injectable({ providedIn: 'root' })
export class LogStore implements OnDestroy {
  private buffer: string[] = [...INITIAL];
  private readonly _lines = new BehaviorSubject<string[]>([...INITIAL]);

  readonly lines$: Observable<string[]> = this._lines.asObservable();
  readonly connected$;

  private readonly subs = new Subscription();

  constructor(private readonly ws: LogsWsService) {
    this.connected$ = ws.connected$;
    this.subs.add(
      ws.connected$.subscribe((isOpen) => {
        if (isOpen) this.append('> Connected to PyProphet Logging Daemon.');
        else this.append('> [Connection lost. Reconnecting...]');
      }),
    );
    this.subs.add(ws.lines$.subscribe((line) => this.append(line)));
  }

  ngOnDestroy(): void {
    this.subs.unsubscribe();
  }

  private append(line: string): void {
    this.buffer.push(line);
    if (this.buffer.length > LOG_MAX) {
      this.buffer = this.buffer.slice(-LOG_KEEP_AFTER_TRIM);
    }
    this._lines.next([...this.buffer]);
  }
}
