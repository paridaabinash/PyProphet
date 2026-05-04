import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Chart } from './chart/chart';
import { Chat } from './chat/chat';
import { Logs } from './logs/logs';
import { ModeControl } from './mode-control/mode-control';
import { Trades } from './trades/trades';
import { Backtest } from './backtest/backtest';
import { AngularSplitModule } from 'angular-split';
import { SignalStore } from './core/stores/signal.store';
import { LogStore } from './core/stores/log.store';
import { ModeStore } from './core/stores/mode.store';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, Chart, Chat, Logs, ModeControl, Trades, Backtest, AngularSplitModule],
  templateUrl: './app.html',
  styleUrl: './app.css'
})
export class App {
  title = 'Project Oracle';
  activeView: 'chart' | 'trades' | 'backtest' = 'chart';

  // Eager-inject the root stores so their WebSockets open at app start and their
  // caches survive tab switches.
  constructor(
    _signals: SignalStore,
    _logs: LogStore,
    _mode: ModeStore,
  ) {}
}
