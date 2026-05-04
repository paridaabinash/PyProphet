import { Injectable } from '@angular/core';
import { Observable, interval, map, share } from 'rxjs';

@Injectable({ providedIn: 'root' })
export class ClockService {
  readonly tick$: Observable<number> = interval(1000).pipe(
    map(() => Date.now()),
    share(),
  );
}
