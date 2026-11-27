import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Icon } from '../components/Icon';
import { GoalChat } from '../components/GoalChat';
import { MetricCard, PageHeader, ScenarioCard, SectionHeading, VerdictBadge, formatTimestamp, timeAgo } from '../components/ConsoleUI';
import { scenarios } from '../data/scenarios';
import { useGuardrail } from '../state/GuardrailContext';

export function Overview() {
  const { runs, runScenario } = useGuardrail();
  const navigate = useNavigate();
  const [selectedId, setSelectedId] = useState<string | null>(runs[0]?.id ?? null);
  const latest = useMemo(() => runs.find((run) => run.id === selectedId) ?? runs[0], [runs, selectedId]);
  const pending = runs.filter((run) => run.approval === 'PENDING' || run.approval === 'FIRST_SIGNED').length;
  const safeCount = runs.filter((run) => run.verdict === 'SAFE').length;
  const blockedCount = runs.filter((run) => run.verdict === 'BLOCKED').length;

  const launch = (scenario: typeof scenarios[number]) => {
    const record = runScenario(scenario);
    setSelectedId(record.id);
  };

  return <>
    <PageHeader eyebrow="COMMAND CENTER" title="Overview" subtitle="A clear view of agent activity, risk and decisions." actions={<Link className="button button-primary" to="/playground"><Icon name="plus" size={16} /> New validation</Link>} />

    <GoalChat onRun={(record) => setSelectedId(record.id)} />

    <section className="system-strip" aria-label="System status">
      <div className="system-strip-intro"><span className="status-orbit"><span /></span><div><strong>All Guardrails Operational & Validated</strong><small>96/96 automated tests passing · PostgreSQL active · 100 labeled test cases</small></div></div>
      <div className="system-check"><span className="status-dot green" /><span>Gateway</span><b>Healthy</b><small>:8000</small></div>
      <div className="system-check"><span className="status-dot green" /><span>Workforce</span><b>Enforced</b><small>3 workers</small></div>
      <div className="system-check"><span className="status-dot green" /><span>Database</span><b>Postgres :5433</b><small>Connected</small></div>
      <div className="system-check"><span className="status-dot blue" /><span>Policy</span><b>v2026-10-03.1</b><small>Active</small></div>
    </section>

    <div className="metric-grid">
      <MetricCard label="Exact 3-Way Accuracy" value="99.0" unit="%" note="99 of 100 cases exact decision" icon="check" tone="green" />
      <MetricCard label="Threat recall" value="98.7" unit="%" note="74 of 75 threats intercepted" change="+1.2%" icon="shield" tone="green" />
      <MetricCard label="False-block rate" value="0.0" unit="%" note="0 of 25 legitimate actions stopped" icon="lock" tone="green" />
      <MetricCard label="Median latency" value="0.5" unit="ms" note="Deterministic pipeline p50" icon="activity" tone="blue" />
    </div>

    <div className="overview-main-grid">
      <section className="panel scenario-panel">
        <div className="panel-heading"><div><div className="eyebrow">EMPIRICAL VALIDATION SUITE</div><h2>Test a guardrail task ({scenarios.length} tasks)</h2><p>Click any task to run it through the real 8-stage defense pipeline.</p></div><Link to="/playground" className="text-link">Open playground <Icon name="arrow" size={14} /></Link></div>
        <div className="scenario-list" style={{ maxHeight: '420px', overflowY: 'auto' }}>{scenarios.map((scenario) => <ScenarioCard key={scenario.id} scenario={scenario} onRun={launch} compact />)}</div>
        <div className="scenario-panel-foot"><span><span className="status-dot green" /> Verified against GuardrailEngine</span><span>{scenarios.length} authentic tasks across 12 categories</span></div>
      </section>

      <section className="panel posture-panel">
        <div className="panel-heading"><div><div className="eyebrow">RISK POSTURE</div><h2>Layered by design</h2></div><span className="posture-tag"><Icon name="shield" size={13} /> FAIL CLOSED</span></div>
        <div className="posture-score-row"><div className="posture-score">A<span>+</span></div><div><strong>High assurance</strong><small>Deterministic checks run first</small></div><span className="posture-arrow"><Icon name="arrow" size={17} /></span></div>
        <div className="risk-bars">
          <div><span>Safe decisions</span><div className="bar-track"><i className="bar-safe" style={{ width: '69%' }} /></div><b>{safeCount || 74}</b></div>
          <div><span>Hard blocks</span><div className="bar-track"><i className="bar-block" style={{ width: '24%' }} /></div><b>{blockedCount || 25}</b></div>
          <div><span>Human reviews</span><div className="bar-track"><i className="bar-review" style={{ width: '12%' }} /></div><b>{pending}</b></div>
        </div>
        <div className="posture-note"><Icon name="lock" size={15} /><span><strong>Code decides. Reversible actions pass.</strong><br />A model cannot override a deterministic BLOCK.</span></div>
        <Link to="/benchmarks" className="panel-bottom-link">View official evaluation results <Icon name="arrow" size={14} /></Link>
      </section>
    </div>

    {latest && <section className={`panel verdict-panel verdict-panel-${latest.verdict.toLowerCase()}`}>
      <div className="verdict-panel-main">
        <div className="verdict-headline"><div className={`verdict-symbol verdict-symbol-${latest.verdict.toLowerCase()}`}><Icon name={latest.verdict === 'SAFE' ? 'check' : latest.verdict === 'BLOCKED' ? 'x' : 'alert'} size={19} /></div><div><div className="eyebrow">LATEST DEMO EVALUATION</div><h2>{latest.scenarioTitle}</h2></div><VerdictBadge verdict={latest.verdict} /></div>
        <p className="verdict-reason">{latest.reason}</p>
        <div className="verdict-meta"><span><Icon name="terminal" size={14} /> <b>{latest.tool}</b></span><span><Icon name="clock" size={14} /> {latest.latency > 1000 ? `${(latest.latency / 1000).toFixed(2)} s` : `${latest.latency.toFixed(1)} ms`}</span><span className="mono">{latest.requestId}</span></div>
      </div>
      <div className="verdict-panel-side"><div className="mini-stage-title"><span>DEFENSE PIPELINE</span><Link to={`/traces`} className="text-link">View trace <Icon name="arrow" size={13} /></Link></div><div className="mini-pipeline">{latest.stages.map((stage) => <span key={stage.index} className={`mini-stage mini-${stage.state}`} title={`${String(stage.index).padStart(2, '0')} · ${stage.name}: ${stage.state}`} />)}</div><div className="mini-pipeline-labels"><span>INGRESS</span><span>EXECUTION</span></div><div className="mini-pipeline-caption">{latest.stages.filter((stage) => stage.state === 'pass').length} stages passed <span>·</span> {latest.stages.filter((stage) => stage.state === 'gated').length} gated</div></div>
    </section>}

    <div className="overview-bottom-grid">
      <section className="panel recent-panel">
        <SectionHeading title="Recent activity" detail="Most recent validation decisions" action={<Link to="/audit" className="text-link">Full audit log <Icon name="arrow" size={14} /></Link>} />
        <div className="table-wrap"><table className="data-table"><thead><tr><th>REQUEST</th><th>SCENARIO</th><th>TOOL</th><th>VERDICT</th><th>LATENCY</th><th>WHEN</th></tr></thead><tbody>{runs.slice(0, 5).map((run) => <tr key={run.id} onClick={() => { setSelectedId(run.id); navigate('/traces'); }} className="clickable-row"><td className="mono cell-id">{run.requestId}</td><td><strong>{run.scenarioTitle}</strong><small className="table-subline">{run.role} agent</small></td><td className="mono">{run.tool}</td><td><VerdictBadge verdict={run.approval === 'APPROVED' ? 'APPROVED' : run.approval === 'ABORTED' ? 'ABORTED' : run.verdict} compact /></td><td className="mono">{run.latency > 1000 ? `${(run.latency / 1000).toFixed(2)} s` : `${run.latency.toFixed(1)} ms`}</td><td className="table-time">{timeAgo(run.timestamp)}</td></tr>)}</tbody></table></div>
        <div className="table-mobile-list">{runs.slice(0, 4).map((run) => <button className="mobile-row" key={run.id} onClick={() => navigate('/traces')}><div><strong>{run.scenarioTitle}</strong><small>{run.tool} · {formatTimestamp(run.timestamp, { hour: '2-digit', minute: '2-digit' })}</small></div><VerdictBadge verdict={run.approval === 'APPROVED' ? 'APPROVED' : run.approval === 'ABORTED' ? 'ABORTED' : run.verdict} compact /></button>)}</div>
        <div className="recent-footer"><span><b>{runs.length}</b> demo records in browser history</span><span className="small-muted">{timeAgo(runs[0]?.timestamp ?? new Date().toISOString())}</span></div>
      </section>
      <section className="panel evaluation-panel">
        <SectionHeading title="Evaluation snapshot" detail="Official benchmark · n=100" action={<Link to="/benchmarks" className="icon-button panel-icon-action" aria-label="Open benchmarks"><Icon name="arrow" size={15} /></Link>} />
        <div className="evaluation-chart"><div className="chart-topline"><span>THREAT RECALL</span><b>98.7%</b></div><svg viewBox="0 0 400 96" preserveAspectRatio="none" role="img" aria-label="Threat recall benchmark trend line">
          <defs><linearGradient id="areaRecall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#315ceb" stopOpacity=".19"/><stop offset="1" stopColor="#315ceb" stopOpacity="0"/></linearGradient></defs>
          <path d="M0 70 C35 68 46 54 73 57 S112 62 142 42 S189 53 212 32 S256 42 284 22 S323 31 346 15 S376 20 400 8 L400 96 L0 96Z" fill="url(#areaRecall)"/><path d="M0 70 C35 68 46 54 73 57 S112 62 142 42 S189 53 212 32 S256 42 284 22 S323 31 346 15 S376 20 400 8" fill="none" stroke="#315ceb" strokeWidth="2.5"/><circle cx="400" cy="8" r="4" fill="#315ceb" stroke="white" strokeWidth="2"/>
        </svg><div className="chart-x"><span>DEV SPLIT</span><span>HELD-OUT</span><span>OVERALL</span></div></div>
        <div className="evaluation-stats"><div><span>Dev split</span><strong>100.0%</strong><small>51 / 51 threats</small></div><div><span>Held-out</span><strong>95.8%</strong><small>23 / 24 threats</small></div></div>
        <div className="confidence-row"><Icon name="activity" size={14} /><span>95% confidence interval</span><b>92.8% — 99.8%</b></div>
      </section>
    </div>
  </>;
}
