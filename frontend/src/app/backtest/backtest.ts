import { Component, OnInit, OnDestroy, ChangeDetectionStrategy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Subscription } from 'rxjs';
import { BacktestStore, ReportFilter } from '../core/stores/backtest.store';
import { API_BASE } from '../core/http/api-client';

/**
 * Backtest tab — v2 nine-stage empirical analysis.
 *
 * Renders the composite report from /api/backtest/v2/report and the static
 * reference snapshots (config.py, engagement plan) from the v2 static endpoints.
 */

const COMPONENT_LABELS: Record<string, string> = {
  ob_pressure:      'OB Pressure',
  ob_delta_flow:    'OB Delta Flow',
  tick_aggression:  'Tick Aggression',
  trade_size_skew:  'Trade Size Skew',
  spoof:            'Spoof Penalty',
  liquidation:      'Liquidation',
  sweep:            'Sweep',
};

@Component({
  selector: 'app-backtest',
  standalone: true,
  imports: [CommonModule, FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
<div class="bt-root">

  <!-- ── HEADER + FILTERS ─────────────────────────────────── -->
  <div class="bt-header">
    <span class="bt-title">BACKTEST · V2 NINE-STAGE EMPIRICAL ANALYSIS</span>
    <div class="filter-row">
      <label>From <input type="datetime-local" [(ngModel)]="fromInput"></label>
      <label>To <input type="datetime-local" [(ngModel)]="toInput"></label>
      <label>Brain
        <select [(ngModel)]="brainInput">
          <option value="pandas">pandas</option>
          <option value="claude">claude</option>
        </select>
      </label>
      <label>Exchange
        <select [(ngModel)]="exchangeInput">
          <option value="testnet">testnet</option>
          <option value="live">live</option>
        </select>
      </label>
      <label class="check">
        <input type="checkbox" [(ngModel)]="includeAllSnapshots">
        <span>incl. snapshots_all.csv (Export 2B — Stage 8)</span>
      </label>
      <button class="run-btn" (click)="runReport()" [disabled]="loading || downloading">
        {{ loading ? 'Running…' : '▶ Run Report' }}
      </button>
      <button class="dl-btn" (click)="downloadZip()"
              [disabled]="loading || downloading"
              title="Download analysis_data.zip (trades.csv, snapshots_signals.csv, btcusdt_1m.csv, context.json) per the engagement plan">
        {{ downloading ? 'Building ZIP…' : '⤓ Download ZIP' }}
      </button>
    </div>
  </div>

  <div *ngIf="error" class="error-banner">{{ error }}</div>
  <div *ngIf="exportError" class="error-banner">{{ exportError }}</div>

  <ng-container *ngIf="report">
    <div class="meta-bar">
      <span><strong>Window:</strong> {{ report.meta.window_start | slice:0:16 }} → {{ report.meta.window_end | slice:0:16 }}</span>
      <span><strong>Brain:</strong> {{ report.meta.brain }} / {{ report.meta.exchange }}</span>
      <span><strong>Klines:</strong> {{ report.meta.klines_fetched }}</span>
      <span><strong>Elapsed:</strong> {{ report.meta.elapsed_s }}s</span>
    </div>

    <!-- ── STAGE 1 — Sanity ────────────────────────────────── -->
    <section class="panel" *ngIf="report.stage1 as s1">
      <header class="panel-header st-1">STAGE 1 — SANITY &amp; SAMPLE SIZE</header>
      <div class="panel-body" *ngIf="s1.verdict !== 'NO_DATA'; else noData">
        <div class="kpis">
          <div class="kpi"><span class="v">{{ s1.total_trades }}</span><span class="l">Trades</span></div>
          <div class="kpi"><span class="v">{{ s1.total_snapshots }}</span><span class="l">Snapshots</span></div>
          <div class="kpi"><span class="v">{{ s1.snapshots_with_signal }}</span><span class="l">w/ Signal</span></div>
          <div class="kpi"><span class="v">{{ s1.window_days }}</span><span class="l">Window Days</span></div>
          <div class="kpi"><span class="v">{{ s1.calendar_days_covered }}</span><span class="l">Cal Days Used</span></div>
          <div class="kpi"><span class="v">{{ s1.trades_per_active_hour }}</span><span class="l">Trades / Hr</span></div>
          <div class="kpi" [ngClass]="verdictClass(s1.verdict)">
            <span class="v">{{ s1.verdict }}</span><span class="l">Verdict</span>
          </div>
        </div>
        <div class="kv-grid">
          <div class="kv"><span class="k">By Status:</span><span>{{ s1.by_status | json }}</span></div>
          <div class="kv"><span class="k">By Tier:</span><span>{{ s1.by_tier | json }}</span></div>
          <div class="kv"><span class="k">By Direction:</span><span>{{ s1.by_direction | json }}</span></div>
          <div class="kv" *ngIf="s1.data_quality_flags?.length">
            <span class="k red">Quality Flags:</span>
            <span class="red">{{ s1.data_quality_flags.join(', ') }}</span>
          </div>
          <div class="kv" *ngIf="s1.blocked_stages?.length">
            <span class="k orange">Blocked Stages:</span>
            <span class="orange">{{ s1.blocked_stages.join(', ') }} (insufficient sample)</span>
          </div>
        </div>
      </div>
      <ng-template #noData>
        <div class="empty">{{ s1.message }}</div>
      </ng-template>
    </section>

    <!-- ── STAGE 2 — P&L & Win Rate ───────────────────────── -->
    <section class="panel" *ngIf="report.stage2 && !report.stage2.empty">
      <header class="panel-header st-2">STAGE 2 — P&amp;L &amp; WIN RATE</header>
      <div class="panel-body">
        <div class="kpis">
          <div class="kpi"><span class="v">{{ report.stage2.n_closed }}</span><span class="l">Closed</span></div>
          <div class="kpi green"><span class="v">{{ report.stage2.tp }}</span><span class="l">TP</span></div>
          <div class="kpi red"><span class="v">{{ report.stage2.sl }}</span><span class="l">SL</span></div>
          <div class="kpi"><span class="v">{{ report.stage2.invalidated }}</span><span class="l">Invalidated</span></div>
          <div class="kpi"><span class="v">{{ report.stage2.win_rate_pct }}%</span><span class="l">Win Rate</span></div>
          <div class="kpi" [ngClass]="report.stage2.total_pnl_usdt >= 0 ? 'green' : 'red'">
            <span class="v">{{ report.stage2.total_pnl_usdt }}</span><span class="l">Total PnL USDT</span>
          </div>
          <div class="kpi"><span class="v">{{ report.stage2.profit_factor }}</span><span class="l">Profit Factor</span></div>
          <div class="kpi" [ngClass]="verdictClass(report.stage2.verdict)">
            <span class="v">{{ report.stage2.verdict }}</span><span class="l">Verdict</span>
          </div>
        </div>

        <div class="sub">By Tier</div>
        <table class="t">
          <tr><th>Tier</th><th>n</th><th>TP</th><th>SL</th><th>Win%</th><th>Avg PnL</th><th>Avg Dur s</th></tr>
          <tr *ngFor="let kv of objEntries(report.stage2.by_tier)">
            <td>{{ kv[0] }}</td><td>{{ kv[1].n }}</td><td>{{ kv[1].tp }}</td><td>{{ kv[1].sl }}</td>
            <td>{{ kv[1].win_rate_pct }}%</td><td>{{ kv[1].avg_pnl_usdt }}</td><td>{{ kv[1].avg_duration_s }}</td>
          </tr>
        </table>

        <div class="sub">By Direction</div>
        <table class="t">
          <tr><th>Direction</th><th>n</th><th>TP</th><th>SL</th><th>Win%</th><th>Avg PnL</th></tr>
          <tr *ngFor="let kv of objEntries(report.stage2.by_direction)">
            <td>{{ kv[0] }}</td><td>{{ kv[1].n }}</td><td>{{ kv[1].tp }}</td><td>{{ kv[1].sl }}</td>
            <td>{{ kv[1].win_rate_pct }}%</td><td>{{ kv[1].avg_pnl_usdt }}</td>
          </tr>
        </table>

        <div class="sub">By Score Bucket</div>
        <table class="t">
          <tr><th>Bucket</th><th>n</th><th>TP</th><th>SL</th><th>Win%</th><th>Avg PnL</th></tr>
          <tr *ngFor="let b of report.stage2.by_score_bucket"
              [class.danger]="(b.win_rate_pct ?? 100) < 40"
              [class.good]="(b.win_rate_pct ?? 0) >= 60">
            <td>{{ b.bucket }}</td><td>{{ b.n }}</td><td>{{ b.tp }}</td><td>{{ b.sl }}</td>
            <td>{{ b.win_rate_pct ?? '—' }}{{ b.win_rate_pct !== null ? '%' : '' }}</td>
            <td>{{ b.avg_pnl_usdt ?? '—' }}</td>
          </tr>
        </table>
      </div>
    </section>

    <!-- ── STAGE 3 — Component Delta ──────────────────────── -->
    <section class="panel" *ngIf="report.stage3 && !report.stage3.empty">
      <header class="panel-header st-3">STAGE 3 — COMPONENT DELTA (DUAL-DIRECTION EDGE)</header>
      <div class="panel-body">
        <div class="sub">Per-Component Edge</div>
        <table class="t">
          <tr><th>Component</th><th>Max</th><th>TP avg</th><th>SL avg</th><th>Δ</th><th>Δ% of max</th><th>Verdict</th></tr>
          <tr *ngFor="let c of report.stage3.components"
              [class.danger]="(c.verdict || '').includes('MISLEADING')"
              [class.good]="(c.verdict || '').includes('strong positive') || (c.verdict || '').includes('working')">
            <td>{{ compLabel(c.component) }}</td>
            <td>{{ c.max_pts }}</td>
            <td>{{ c.tp_avg }}</td>
            <td>{{ c.sl_avg }}</td>
            <td [class.green]="c.delta > 0" [class.red]="c.delta < 0">
              {{ c.delta > 0 ? '+' : '' }}{{ c.delta }}
            </td>
            <td>{{ c.delta_pct_of_max }}%</td>
            <td class="verdict">{{ c.verdict }}</td>
          </tr>
        </table>

        <div class="sub">Opposite-Side Asymmetry</div>
        <table class="t">
          <tr><th>Outcome</th><th>n</th><th>Chosen Norm</th><th>Opposite Norm</th><th>Direction Margin</th></tr>
          <tr><td>TP wins</td>
            <td>{{ report.stage3.opposite_side_asymmetry.tp.n }}</td>
            <td>{{ report.stage3.opposite_side_asymmetry.tp.avg_chosen_norm }}</td>
            <td>{{ report.stage3.opposite_side_asymmetry.tp.avg_opposite_norm }}</td>
            <td>{{ report.stage3.opposite_side_asymmetry.tp.avg_direction_margin }}</td>
          </tr>
          <tr><td>SL losses</td>
            <td>{{ report.stage3.opposite_side_asymmetry.sl.n }}</td>
            <td>{{ report.stage3.opposite_side_asymmetry.sl.avg_chosen_norm }}</td>
            <td>{{ report.stage3.opposite_side_asymmetry.sl.avg_opposite_norm }}</td>
            <td>{{ report.stage3.opposite_side_asymmetry.sl.avg_direction_margin }}</td>
          </tr>
        </table>

        <div class="sub">Direction Margin Buckets</div>
        <table class="t">
          <tr><th>Margin</th><th>n</th><th>TP rate</th><th>Avg PnL</th></tr>
          <tr *ngFor="let m of report.stage3.direction_margin_buckets">
            <td>{{ m.band }}</td><td>{{ m.n }}</td><td>{{ m.tp_rate_pct }}%</td><td>{{ m.avg_pnl_usdt }}</td>
          </tr>
        </table>
        <div class="note" *ngIf="report.stage3.direction_margin_verdict"
             [class.warn]="(report.stage3.direction_margin_verdict || '').includes('too low')">
          → {{ report.stage3.direction_margin_verdict }}
        </div>

        <div class="sub">Spoof Penalty Validation</div>
        <table class="t">
          <tr><th>Group</th><th>n</th><th>TP rate</th></tr>
          <tr><td>With penalty</td>
            <td>{{ report.stage3.spoof_validation.with_penalty_n }}</td>
            <td>{{ report.stage3.spoof_validation.with_penalty_tp_rate_pct ?? '—' }}%</td></tr>
          <tr><td>Clean</td>
            <td>{{ report.stage3.spoof_validation.without_penalty_n }}</td>
            <td>{{ report.stage3.spoof_validation.without_penalty_tp_rate_pct ?? '—' }}%</td></tr>
        </table>
        <div class="note">→ {{ report.stage3.spoof_validation.verdict }}</div>
      </div>
    </section>

    <!-- ── STAGE 4 — Score Buckets ────────────────────────── -->
    <section class="panel" *ngIf="report.stage4 && !report.stage4.empty">
      <header class="panel-header st-4">STAGE 4 — SCORE-BUCKET TP RATE</header>
      <div class="panel-body">
        <table class="t">
          <tr><th>Bucket</th><th>n</th><th>TP%</th><th>Avg PnL</th><th>Verdict</th></tr>
          <tr *ngFor="let b of report.stage4.buckets"
              [class.danger]="(b.tp_rate_pct ?? 100) < 40"
              [class.good]="(b.tp_rate_pct ?? 0) >= 60">
            <td>{{ b.bucket }}</td>
            <td>{{ b.n }}</td>
            <td>{{ b.tp_rate_pct ?? '—' }}{{ b.tp_rate_pct !== null ? '%' : '' }}</td>
            <td>{{ b.avg_pnl_usdt ?? '—' }}</td>
            <td class="verdict">{{ b.verdict ?? '—' }}</td>
          </tr>
        </table>
        <div class="note">→ {{ report.stage4.threshold_recommendation }}</div>
      </div>
    </section>

    <!-- ── STAGE 5 — Tier Validation ──────────────────────── -->
    <section class="panel" *ngIf="report.stage5 && !report.stage5.empty">
      <header class="panel-header st-5">STAGE 5 — TIER VALIDATION</header>
      <div class="panel-body">
        <table class="t">
          <tr><th>Tier</th><th>n</th><th>Win%</th><th>Avg PnL</th><th>Avg Dur s</th><th>Tier Limit s</th><th>TP dist %</th><th>SL dist %</th></tr>
          <tr *ngFor="let t of report.stage5.tiers">
            <td>{{ t.tier }}</td><td>{{ t.n }}</td><td>{{ t.win_rate_pct ?? '—' }}{{ t.win_rate_pct ? '%' : '' }}</td>
            <td>{{ t.avg_pnl_usdt ?? '—' }}</td><td>{{ t.avg_duration_s ?? '—' }}</td>
            <td>{{ t.expected_time_limit_s ?? '—' }}</td>
            <td>{{ t.avg_tp_distance_pct ?? '—' }}</td><td>{{ t.avg_sl_distance_pct ?? '—' }}</td>
          </tr>
        </table>
        <div class="note" [class.warn]="(report.stage5.hierarchy_verdict || '').includes('INVERTED')">
          → {{ report.stage5.hierarchy_verdict }}
        </div>
      </div>
    </section>

    <!-- ── STAGE 6 — Regime & Bias Modifier ──────────────── -->
    <section class="panel" *ngIf="report.stage6 && !report.stage6.empty">
      <header class="panel-header st-6">STAGE 6 — REGIME &amp; BIAS MODIFIER</header>
      <div class="panel-body">
        <div class="sub">Win-Rate Heatmap (HTF × Volatility)</div>
        <div class="heat-row" *ngFor="let dir of ['LONG','SHORT']">
          <div class="heat-dir">{{ dir }}</div>
          <div class="heat-cells" *ngIf="report.stage6.heatmap[dir] as cells">
            <div *ngFor="let kv of objEntries(cells)" class="heat-cell"
                 [class.preliminary]="kv[1].preliminary"
                 [style.background]="winRateColor(kv[1].tp_rate_pct)">
              <span class="cell-key">{{ kv[0] }}</span>
              <span class="cell-rate">{{ kv[1].tp_rate_pct }}%</span>
              <span class="cell-n">n={{ kv[1].n }}</span>
            </div>
          </div>
          <div class="empty inline" *ngIf="!report.stage6.heatmap[dir] || objEntries(report.stage6.heatmap[dir]).length === 0">
            no {{ dir }} cells
          </div>
        </div>

        <div class="sub">Bias Modifier Empirical Validation</div>
        <table class="t">
          <tr><th>Condition</th><th>Hardcoded</th><th>Empirical</th><th>n match / other</th><th>Verdict</th></tr>
          <tr *ngFor="let b of report.stage6.bias_validation">
            <td>{{ b.label }}</td><td>{{ b.hardcoded ?? '—' }}</td><td>{{ b.empirical ?? '—' }}</td>
            <td>{{ b.n_matched ?? '—' }} / {{ b.n_other ?? '—' }}</td>
            <td class="verdict">{{ b.verdict }}</td>
          </tr>
        </table>

        <div class="sub">Sessions</div>
        <div class="chips">
          <span *ngFor="let kv of objEntries(report.stage6.sessions)" class="chip">
            {{ kv[0] }}: {{ kv[1].tp_rate_pct }}% (n={{ kv[1].n }})
          </span>
          <span *ngIf="!objEntries(report.stage6.sessions).length" class="empty inline">no session data</span>
        </div>

        <div class="sub">Kill Zone</div>
        <table class="t" *ngIf="report.stage6.kill_zone">
          <tr><th>State</th><th>n</th><th>TP%</th></tr>
          <tr><td>In KZ</td><td>{{ report.stage6.kill_zone.in_kz_n }}</td><td>{{ report.stage6.kill_zone.in_kz_tp_pct ?? '—' }}%</td></tr>
          <tr><td>Out</td><td>{{ report.stage6.kill_zone.out_kz_n }}</td><td>{{ report.stage6.kill_zone.out_kz_tp_pct ?? '—' }}%</td></tr>
        </table>

        <div class="sub" *ngIf="objEntries(report.stage6.ls_extreme || {}).length">L/S Extreme</div>
        <div class="chips">
          <span *ngFor="let kv of objEntries(report.stage6.ls_extreme || {})" class="chip">
            {{ kv[0] }}: {{ kv[1].tp_rate_pct }}% (n={{ kv[1].n }})
          </span>
        </div>

        <div class="sub">BTC HTF Cross-Check (vs Binance reference)</div>
        <div class="note" *ngIf="report.stage6.htf_crosscheck?.available; else htfNa"
             [class.warn]="(report.stage6.htf_crosscheck.verdict || '').includes('BUG')">
          n={{ report.stage6.htf_crosscheck.n_compared }},
          agreement {{ report.stage6.htf_crosscheck.agreement_rate_pct }}% — {{ report.stage6.htf_crosscheck.verdict }}
        </div>
        <ng-template #htfNa><div class="note muted">cross-check unavailable</div></ng-template>
      </div>
    </section>

    <!-- ── STAGE 7 — Time of Day ────────────────────────── -->
    <section class="panel" *ngIf="report.stage7 && !report.stage7.empty">
      <header class="panel-header st-7">STAGE 7 — TIME OF DAY</header>
      <div class="panel-body">
        <div class="sub">By UTC Hour</div>
        <div class="hour-bars">
          <div *ngFor="let h of report.stage7.by_hour_utc" class="hour-bar"
               [class.empty-hour]="!h.n"
               [style.background]="h.n ? winRateColor(h.tp_rate_pct) : 'transparent'">
            <span class="hour-label">{{ h.hour_utc }}h</span>
            <span class="hour-rate">{{ h.tp_rate_pct ?? '·' }}{{ h.tp_rate_pct ? '%' : '' }}</span>
            <span class="hour-n">n={{ h.n }}</span>
          </div>
        </div>

        <div class="sub" *ngIf="report.stage7.suggested_blackout_hours_utc?.length">Suggested Blackout Hours (UTC)</div>
        <div class="chips" *ngIf="report.stage7.suggested_blackout_hours_utc?.length">
          <span class="chip warn" *ngFor="let h of report.stage7.suggested_blackout_hours_utc">{{ h }}h</span>
        </div>

        <div class="sub">By Day of Week</div>
        <div class="chips">
          <span *ngFor="let kv of objEntries(report.stage7.by_day_of_week || {})" class="chip">
            {{ kv[0] }}: {{ kv[1].tp_rate_pct }}% (n={{ kv[1].n }})
          </span>
        </div>
      </div>
    </section>

    <!-- ── STAGE 8 — Suppression ───────────────────────── -->
    <section class="panel" *ngIf="report.stage8 && !report.stage8.empty">
      <header class="panel-header st-8">STAGE 8 — SUPPRESSION COST</header>
      <div class="panel-body">
        <div class="warn-banner" *ngIf="report.stage8.klines_unavailable">
          BTC reference klines unavailable — counterfactual outcomes skipped.
        </div>
        <table class="t">
          <tr><th>Reason</th><th>Total</th><th>Sampled</th><th>Would TP</th><th>Would SL</th><th>Would Expire</th><th>TP%</th><th>Net PnL %</th><th>Verdict</th></tr>
          <tr *ngFor="let r of report.stage8.by_reason"
              [class.danger]="(r.verdict || '').includes('COSTING')"
              [class.good]="(r.verdict || '').includes('saving')">
            <td>{{ r.reason }}</td>
            <td>{{ r.total }}</td>
            <td>{{ r.sampled ?? '—' }}</td>
            <td class="green">{{ r.would_tp ?? '—' }}</td>
            <td class="red">{{ r.would_sl ?? '—' }}</td>
            <td>{{ r.would_expire ?? '—' }}</td>
            <td>{{ r.tp_rate_pct ?? '—' }}{{ r.tp_rate_pct !== null && r.tp_rate_pct !== undefined ? '%' : '' }}</td>
            <td [class.green]="r.estimated_net_pnl_pct < 0" [class.red]="r.estimated_net_pnl_pct > 0">
              {{ r.estimated_net_pnl_pct ?? '—' }}{{ r.estimated_net_pnl_pct !== null && r.estimated_net_pnl_pct !== undefined ? '%' : '' }}
            </td>
            <td class="verdict">{{ r.verdict }}</td>
          </tr>
        </table>
        <div class="note muted">
          Net PnL %: positive = gate is COSTING money by blocking profitable setups; negative = gate is SAVING money by blocking losers.
          Outcomes inferred via 1m kline walk-forward over each tier's time-limit window.
        </div>
      </div>
    </section>

    <!-- ── STAGE 8.5 — Inversion Validation ─────────────── -->
    <section class="panel" *ngIf="report.stage8_5">
      <header class="panel-header st-85">STAGE 8.5 — MID-TRADE INVERSION VALIDATION</header>
      <div class="panel-body">
        <div *ngIf="report.stage8_5.empty" class="empty">{{ report.stage8_5.reason || 'no inversion data' }}</div>
        <table class="t" *ngIf="!report.stage8_5.empty">
          <tr><th>Exit Reason</th><th>n</th><th>Avg Inv Exit</th><th>Avg Hold (cf)</th><th>Saved/Trade</th><th>Verdict</th></tr>
          <tr *ngFor="let kv of objEntries(report.stage8_5.by_reason || {})"
              [class.good]="(kv[1].verdict || '').includes('saved')"
              [class.danger]="(kv[1].verdict || '').includes('cost')">
            <td>{{ kv[0] }}</td>
            <td>{{ kv[1].n }}</td>
            <td>{{ kv[1].avg_inversion_exit_usdt }}</td>
            <td>{{ kv[1].avg_counterfactual_hold_usdt }}</td>
            <td>{{ kv[1].saved_per_trade_usdt }}</td>
            <td class="verdict">{{ kv[1].verdict }}</td>
          </tr>
        </table>
      </div>
    </section>

    <!-- ── STAGE 9 — Synthesis ──────────────────────────── -->
    <section class="panel" *ngIf="report.stage9">
      <header class="panel-header st-9">STAGE 9 — SYNTHESIS &amp; ACTION ITEMS</header>
      <div class="panel-body">
        <div class="sub green">Section A — Strong Signals (Action Recommended)</div>
        <div *ngIf="!report.stage9.section_a_strong_signals?.length" class="empty inline">no strong signals</div>
        <div *ngFor="let s of report.stage9.section_a_strong_signals" class="action-card strong">
          <div class="action-head">
            <span class="action-type">{{ s.type }}</span>
            <span class="action-key">{{ s.component || s.key }}</span>
            <span class="confidence" [ngClass]="'conf-' + (s.confidence || 'med').toLowerCase()">{{ s.confidence }}</span>
          </div>
          <div class="action-evidence">{{ s.evidence }}</div>
          <div class="action-rec">→ {{ s.recommendation }}</div>
        </div>

        <div class="sub orange">Section B — Weak Signals (Monitor)</div>
        <div *ngIf="!report.stage9.section_b_weak_signals?.length" class="empty inline">no weak signals</div>
        <div *ngFor="let s of report.stage9.section_b_weak_signals" class="action-card weak">
          <span class="action-key">{{ s.component || s.type }}</span>
          <span class="action-evidence">{{ s.evidence }}</span>
        </div>

        <div class="sub blue">Section C — Architectural Findings</div>
        <ul *ngIf="report.stage9.section_c_architectural_findings?.length">
          <li *ngFor="let f of report.stage9.section_c_architectural_findings">{{ f }}</li>
        </ul>
        <div *ngIf="!report.stage9.section_c_architectural_findings?.length" class="empty inline">no findings</div>

        <div class="sub red">Section E — Critical Issues</div>
        <ul *ngIf="report.stage9.section_e_critical_issues?.length">
          <li class="red" *ngFor="let i of report.stage9.section_e_critical_issues">{{ i }}</li>
        </ul>
        <div *ngIf="!report.stage9.section_e_critical_issues?.length" class="empty inline">none flagged</div>
      </div>
    </section>
  </ng-container>

  <!-- ── STATIC REFERENCES ────────────────────────────── -->
  <section class="panel">
    <header class="panel-header st-static" style="cursor:pointer" (click)="showStatic = !showStatic">
      STATIC REFERENCES — config.py &amp; engagement plan {{ showStatic ? '▲' : '▼' }}
    </header>
    <div class="panel-body" *ngIf="showStatic">
      <div class="tabs">
        <button [class.active]="staticTab === 'config'" (click)="staticTab = 'config'">backend/config.py</button>
        <button [class.active]="staticTab === 'snapshot'" (click)="staticTab = 'snapshot'">parsed snapshot</button>
        <button [class.active]="staticTab === 'plan'" (click)="staticTab = 'plan'">engagement plan</button>
      </div>
      <pre class="src" *ngIf="staticTab === 'config' && staticConfig">{{ staticConfig.raw }}</pre>
      <pre class="src" *ngIf="staticTab === 'snapshot' && staticConfig">{{ staticConfig.snapshot | json }}</pre>
      <pre class="src" *ngIf="staticTab === 'plan' && staticPlan">{{ staticPlan.content }}</pre>
    </div>
  </section>
</div>
  `,
  styles: [`
    :host { display: block; padding: 12px; font-family: 'JetBrains Mono', monospace; color: var(--text-primary); }
    .bt-root { display: flex; flex-direction: column; gap: 10px; max-width: 1300px; margin: 0 auto; }

    .bt-header {
      display: flex; flex-direction: column; gap: 8px;
      padding: 10px 12px; background: var(--bg-panel);
      border: 1px solid #1e293b; border-radius: 4px;
    }
    .bt-title { font-size: 0.7rem; font-weight: 700; letter-spacing: 2px; color: var(--text-secondary); }
    .filter-row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
    .filter-row label {
      display: flex; flex-direction: column; gap: 2px;
      font-size: 0.55rem; color: var(--text-muted); letter-spacing: 1px;
    }
    .filter-row input, .filter-row select {
      background: var(--bg-card); border: 1px solid #1e293b; color: var(--text-primary);
      padding: 4px 8px; font-family: inherit; font-size: 0.65rem; border-radius: 3px;
    }
    .run-btn {
      padding: 8px 16px; background: var(--accent); border: none; color: white;
      font-family: inherit; font-size: 0.65rem; font-weight: 700; letter-spacing: 1px;
      cursor: pointer; border-radius: 3px; align-self: flex-end;
    }
    .run-btn:disabled { opacity: 0.5; cursor: default; }
    .dl-btn {
      padding: 8px 16px; background: var(--bg-card); border: 1px solid var(--accent);
      color: var(--accent); font-family: inherit; font-size: 0.65rem; font-weight: 700;
      letter-spacing: 1px; cursor: pointer; border-radius: 3px; align-self: flex-end;
    }
    .dl-btn:disabled { opacity: 0.5; cursor: default; }
    .check {
      flex-direction: row !important; align-items: center; gap: 4px !important;
      align-self: flex-end; padding-bottom: 6px; font-size: 0.55rem;
      color: var(--text-secondary); cursor: pointer;
    }
    .check input { margin: 0; }

    .meta-bar {
      display: flex; gap: 16px; padding: 6px 12px;
      background: var(--bg-card); border: 1px solid #1e293b; border-radius: 4px;
      font-size: 0.6rem; color: var(--text-secondary); flex-wrap: wrap;
    }
    .error-banner {
      padding: 10px; background: rgba(239, 68, 68, 0.15); color: #ef4444;
      border: 1px solid #7f1d1d; border-radius: 4px; font-size: 0.65rem;
    }
    .warn-banner {
      padding: 8px 10px; background: rgba(245, 158, 11, 0.1); color: #f59e0b;
      border-left: 3px solid #f59e0b; border-radius: 0 4px 4px 0; font-size: 0.62rem;
      margin-bottom: 8px;
    }

    .panel { background: var(--bg-panel); border: 1px solid #1e293b; border-radius: 4px; overflow: hidden; }
    .panel-header {
      padding: 8px 12px; background: var(--bg-secondary);
      font-size: 0.62rem; font-weight: 700; letter-spacing: 1.5px; color: var(--text-secondary);
    }
    .st-1 { border-left: 3px solid #94a3b8; }
    .st-2 { border-left: 3px solid #22c55e; }
    .st-3 { border-left: 3px solid #3b82f6; }
    .st-4 { border-left: 3px solid #06b6d4; }
    .st-5 { border-left: 3px solid #a855f7; }
    .st-6 { border-left: 3px solid #f59e0b; }
    .st-7 { border-left: 3px solid #ec4899; }
    .st-8 { border-left: 3px solid #ef4444; }
    .st-85 { border-left: 3px solid #fb923c; }
    .st-9 { border-left: 3px solid #facc15; }
    .st-static { border-left: 3px solid #64748b; }
    .panel-body { padding: 10px 12px; }
    .empty { padding: 12px; color: var(--text-muted); font-size: 0.65rem; font-style: italic; }
    .empty.inline { padding: 4px 0; }

    .kpis { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
    .kpi {
      flex: 1; min-width: 100px; padding: 8px 10px;
      background: var(--bg-card); border: 1px solid #1e293b; border-radius: 4px;
      display: flex; flex-direction: column; gap: 2px;
    }
    .kpi .v { font-size: 0.95rem; font-weight: 700; color: var(--text-bright); }
    .kpi .l { font-size: 0.55rem; color: var(--text-muted); letter-spacing: 1px; }
    .kpi.green { border-color: #166534; } .kpi.green .v { color: var(--success); }
    .kpi.red { border-color: #7f1d1d; } .kpi.red .v { color: var(--danger); }
    .kpi.orange { border-color: #78350f; } .kpi.orange .v { color: var(--warning); }
    .kpi.profitable, .kpi.excellent, .kpi.good { border-color: #166534; }
    .kpi.profitable .v, .kpi.excellent .v, .kpi.good .v { color: var(--success); }
    .kpi.negative, .kpi.very_sparse { border-color: #7f1d1d; }
    .kpi.negative .v, .kpi.very_sparse .v { color: var(--danger); }

    .sub {
      margin-top: 12px; margin-bottom: 6px;
      font-size: 0.6rem; font-weight: 700; letter-spacing: 1.5px;
      color: var(--text-muted);
    }
    .sub.green { color: #22c55e; }
    .sub.orange { color: #f59e0b; }
    .sub.blue { color: #3b82f6; }
    .sub.red { color: #ef4444; }

    .t { width: 100%; border-collapse: collapse; font-size: 0.62rem; }
    .t th, .t td { text-align: left; padding: 4px 6px; border-bottom: 1px solid #0f172a; }
    .t th { color: var(--text-muted); font-weight: 700; letter-spacing: 1px; font-size: 0.55rem; }
    .t tr.danger td { background: rgba(239, 68, 68, 0.05); border-left: 2px solid #ef4444; }
    .t tr.good td { background: rgba(34, 197, 94, 0.05); border-left: 2px solid #22c55e; }
    .verdict { color: var(--text-secondary); font-style: italic; }

    .kv-grid { display: flex; flex-direction: column; gap: 4px; margin-top: 10px; }
    .kv { font-size: 0.6rem; }
    .kv .k { color: var(--text-muted); margin-right: 6px; font-weight: 700; }

    .heat-row { display: flex; gap: 8px; align-items: flex-start; margin-bottom: 6px; }
    .heat-dir { width: 60px; font-size: 0.6rem; font-weight: 700; padding-top: 4px; }
    .heat-cells { display: flex; gap: 4px; flex-wrap: wrap; flex: 1; }
    .heat-cell {
      padding: 4px 8px; border-radius: 3px; min-width: 100px;
      display: flex; flex-direction: column; gap: 1px;
      font-size: 0.55rem; color: white;
    }
    .heat-cell.preliminary { opacity: 0.55; outline: 1px dashed rgba(255,255,255,0.4); }
    .cell-key { font-weight: 700; letter-spacing: 0.5px; }
    .cell-rate { font-size: 0.7rem; font-weight: 700; }
    .cell-n { opacity: 0.8; }

    .chips { display: flex; flex-wrap: wrap; gap: 4px; }
    .chip {
      font-size: 0.58rem; padding: 3px 8px; background: var(--bg-card);
      border: 1px solid #1e293b; border-radius: 12px; color: var(--text-secondary);
    }
    .chip.warn { background: rgba(245, 158, 11, 0.15); color: #f59e0b; border-color: #78350f; }

    .hour-bars { display: grid; grid-template-columns: repeat(24, 1fr); gap: 2px; }
    .hour-bar {
      padding: 6px 2px; text-align: center; font-size: 0.5rem; color: white;
      display: flex; flex-direction: column; gap: 2px; border-radius: 2px;
      min-height: 50px; justify-content: center;
    }
    .hour-bar.empty-hour { background: var(--bg-card) !important; color: var(--text-muted); border: 1px dashed #1e293b; }
    .hour-label { font-weight: 700; }

    .note { font-size: 0.6rem; color: var(--text-secondary); margin-top: 8px; padding: 6px 10px; background: var(--bg-card); border-left: 2px solid #1e293b; border-radius: 0 3px 3px 0; }
    .note.warn { border-left-color: #f59e0b; color: #f59e0b; }
    .note.muted { color: var(--text-muted); }

    .action-card {
      padding: 8px 10px; margin-bottom: 6px; background: var(--bg-card);
      border: 1px solid #1e293b; border-radius: 4px;
      font-size: 0.62rem;
    }
    .action-card.strong { border-left: 3px solid #22c55e; }
    .action-card.weak { border-left: 3px solid #f59e0b; opacity: 0.85; display: flex; gap: 12px; align-items: center; }
    .action-head { display: flex; gap: 10px; align-items: center; margin-bottom: 4px; flex-wrap: wrap; }
    .action-type { font-size: 0.55rem; padding: 1px 6px; background: var(--bg-secondary); border-radius: 2px; color: var(--text-muted); letter-spacing: 1px; }
    .action-key { font-weight: 700; color: var(--text-bright); }
    .action-evidence { color: var(--text-secondary); }
    .action-rec { color: var(--text-bright); margin-top: 4px; }
    .confidence { font-size: 0.5rem; padding: 1px 6px; border-radius: 2px; letter-spacing: 1px; font-weight: 700; }
    .conf-high { background: rgba(34, 197, 94, 0.15); color: #22c55e; }
    .conf-medium { background: rgba(245, 158, 11, 0.15); color: #f59e0b; }
    .conf-low, .conf-med { background: rgba(100, 116, 139, 0.15); color: #94a3b8; }

    .tabs { display: flex; gap: 4px; margin-bottom: 8px; }
    .tabs button {
      background: var(--bg-card); border: 1px solid #1e293b; color: var(--text-secondary);
      padding: 4px 10px; font-family: inherit; font-size: 0.6rem; cursor: pointer; border-radius: 3px;
    }
    .tabs button.active { background: var(--accent); color: white; border-color: var(--accent); }
    .src {
      max-height: 480px; overflow: auto;
      background: var(--bg-card); border: 1px solid #1e293b; border-radius: 4px;
      padding: 10px; font-size: 0.6rem; line-height: 1.4; color: var(--text-secondary);
      white-space: pre-wrap; word-break: break-word;
    }

    .green { color: var(--success) !important; }
    .red { color: var(--danger) !important; }
    .orange { color: var(--warning) !important; }
    .blue { color: var(--accent) !important; }
    ul { margin: 4px 0 0 18px; padding: 0; font-size: 0.62rem; line-height: 1.5; }
    li { margin: 0; }
  `]
})
export class Backtest implements OnInit, OnDestroy {
  report: any = null;
  staticConfig: any = null;
  staticPlan: any = null;
  loading = false;
  error: string | null = null;

  fromInput = '';
  toInput = '';
  brainInput: ReportFilter['brain'] = 'pandas';
  exchangeInput: ReportFilter['exchange'] = 'testnet';

  includeAllSnapshots = false;
  downloading = false;
  exportError: string | null = null;

  showStatic = false;
  staticTab: 'config' | 'snapshot' | 'plan' = 'config';

  private subs = new Subscription();

  constructor(private store: BacktestStore, private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    // Sensible default window: last 7 days, in local datetime-local format
    const end = new Date();
    const start = new Date(end.getTime() - 7 * 24 * 60 * 60 * 1000);
    this.toInput = this.toLocalInputValue(end);
    this.fromInput = this.toLocalInputValue(start);

    this.subs.add(this.store.state$.subscribe((s) => {
      this.report = s.report;
      this.staticConfig = s.staticConfig;
      this.staticPlan = s.staticPlan;
      this.loading = s.loading;
      this.error = s.error;
      this.cdr.markForCheck();
    }));
    this.store.ensureLoaded();
  }

  ngOnDestroy() { this.subs.unsubscribe(); }

  runReport() {
    this.store.setFilter({
      fromTs: this.fromInput || undefined,
      toTs: this.toInput || undefined,
      brain: this.brainInput,
      exchange: this.exchangeInput,
    });
    this.store.refreshReport();
  }

  async downloadZip() {
    this.exportError = null;
    this.downloading = true;
    this.cdr.markForCheck();
    try {
      const params = new URLSearchParams();
      if (this.fromInput) params.set('from_ts', this.fromInput);
      if (this.toInput) params.set('to_ts', this.toInput);
      params.set('brain', this.brainInput);
      params.set('exchange', this.exchangeInput);
      if (this.includeAllSnapshots) params.set('include_all_snapshots', 'true');

      const resp = await fetch(`${API_BASE}/api/backtest/v2/export?${params.toString()}`);
      if (!resp.ok) {
        let detail = `HTTP ${resp.status}`;
        try { detail = (await resp.json())?.detail ?? detail; } catch {}
        throw new Error(`Export failed: ${detail}`);
      }
      const blob = await resp.blob();

      const cd = resp.headers.get('Content-Disposition') || '';
      const m = cd.match(/filename="([^"]+)"/);
      const filename = m ? m[1] : 'analysis_data.zip';

      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      this.exportError = e?.message || 'Download failed';
    } finally {
      this.downloading = false;
      this.cdr.markForCheck();
    }
  }

  compLabel(key: string) { return COMPONENT_LABELS[key] || key; }

  objEntries(obj: Record<string, any> | null | undefined): [string, any][] {
    return obj ? Object.entries(obj) : [];
  }

  verdictClass(v: string | null | undefined): string {
    if (!v) return '';
    return v.toLowerCase();
  }

  /** Map a TP rate (0-100) to a heatmap colour. */
  winRateColor(rate: number | null | undefined): string {
    if (rate === null || rate === undefined) return '#1e293b';
    // 0% red, 50% grey, 100% green
    const r = rate <= 50 ? 220 : Math.round(220 - (rate - 50) * 4.4);
    const g = rate >= 50 ? 180 : Math.round(rate * 3.6);
    const b = 60;
    return `rgb(${r},${g},${b})`;
  }

  private toLocalInputValue(d: Date): string {
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }
}
