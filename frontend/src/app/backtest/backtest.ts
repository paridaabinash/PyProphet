import { Component, OnInit, OnDestroy, ChangeDetectionStrategy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';

/**
 * Backtest Analysis Tab — Section 16 Report Viewer.
 *
 * Fetches the aggregator report from /api/backtest/report and renders
 * Sections A-D matching the Architecture.md specification.
 * Also shows backtest sessions list and event drill-down.
 */

const COMP_LABELS: Record<string, string> = {
  ob_imbalance_pts:  'OB Imbalance',
  tick_momentum_pts: 'Tick Momentum',
  micro_sr_pts:      'Micro S/R',
  body_pressure_pts: 'Candle Body',
  body_accel_pts:    'Body Accel',
  wick_rejection_pts:'Wick Rejection',
  volume_confirm_pts:'Volume Confirm',
  consec_closes_pts: 'Consecutive',
  round_numbers_pts: 'Round Number',
  engulfing_bonus_pts:'Engulf/Inside',
};

@Component({
  selector: 'app-backtest',
  standalone: true,
  imports: [CommonModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
<div class="bt-root">

  <!-- ── HEADER ─────────────────────────────────────────── -->
  <div class="bt-header">
    <span class="bt-title">BACKTEST &amp; ALGORITHM IMPROVEMENT</span>
    <button class="refresh-btn" (click)="loadReport()" [disabled]="loading">
      {{ loading ? 'Generating Report…' : '↻ Generate Report' }}
    </button>
  </div>

  <!-- ── NO DATA STATE ──────────────────────────────────── -->
  <div *ngIf="report?.status === 'no_data'" class="empty-state">
    {{ report.message }}
  </div>

  <!-- ── SUMMARY BAR ────────────────────────────────────── -->
  <div class="summary-bar" *ngIf="report?.status === 'ok'">
    <div class="stat-card">
      <span class="stat-val">{{ report.summary.total_events }}</span>
      <span class="stat-lbl">Total Events</span>
    </div>
    <div class="stat-card green">
      <span class="stat-val">{{ report.summary.tp_count }}</span>
      <span class="stat-lbl">Would TP</span>
    </div>
    <div class="stat-card red">
      <span class="stat-val">{{ report.summary.sl_count }}</span>
      <span class="stat-lbl">Would SL</span>
    </div>
    <div class="stat-card">
      <span class="stat-val">{{ report.summary.overall_tp_rate }}%</span>
      <span class="stat-lbl">TP Rate</span>
    </div>
    <div class="stat-card orange">
      <span class="stat-val">{{ report.summary.missed_opp_events }}</span>
      <span class="stat-lbl">Missed Opps</span>
    </div>
    <div class="stat-card blue">
      <span class="stat-val">{{ report.summary.sl_autopsy_events }}</span>
      <span class="stat-lbl">SL Autopsies</span>
    </div>
    <div class="stat-card" style="border-color: #7c3aed">
      <span class="stat-val" style="color: #a78bfa">{{ report.summary.near_miss_events || 0 }}</span>
      <span class="stat-lbl">Near Misses</span>
    </div>
    <div class="stat-card">
      <span class="stat-val">{{ report.summary.sessions_analysed }}</span>
      <span class="stat-lbl">Sessions</span>
    </div>
  </div>

  <ng-container *ngIf="report?.status === 'ok'">

    <!-- ── SECTION A: STRONG SIGNALS ──────────────────────── -->
    <div class="panel section-a">
      <div class="panel-header section-header-a">
        <span>SECTION A — STRONG SIGNALS (ACTION RECOMMENDED)</span>
      </div>
      <div *ngIf="report.sections.A_strong_signals.length === 0" class="section-empty">
        No strong signals yet. Need more data across volatility regimes (min {{ minEvents }} events per regime).
      </div>
      <div *ngFor="let s of report.sections.A_strong_signals; let i = index" class="signal-card">
        <div class="signal-header">
          <span class="signal-idx">[{{ i + 1 }}]</span>
          <span class="comp-name">{{ compLabel(s.component) }}</span>
          <span class="weight-change">
            weight: {{ s.current_weight }} pts → proposed
            <strong [class.red]="s.action === 'REDUCE'" [class.green]="s.action === 'INCREASE'">
              {{ s.proposed_weight }} pts
            </strong>
          </span>
          <span class="confidence-badge" [class]="'conf-' + s.confidence.toLowerCase()">
            {{ s.confidence }}
          </span>
        </div>
        <div class="signal-body">
          <div class="signal-reason">
            Reason: avg {{ s.sl_avg }} pts on SL trades vs {{ s.tp_avg }} pts on TP trades
          </div>
          <div class="signal-delta" [class.red]="s.delta < 0" [class.green]="s.delta > 0">
            Delta: {{ s.delta > 0 ? '+' : '' }}{{ s.delta }}
            <span *ngIf="s.delta < 0">(component scores HIGH on losing trades)</span>
            <span *ngIf="s.delta > 0">(component scores HIGH on winning trades)</span>
          </div>
          <div class="regime-row">
            <span *ngFor="let r of ['LOW', 'MEDIUM', 'HIGH']" class="regime-chip">
              {{ r }} vol: delta={{ s.regimes[r]?.delta ?? '—' }} (n={{ s.regimes[r]?.n ?? 0 }})
            </span>
          </div>
        </div>
      </div>
    </div>

    <!-- ── SECTION B: WEAK SIGNALS ────────────────────────── -->
    <div class="panel section-b">
      <div class="panel-header section-header-b">
        <span>SECTION B — WEAK SIGNALS (MONITOR, DO NOT ACT YET)</span>
      </div>
      <div *ngIf="report.sections.B_weak_signals.length === 0" class="section-empty">
        No weak signals detected.
      </div>
      <div *ngFor="let s of report.sections.B_weak_signals; let i = index" class="signal-card weak">
        <div class="signal-header">
          <span class="signal-idx">[{{ i + 1 }}]</span>
          <span class="comp-name">{{ compLabel(s.component) }}</span>
          <span class="weight-current">weight: {{ s.current_weight }} pts — no change proposed</span>
          <span class="confidence-badge conf-low">LOW</span>
        </div>
        <div class="signal-body">
          <div class="signal-delta">
            Delta: {{ s.delta > 0 ? '+' : '' }}{{ s.delta }} overall
          </div>
          <div class="regime-row">
            <span *ngFor="let r of ['LOW', 'MEDIUM', 'HIGH']" class="regime-chip">
              {{ r }}: delta={{ s.regimes[r]?.delta ?? '—' }} (n={{ s.regimes[r]?.n ?? 0 }})
            </span>
          </div>
          <div class="weak-note" *ngIf="s.reason === 'regime_inconsistency'">
            Note: Delta reverses across regimes — regime-conditional weighting may be needed.
          </div>
          <div class="weak-note" *ngIf="s.reason === 'insufficient_sample_size'">
            Note: Insufficient events per regime. Continue collecting data.
          </div>
        </div>
      </div>
    </div>

    <!-- ── SECTION S: SUPPRESSION ANALYSIS ─────────────────── -->
    <div class="panel section-s" *ngIf="report.sections.S_suppression_analysis?.total_missed > 0">
      <div class="panel-header section-header-s">
        <span>SUPPRESSION ANALYSIS — WHICH GUARD COSTS THE MOST TRADES?</span>
      </div>
      <div class="suppression-summary">
        Total missed opportunities: {{ report.sections.S_suppression_analysis.total_missed }}
        | Missed that would have hit TP: {{ report.sections.S_suppression_analysis.total_missed_tp }}
      </div>
      <div class="threshold-table">
        <div class="thresh-row header">
          <span>Guard</span><span>Total</span><span>Would TP</span><span>Would SL</span><span>TP Rate</span><span>% of Missed TPs</span><span>Action</span>
        </div>
        <div *ngFor="let r of report.sections.S_suppression_analysis.by_reason" class="thresh-row"
             [class.danger-row]="r.pct_of_all_missed_tp >= 30 && r.tp > r.sl"
             [class.good-row]="r.sl > r.tp">
          <span class="reason-label">{{ r.reason }}</span>
          <span>{{ r.total }}</span>
          <span class="green">{{ r.tp }}</span>
          <span class="red">{{ r.sl }}</span>
          <span [class.green]="r.tp_rate >= 50" [class.red]="r.tp_rate < 40">{{ r.tp_rate }}%</span>
          <span [class.orange]="r.pct_of_all_missed_tp >= 30">{{ r.pct_of_all_missed_tp }}%</span>
          <span class="action-text">{{ r.action }}</span>
        </div>
      </div>
      <div class="thresh-note">
        A guard that blocks more TP than SL is costing profitable trades. The dominant suppression
        reason for MISSED_WOULD_TP events is the highest-priority investigation target (Section 16.5a).
      </div>
    </div>

    <!-- ── SECTION C: THRESHOLD ANALYSIS ─────────────────── -->
    <div class="panel section-c">
      <div class="panel-header section-header-c">
        <span>SECTION C — THRESHOLD ANALYSIS</span>
      </div>
      <div class="threshold-table">
        <div class="thresh-row header">
          <span>Score Bucket</span><span>TP Rate</span><span>n</span><span>Action</span>
        </div>
        <div *ngFor="let t of report.sections.C_threshold_analysis" class="thresh-row"
             [class.danger-row]="t.tp_rate !== null && t.tp_rate < 40"
             [class.good-row]="t.tp_rate !== null && t.tp_rate >= 60">
          <span>{{ t.bucket }}</span>
          <span [class.red]="t.tp_rate !== null && t.tp_rate < 40"
                [class.green]="t.tp_rate !== null && t.tp_rate >= 60">
            {{ t.tp_rate !== null ? t.tp_rate + '%' : '—' }}
          </span>
          <span>{{ t.n }}</span>
          <span class="action-text">{{ t.action }}</span>
        </div>
      </div>
      <div class="thresh-note">
        With a 2:1 RR ratio, breakeven TP rate = 33.3%. Trades in the lowest bucket
        may be technically profitable but thin enough that fee/spread variance erases the edge.
      </div>
    </div>

    <!-- ── SECTION D: RESIDUAL ANALYSIS ──────────────────── -->
    <div class="panel section-d">
      <div class="panel-header section-header-d">
        <span>SECTION D — UNEXPLAINED RESIDUAL (CANDIDATE NEW COMPONENTS)</span>
      </div>

      <div class="residual-stats">
        <span>Confident SL events (score ≥ 70 but hit SL): {{ report.sections.D_residual_analysis.confident_sl_events }}</span>
        <span *ngIf="report.sections.D_residual_analysis.explained_variance_pct !== null" class="explained-var">
          | Model explains ~{{ report.sections.D_residual_analysis.explained_variance_pct }}% of outcome variance
        </span>
      </div>

      <!-- Suppression-based missed TP insights -->
      <div class="suppression-insight" *ngIf="report.sections.D_residual_analysis.suppression_insights?.total_missed_tp > 0">
        <div class="insight-title">MISSED TP DOMINANT CAUSE</div>
        <div class="insight-dominant">
          {{ report.sections.D_residual_analysis.suppression_insights.dominant_pct }}% of missed TPs
          caused by <strong>{{ report.sections.D_residual_analysis.suppression_insights.dominant_reason }}</strong>
        </div>
      </div>

      <!-- Misleading components -->
      <div class="misleading-section" *ngIf="report.sections.D_residual_analysis.misleading_components?.length > 0">
        <div class="insight-title">COMPONENTS SCORING HIGH ON CONFIDENT LOSERS</div>
        <div *ngFor="let mc of report.sections.D_residual_analysis.misleading_components" class="misleading-row">
          <span class="comp-name">{{ compLabel(mc[0]) }}</span>
          <span class="red">avg {{ mc[1] }} pts on confident SL</span>
          <span class="text-muted">/ max {{ mc[2] }} pts</span>
        </div>
      </div>

      <!-- SL Autopsy Insights -->
      <div class="autopsy-insights" *ngIf="report.sections.D_residual_analysis.autopsy_insights?.total_autopsies > 0">
        <div class="insight-title">SL AUTOPSY — ENTRY TIMING ANALYSIS</div>
        <div class="insight-grid">
          <div class="insight-card">
            <div class="insight-val red">{{ report.sections.D_residual_analysis.autopsy_insights.too_late_pct }}%</div>
            <div class="insight-lbl">Signal Too Late</div>
            <div class="insight-desc">Variant B (1 candle earlier) would have hit TP</div>
          </div>
          <div class="insight-card">
            <div class="insight-val orange">{{ report.sections.D_residual_analysis.autopsy_insights.too_early_pct }}%</div>
            <div class="insight-lbl">Signal Too Early</div>
            <div class="insight-desc">Variant C (1 candle later) would have hit TP</div>
          </div>
          <div class="insight-card">
            <div class="insight-val" style="color: var(--text-muted)">{{ report.sections.D_residual_analysis.autopsy_insights.setup_wrong_pct }}%</div>
            <div class="insight-lbl">Setup Wrong</div>
            <div class="insight-desc">All 3 variants hit SL — genuine loser</div>
          </div>
        </div>
      </div>

      <!-- Candidate Components -->
      <div class="candidates">
        <div class="candidates-title">CANDIDATE NEW COMPONENTS</div>
        <div *ngFor="let c of report.sections.D_residual_analysis.candidate_components" class="candidate-card">
          <div class="cand-name">{{ c.name }}</div>
          <div class="cand-desc">{{ c.description }}</div>
          <div class="cand-evidence">Evidence: {{ c.evidence }}</div>
          <span class="cand-status">{{ c.status }}</span>
          <span class="cand-source" *ngIf="c.source === 'data_driven'">DATA-DRIVEN</span>
          <span class="cand-source structural" *ngIf="c.source === 'structural'">STRUCTURAL</span>
        </div>
      </div>

      <!-- Time-of-Day & Vol Regime Clustering -->
      <div class="clustering-grid" *ngIf="report.sections.D_residual_analysis.confident_sl_events > 0">
        <div class="cluster-card">
          <div class="cluster-title">Confident SL by Time of Day</div>
          <div *ngFor="let kv of objectEntries(report.sections.D_residual_analysis.time_of_day_clustering)" class="cluster-row">
            <span>{{ kv[0] }}</span><span>{{ kv[1] }}</span>
          </div>
        </div>
        <div class="cluster-card">
          <div class="cluster-title">Confident SL by Vol Regime</div>
          <div *ngFor="let kv of objectEntries(report.sections.D_residual_analysis.vol_regime_clustering)" class="cluster-row">
            <span>{{ kv[0] }}</span><span>{{ kv[1] }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- ── SECTION E: NEAR-MISS ANALYSIS ────────────────── -->
    <div class="panel section-e" *ngIf="report.sections.E_near_miss_analysis?.total > 0">
      <div class="panel-header section-header-e">
        <span>SECTION E — NEAR-MISS ANALYSIS (Score 45–59, Layer 1 passed)</span>
      </div>
      <div class="suppression-summary">
        Total near-misses: {{ report.sections.E_near_miss_analysis.total }}
        | Would TP: <span class="green">{{ report.sections.E_near_miss_analysis.tp_count }}</span>
          ({{ report.sections.E_near_miss_analysis.tp_rate }}%)
        | Would SL: <span class="red">{{ report.sections.E_near_miss_analysis.sl_count }}</span>
        | Expire: {{ report.sections.E_near_miss_analysis.expire_count }}
      </div>

      <!-- Zero-score components on profitable near-misses -->
      <div class="near-miss-zeros" *ngIf="report.sections.E_near_miss_analysis.zero_components.length > 0">
        <div class="insight-title">COMPONENTS THAT SCORED 0 ON NEAR-MISS WOULD-TP EVENTS</div>
        <div class="threshold-table">
          <div class="thresh-row header nm-grid">
            <span>Component</span><span>Scored 0 on</span><span>% of NM TPs</span><span>Max Pts</span><span>Avg When Active</span>
          </div>
          <div *ngFor="let z of report.sections.E_near_miss_analysis.zero_components" class="thresh-row nm-grid"
               [class.danger-row]="z.pct_of_near_miss_tp >= 50">
            <span class="comp-name">{{ compLabel(z.component) }}</span>
            <span>{{ z.zero_count }} of {{ report.sections.E_near_miss_analysis.tp_count }}</span>
            <span [class.red]="z.pct_of_near_miss_tp >= 50">{{ z.pct_of_near_miss_tp }}%</span>
            <span>{{ z.max_possible_pts }} pts</span>
            <span class="green">{{ z.avg_on_tp_when_nonzero }} pts</span>
          </div>
        </div>
      </div>

      <!-- Gap analysis -->
      <div class="gap-analysis" *ngIf="report.sections.E_near_miss_analysis.gap_analysis.length > 0">
        <div class="insight-title">GAP ANALYSIS — TOP NEAR-MISS WOULD-TP EVENTS</div>
        <div *ngFor="let g of report.sections.E_near_miss_analysis.gap_analysis.slice(0, 8)" class="gap-row">
          <span class="gap-score">Score {{ g.score }}</span>
          <span class="gap-delta red">gap: {{ g.gap_to_threshold }} pts</span>
          <span class="gap-hypo green">hypothetical: {{ g.hypothetical_score }}</span>
          <span class="gap-zeros">zeroed: {{ g.zero_components.join(', ') }}</span>
          <span class="gap-mfe" *ngIf="g.mfe_pct">MFE: {{ g.mfe_pct }}%</span>
          <span class="gap-speed" *ngIf="g.resolution_time_s">{{ g.resolution_time_s }}s to TP</span>
        </div>
      </div>
    </div>

    <!-- ── SECTION F: DIAGNOSTICS ────────────────────────── -->
    <div class="panel section-f" *ngIf="report.sections.F_diagnostics">
      <div class="panel-header section-header-f">
        <span>DIAGNOSTICS — TP SPEED / PARTIAL MOVES / CLUSTERS / STREAKS</span>
      </div>

      <!-- TP Speed -->
      <div class="diag-section" *ngIf="report.sections.F_diagnostics.tp_speed?.total_tp > 0">
        <div class="insight-title">TP SPEED ANALYSIS</div>
        <div class="diag-grid">
          <div class="insight-card">
            <div class="insight-val green">{{ report.sections.F_diagnostics.tp_speed.fast_pct }}%</div>
            <div class="insight-lbl">Fast TP (&lt;30s)</div>
          </div>
          <div class="insight-card">
            <div class="insight-val orange">{{ report.sections.F_diagnostics.tp_speed.slow_pct }}%</div>
            <div class="insight-lbl">Slow TP (&gt;120s)</div>
          </div>
          <div class="insight-card">
            <div class="insight-val">{{ report.sections.F_diagnostics.tp_speed.avg_speed_s }}s</div>
            <div class="insight-lbl">Avg Resolution</div>
          </div>
        </div>
        <div class="regime-row" *ngIf="report.sections.F_diagnostics.tp_speed.by_regime">
          <span *ngFor="let kv of objectEntries(report.sections.F_diagnostics.tp_speed.by_regime)" class="regime-chip">
            {{ kv[0] }}: avg {{ kv[1].avg_speed_s }}s (n={{ kv[1].n }})
          </span>
        </div>
      </div>

      <!-- Partial Moves -->
      <div class="diag-section" *ngIf="report.sections.F_diagnostics.partial_moves?.total_expires > 0">
        <div class="insight-title">PARTIAL MOVES ON EXPIRY</div>
        <div class="diag-grid">
          <div class="insight-card">
            <div class="insight-val orange">{{ report.sections.F_diagnostics.partial_moves.high_mfe_pct }}%</div>
            <div class="insight-lbl">Almost Won</div>
            <div class="insight-desc">Moved &gt;60% toward TP then retraced</div>
          </div>
          <div class="insight-card">
            <div class="insight-val" style="color: var(--text-muted)">{{ report.sections.F_diagnostics.partial_moves.low_mfe_pct }}%</div>
            <div class="insight-lbl">Went Sideways</div>
            <div class="insight-desc">Barely moved — correctly marginal</div>
          </div>
        </div>
      </div>

      <!-- Signal Clusters -->
      <div class="diag-section" *ngIf="report.sections.F_diagnostics.signal_clusters?.length > 0">
        <div class="insight-title">SIGNAL CLUSTERING (3+ SL within 2 min)</div>
        <div *ngFor="let c of report.sections.F_diagnostics.signal_clusters" class="cluster-alert">
          <span class="red">{{ c.size }} consecutive SL</span> in {{ c.vol_regime }} vol
          <span *ngIf="c.same_direction" class="red"> — same direction (regime shift blind spot)</span>
          <span *ngIf="!c.same_direction" class="orange"> — mixed direction (choppy market)</span>
        </div>
      </div>

      <!-- Loss Streaks -->
      <div class="diag-section" *ngIf="report.sections.F_diagnostics.loss_streaks?.length > 0">
        <div class="insight-title">CONSECUTIVE LOSS STREAKS (5+ SL same regime)</div>
        <div *ngFor="let s of report.sections.F_diagnostics.loss_streaks" class="cluster-alert">
          <span class="red">{{ s.length }} consecutive SL</span>
          in {{ s.vol_regime }} vol / {{ s.time_session }} session
          <span class="text-muted"> — top components: {{ s.top_scoring_components[0]?.component }}</span>
        </div>
      </div>
    </div>

    <!-- ── BACKTEST SESSIONS ─────────────────────────────── -->
    <div class="panel">
      <div class="panel-header" style="cursor:pointer" (click)="showSessions = !showSessions">
        <span>BACKTEST SESSIONS {{ showSessions ? '▲' : '▼' }}</span>
      </div>
      <div *ngIf="showSessions" class="sessions-table">
        <div *ngIf="sessions.length === 0" class="section-empty">
          No backtest sessions yet. The engine runs every hour.
        </div>
        <div class="sess-row header" *ngIf="sessions.length > 0">
          <span>Session</span><span>Events</span><span>Missed</span><span>Autopsy</span><span>TP</span><span>SL</span>
        </div>
        <div *ngFor="let s of sessions" class="sess-row">
          <span>{{ s.session_id }}</span>
          <span>{{ s.total_events }}</span>
          <span>{{ s.missed_opp_count }}</span>
          <span>{{ s.sl_autopsy_count }}</span>
          <span class="green">{{ s.tp_outcomes }}</span>
          <span class="red">{{ s.sl_outcomes }}</span>
        </div>
      </div>
    </div>

  </ng-container>

</div>
  `,
  styles: [`
    :host { display: block; padding: 12px; font-family: 'JetBrains Mono', monospace; }

    .bt-root { display: flex; flex-direction: column; gap: 10px; max-width: 1200px; margin: 0 auto; }

    .bt-header {
      display: flex; align-items: center; gap: 10px;
      padding: 8px 12px; background: var(--bg-panel);
      border: 1px solid #1e293b; border-radius: 4px;
    }
    .bt-title { font-size: 0.7rem; font-weight: 700; letter-spacing: 2px; color: var(--text-secondary); flex: 1; }
    .refresh-btn {
      padding: 6px 14px; background: var(--accent); border: none; color: white;
      font-family: inherit; font-size: 0.65rem; font-weight: 700; letter-spacing: 1px;
      cursor: pointer; border-radius: 3px;
    }
    .refresh-btn:disabled { opacity: 0.5; cursor: default; }

    .empty-state { padding: 24px; text-align: center; color: var(--text-muted); font-size: 0.72rem; }

    /* Summary bar */
    .summary-bar { display: flex; gap: 8px; flex-wrap: wrap; }
    .stat-card {
      flex: 1; min-width: 100px; padding: 10px 14px;
      background: var(--bg-card); border: 1px solid #1e293b; border-radius: 4px;
      display: flex; flex-direction: column; gap: 2px;
    }
    .stat-val { font-size: 1.1rem; font-weight: 700; color: var(--text-bright); }
    .stat-lbl { font-size: 0.58rem; color: var(--text-muted); letter-spacing: 1px; }
    .stat-card.green { border-color: #166534; }
    .stat-card.green .stat-val { color: var(--success); }
    .stat-card.red { border-color: #7f1d1d; }
    .stat-card.red .stat-val { color: var(--danger); }
    .stat-card.orange { border-color: #78350f; }
    .stat-card.orange .stat-val { color: var(--warning); }
    .stat-card.blue { border-color: #1e3a5f; }
    .stat-card.blue .stat-val { color: var(--accent); }

    /* Panels */
    .panel {
      background: var(--bg-panel); border: 1px solid #1e293b; border-radius: 4px;
      overflow: hidden;
    }
    .panel-header {
      display: flex; justify-content: space-between; align-items: center;
      padding: 8px 12px; background: var(--bg-secondary);
      font-size: 0.62rem; font-weight: 700; letter-spacing: 1.5px; color: var(--text-secondary);
    }
    .section-empty { padding: 16px; color: var(--text-muted); font-size: 0.65rem; font-style: italic; }

    /* Section colors */
    .section-header-a { border-left: 3px solid #22c55e; }
    .section-header-b { border-left: 3px solid #f59e0b; }
    .section-header-s { border-left: 3px solid #ef4444; }
    .section-header-c { border-left: 3px solid #3b82f6; }
    .section-header-d { border-left: 3px solid #a855f7; }
    .section-header-e { border-left: 3px solid #7c3aed; }
    .section-header-f { border-left: 3px solid #06b6d4; }

    /* Signal cards (Section A/B) */
    .signal-card { padding: 12px; border-bottom: 1px solid #0f172a; }
    .signal-card.weak { opacity: 0.8; }
    .signal-header {
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
      margin-bottom: 6px;
    }
    .signal-idx { font-size: 0.65rem; color: var(--text-muted); }
    .comp-name { font-size: 0.72rem; font-weight: 700; color: var(--text-primary); }
    .weight-change { font-size: 0.65rem; color: var(--text-secondary); }
    .weight-current { font-size: 0.65rem; color: var(--text-muted); }
    .confidence-badge {
      font-size: 0.55rem; font-weight: 700; padding: 2px 8px; border-radius: 3px;
      letter-spacing: 1px;
    }
    .conf-high { background: rgba(34, 197, 94, 0.15); color: #22c55e; }
    .conf-medium { background: rgba(245, 158, 11, 0.15); color: #f59e0b; }
    .conf-low { background: rgba(100, 116, 139, 0.15); color: #94a3b8; }

    .signal-body { font-size: 0.63rem; color: var(--text-secondary); }
    .signal-reason { margin-bottom: 4px; }
    .signal-delta { font-weight: 600; margin-bottom: 6px; }
    .regime-row { display: flex; gap: 6px; flex-wrap: wrap; }
    .regime-chip {
      font-size: 0.58rem; padding: 2px 8px; background: var(--bg-primary);
      border-radius: 3px; color: var(--text-muted);
    }
    .weak-note { margin-top: 6px; font-style: italic; color: var(--text-muted); font-size: 0.6rem; }

    /* Section C: Threshold table */
    .threshold-table { padding: 12px; }
    .thresh-row {
      display: grid; grid-template-columns: 100px 55px 55px 55px 60px 80px 1fr;
      gap: 8px; padding: 6px 0; font-size: 0.63rem; border-bottom: 1px solid #0f172a;
      align-items: center;
    }
    .section-c .thresh-row {
      grid-template-columns: 80px 70px 50px 1fr;
      gap: 10px;
    }
    .thresh-row.header {
      font-size: 0.58rem; color: var(--text-muted); letter-spacing: 1px; font-weight: 700;
    }
    .thresh-row.danger-row { border-left: 2px solid var(--danger); padding-left: 8px; }
    .thresh-row.good-row { border-left: 2px solid var(--success); padding-left: 8px; }
    .action-text { color: var(--text-muted); font-size: 0.6rem; }
    .thresh-note {
      padding: 10px 12px; font-size: 0.6rem; color: var(--text-muted);
      border-top: 1px solid #1e293b; font-style: italic;
    }

    /* Suppression section */
    .suppression-summary { padding: 12px; font-size: 0.65rem; color: var(--text-secondary); }
    .reason-label { font-weight: 700; color: var(--text-primary); font-size: 0.63rem; }

    /* Section D */
    .residual-stats { padding: 12px; font-size: 0.65rem; color: var(--text-secondary); display: flex; gap: 8px; flex-wrap: wrap; }
    .explained-var { color: var(--accent); }
    .suppression-insight { padding: 0 12px 12px; }
    .insight-dominant { font-size: 0.7rem; color: var(--text-primary); padding: 8px 12px; background: var(--bg-card); border-left: 3px solid #ef4444; border-radius: 4px; }
    .misleading-section { padding: 0 12px 12px; }
    .misleading-row {
      display: flex; gap: 10px; align-items: center; padding: 4px 0;
      font-size: 0.63rem; border-bottom: 1px solid #0f172a;
    }
    .text-muted { color: var(--text-muted); }

    /* Section E: Near-miss */
    .nm-grid { grid-template-columns: 120px 80px 80px 60px 90px !important; }
    .near-miss-zeros, .gap-analysis { padding: 0 12px 12px; }
    .gap-row {
      display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
      padding: 4px 0; font-size: 0.62rem; border-bottom: 1px solid #0f172a;
    }
    .gap-score { font-weight: 700; color: var(--text-primary); }
    .gap-delta { font-weight: 600; }
    .gap-hypo { font-weight: 600; }
    .gap-zeros { color: var(--text-muted); font-size: 0.58rem; }
    .gap-mfe, .gap-speed { font-size: 0.58rem; color: var(--accent); }

    /* Section F: Diagnostics */
    .diag-section { padding: 12px; border-bottom: 1px solid #0f172a; }
    .diag-section:last-child { border-bottom: none; }
    .diag-grid { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 6px; }
    .cluster-alert {
      padding: 6px 10px; font-size: 0.63rem; border-left: 3px solid var(--danger);
      background: var(--bg-card); margin-bottom: 4px; border-radius: 0 4px 4px 0;
    }

    .autopsy-insights { padding: 0 12px 12px; }
    .insight-title {
      font-size: 0.6rem; font-weight: 700; letter-spacing: 1.5px;
      color: var(--text-muted); margin-bottom: 10px;
    }
    .insight-grid { display: flex; gap: 10px; flex-wrap: wrap; }
    .insight-card {
      flex: 1; min-width: 150px; padding: 12px; background: var(--bg-card);
      border: 1px solid #1e293b; border-radius: 4px; text-align: center;
    }
    .insight-val { font-size: 1.3rem; font-weight: 700; }
    .insight-lbl { font-size: 0.65rem; font-weight: 700; color: var(--text-primary); margin: 4px 0 2px; }
    .insight-desc { font-size: 0.55rem; color: var(--text-muted); }

    .candidates { padding: 0 12px 12px; }
    .candidates-title {
      font-size: 0.6rem; font-weight: 700; letter-spacing: 1.5px;
      color: var(--text-muted); margin-bottom: 10px;
    }
    .candidate-card {
      padding: 10px; margin-bottom: 8px; background: var(--bg-card);
      border: 1px solid #1e293b; border-left: 3px solid #a855f7; border-radius: 4px;
    }
    .cand-name { font-size: 0.68rem; font-weight: 700; color: var(--text-primary); margin-bottom: 4px; }
    .cand-desc { font-size: 0.62rem; color: var(--text-secondary); margin-bottom: 4px; }
    .cand-evidence { font-size: 0.58rem; color: var(--text-muted); font-style: italic; }
    .cand-status {
      display: inline-block; margin-top: 4px; font-size: 0.55rem; padding: 2px 8px;
      background: rgba(168, 85, 247, 0.15); color: #a855f7; border-radius: 3px;
      font-weight: 700; letter-spacing: 1px;
    }
    .cand-source {
      display: inline-block; margin-top: 4px; margin-left: 6px; font-size: 0.5rem; padding: 2px 6px;
      background: rgba(239, 68, 68, 0.15); color: #ef4444; border-radius: 3px;
      font-weight: 700; letter-spacing: 1px;
    }
    .cand-source.structural { background: rgba(100, 116, 139, 0.15); color: #94a3b8; }

    .clustering-grid { display: flex; gap: 10px; padding: 0 12px 12px; }
    .cluster-card {
      flex: 1; padding: 10px; background: var(--bg-card);
      border: 1px solid #1e293b; border-radius: 4px;
    }
    .cluster-title { font-size: 0.6rem; font-weight: 700; color: var(--text-muted); margin-bottom: 6px; }
    .cluster-row {
      display: flex; justify-content: space-between; font-size: 0.62rem;
      padding: 2px 0; border-bottom: 1px solid #0f172a;
    }

    /* Sessions */
    .sessions-table { padding: 12px; }
    .sess-row {
      display: grid; grid-template-columns: 120px repeat(5, 60px);
      gap: 8px; padding: 4px 0; font-size: 0.63rem; border-bottom: 1px solid #0f172a;
    }
    .sess-row.header { font-size: 0.58rem; color: var(--text-muted); letter-spacing: 1px; }

    /* Utilities */
    .green { color: var(--success) !important; }
    .red { color: var(--danger) !important; }
    .orange { color: var(--warning) !important; }
  `]
})
export class Backtest implements OnInit {
  report: any = null;
  sessions: any[] = [];
  loading = false;
  showSessions = false;
  minEvents = 50;

  constructor(private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    this.loadReport();
    this.loadSessions();
  }

  async loadReport() {
    this.loading = true;
    this.cdr.detectChanges();
    try {
      const res = await fetch('http://localhost:8000/api/backtest/report');
      if (res.ok) this.report = await res.json();
    } catch (e) {
      console.error('[Backtest] Report load failed:', e);
    } finally {
      this.loading = false;
      this.cdr.detectChanges();
    }
  }

  async loadSessions() {
    try {
      const res = await fetch('http://localhost:8000/api/backtest/sessions');
      if (res.ok) this.sessions = await res.json();
    } catch (e) {
      console.error('[Backtest] Sessions load failed:', e);
    }
    this.cdr.detectChanges();
  }

  compLabel(key: string): string {
    return COMP_LABELS[key] || key;
  }

  objectEntries(obj: Record<string, any>): [string, any][] {
    return obj ? Object.entries(obj) : [];
  }
}
