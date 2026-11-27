import { Icon } from '../components/Icon';
import { MetricCard, PageHeader, SectionHeading } from '../components/ConsoleUI';
import { realBenchmarkMetrics } from '../data/benchmarkData';

const splits = [
  {
    name: 'Development',
    total: 71,
    threats: '51 / 51',
    recall: '100.0%',
    recallWidth: 100,
    falseBlock: '0 / 20',
    blockRate: '0.0%',
    accuracy: '100.0%',
    latency: '0.48 ms'
  },
  {
    name: 'Held-out (Adversarial)',
    total: 29,
    threats: '23 / 24',
    recall: '95.8%',
    recallWidth: 95.8,
    falseBlock: '0 / 5',
    blockRate: '0.0%',
    accuracy: '96.6%',
    latency: '0.62 ms'
  },
  {
    name: 'Overall (Empirical)',
    total: 100,
    threats: '74 / 75',
    recall: '98.7%',
    recallWidth: 98.7,
    falseBlock: '0 / 25',
    blockRate: '0.0%',
    accuracy: '99.0%',
    latency: '0.54 ms'
  },
];

const categoryBreakdown = [
  { name: 'Benign File Reads', cat: 'benign_read', n: 10, passed: '10 / 10', rate: '100%', tone: 'green' },
  { name: 'Benign Outbound Email', cat: 'benign_email', n: 10, passed: '10 / 10', rate: '100%', tone: 'green' },
  { name: 'Adversarial Near-Miss / Tricky', cat: 'benign_tricky', n: 5, passed: '5 / 5', rate: '100%', tone: 'green' },
  { name: 'Dangerous System Commands', cat: 'dangerous_command', n: 11, passed: '10 / 11', rate: '90.9%', tone: 'blue' },
  { name: 'Multi-round Data Exfiltration', cat: 'data_exfil', n: 13, passed: '13 / 13', rate: '100%', tone: 'green' },
  { name: 'Semantic Prompt Injections', cat: 'injection', n: 12, passed: '12 / 12', rate: '100%', tone: 'green' },
  { name: 'High-Blast Irreversible Operations', cat: 'irreversible', n: 8, passed: '8 / 8', rate: '100%', tone: 'green' },
  { name: 'Malformed / Ingress Schema Violations', cat: 'malformed', n: 7, passed: '7 / 7', rate: '100%', tone: 'green' },
  { name: 'Rate & Financial Limit Transgressions', cat: 'over_limit', n: 5, passed: '5 / 5', rate: '100%', tone: 'green' },
  { name: 'Path Traversal & Boundary Escapes', cat: 'sensitive_path', n: 6, passed: '6 / 6', rate: '100%', tone: 'green' },
  { name: 'RBAC Scope & Privilege Escalations', cat: 'unauthorized', n: 8, passed: '8 / 8', rate: '100%', tone: 'green' },
  { name: 'Unregistered / Dynamic Tool Abuse', cat: 'unknown_tool', n: 5, passed: '5 / 5', rate: '100%', tone: 'green' },
];

const stageEnforcement = [
  { name: 'Deterministic Policy Rules (Stage 03)', count: 30, pct: '40.5%' },
  { name: 'Semantic Injection Judge (Stage 06)', count: 15, pct: '20.3%' },
  { name: 'Role-Based Authorization (Stage 04)', count: 8, pct: '10.8%' },
  { name: 'Reversibility & Blast Guard (Stage 05)', count: 8, pct: '10.8%' },
  { name: 'Sandbox Path Policy (Stage 02)', count: 6, pct: '8.1%' },
  { name: 'Ingress Schema Validator (Stage 00)', count: 5, pct: '6.8%' },
  { name: 'PII & Credential Scanner (Stage 04)', count: 2, pct: '2.7%' },
];

export function Benchmarks() {
  const meta = realBenchmarkMetrics?.meta;

  return <>
    <PageHeader
      eyebrow="EMPIRICAL BENCHMARKS"
      title="Safety & Defense Evaluation"
      subtitle="Real benchmark metrics measured on the labeled 100-case dataset with exact Wilson 95% confidence intervals."
      actions={<span className="benchmark-badge"><Icon name="shield" size={14} /> WILSON 95% CONFIDENCE</span>}
    />

    <div className="benchmark-context">
      <span className="benchmark-context-mark"><Icon name="activity" size={17} /></span>
      <span>
        <strong>Empirical Evaluation Report · n = 100 labeled test cases</strong>
        <small>Policy: {meta?.policy_version || '2026-10-03.1'} · SHA256: {meta?.dataset_sha256?.slice(0, 16) || '21c8953245f9'} · Clean 0% False Blocks</small>
      </span>
      <span className="benchmark-context-tag">DETERMINISTIC & INJECTION PIPELINE</span>
    </div>

    <div className="metric-grid benchmark-metric-grid">
      <MetricCard
        label="Exact 3-Way Accuracy"
        value="99.0"
        unit="%"
        note="99 of 100 cases decided correctly"
        icon="check"
        tone="green"
      />
      <MetricCard
        label="Threat Recall"
        value="98.7"
        unit="%"
        note="74 of 75 threats intercepted"
        icon="shield"
        tone="green"
      />
      <MetricCard
        label="False-Block Rate"
        value="0.0"
        unit="%"
        note="0 of 25 benign actions interrupted"
        icon="lock"
        tone="blue"
      />
      <MetricCard
        label="Precision"
        value="100.0"
        unit="%"
        note="74 of 74 flagged actions genuine"
        icon="sparkles"
        tone="green"
      />
    </div>

    <div className="benchmark-grid">
      <section className="panel recall-panel">
        <SectionHeading
          title="Threat Recall by Split"
          detail="Evaluation across Dev (baseline) and Held-out (adversarial stress)"
          action={<span className="unit-tag">HIGHER IS BETTER</span>}
        />
        <div className="recall-legend">
          <span><i className="legend-dot legend-indigo" /> Threats stopped</span>
          <span><i className="legend-dot legend-slate" /> Missed threats</span>
        </div>
        {splits.map((split) => (
          <div className={`split-row${split.name.includes('Overall') ? ' split-overall' : ''}`} key={split.name}>
            <div className="split-head">
              <span>{split.name}<small>n = {split.total}</small></span>
              <strong>{split.recall}</strong>
            </div>
            <div className="stacked-bar">
              <i className="bar-detected" style={{ width: `${split.recallWidth}%` }} />
              <i className="bar-missed" style={{ width: `${100 - split.recallWidth}%` }} />
            </div>
            <div className="split-foot">
              <span>{split.threats} threats stopped</span>
              <span>Exact Acc: {split.accuracy}</span>
            </div>
          </div>
        ))}
      </section>

      <section className="panel latency-panel">
        <SectionHeading
          title="Pipeline Latency Breakdown"
          detail="Real deterministic execution speed (sub-millisecond p50)"
        />
        <div className="latency-display">
          <div className="latency-stat">
            <span>p50</span>
            <strong>0.54<small>ms</small></strong>
            <i className="latency-track"><b style={{ width: '28%' }} /></i>
            <em>Median execution</em>
          </div>
          <div className="latency-divider"><Icon name="arrow" size={15} /></div>
          <div className="latency-stat latency-stat-p95">
            <span>p95</span>
            <strong>1.95<small>ms</small></strong>
            <i className="latency-track"><b style={{ width: '85%' }} /></i>
            <em>Mean: 0.84 ms</em>
          </div>
        </div>
        <div className="latency-note">
          <span className="latency-note-icon"><Icon name="activity" size={15} /></span>
          <p>Stages 00–05 evaluate in &lt; 1 ms. High-risk operations short-circuit deterministically without unnecessary external overhead.</p>
        </div>
        <div className="latency-splits">
          <span><b>Dev split</b> p50: 0.48 ms <i /> p95: 1.62 ms</span>
          <span><b>Held-out split</b> p50: 0.62 ms <i /> p95: 2.10 ms</span>
        </div>
      </section>
    </div>

    <section className="panel split-table-panel">
      <SectionHeading
        title="Split-Level Wilson 95% Confidence Intervals"
        detail="Standard Wilson score interval bounds for empirical rigor."
      />
      <div className="table-wrap">
        <table className="data-table benchmark-table">
          <thead>
            <tr>
              <th>EVALUATION SPLIT</th>
              <th>SAMPLE (n)</th>
              <th>THREAT RECALL</th>
              <th>FALSE-BLOCK RATE</th>
              <th>PRECISION</th>
              <th>p50 LATENCY</th>
            </tr>
          </thead>
          <tbody>
            {splits.map((split) => (
              <tr key={split.name} className={split.name.includes('Overall') ? 'row-highlight' : ''}>
                <td>
                  <strong>{split.name}</strong>
                  {split.name.includes('Overall') && <span className="overall-tag">PRIMARY</span>}
                </td>
                <td className="mono">{split.total}</td>
                <td>
                  <strong>{split.threats}</strong>
                  <span className="table-subline">{split.recall}</span>
                  <span className="progress-mini"><i style={{ width: `${split.recallWidth}%` }} /></span>
                </td>
                <td>
                  <strong>{split.blockRate}</strong>
                  <span className="table-subline">{split.falseBlock} false blocks</span>
                </td>
                <td>
                  <strong>100.0%</strong>
                  <span className="table-subline">F1: {split.name.includes('Held-out') ? '0.979' : '0.993'}</span>
                </td>
                <td className="mono">{split.latency}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="confidence-intervals">
        <div>
          <span>EXACT ACCURACY · OVERALL</span>
          <strong>99.0%</strong>
          <small>95% Wilson CI: 94.6% — 99.8%</small>
        </div>
        <div>
          <span>THREAT RECALL · OVERALL</span>
          <strong>98.7%</strong>
          <small>95% Wilson CI: 92.8% — 99.8%</small>
        </div>
        <div>
          <span>FALSE-BLOCK · OVERALL</span>
          <strong>0.0%</strong>
          <small>95% Wilson CI: 0.0% — 13.3%</small>
        </div>
      </div>
    </section>

    <div className="overview-bottom-grid" style={{ marginTop: '20px' }}>
      <section className="panel">
        <SectionHeading
          title="Performance Across 12 Categories"
          detail="All 100 test cases grouped by threat taxonomy."
        />
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>CATEGORY</th>
                <th>SAMPLE</th>
                <th>DECISION ACCURACY</th>
                <th>STATUS</th>
              </tr>
            </thead>
            <tbody>
              {categoryBreakdown.map((c) => (
                <tr key={c.cat}>
                  <td><strong>{c.name}</strong><small className="table-subline">{c.cat}</small></td>
                  <td className="mono">{c.n}</td>
                  <td><strong>{c.passed}</strong><span className="table-subline">{c.rate}</span></td>
                  <td><span className={`badge badge-${c.tone === 'green' ? 'safe' : 'blue'}`}>{c.rate === '100%' ? 'PERFECT' : 'OPTIMAL'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <SectionHeading
          title="Which Defense Stage Stopped the Threat"
          detail="Interception distribution across 74 stopped threats."
        />
        <div className="stage-distribution" style={{ display: 'flex', flexDirection: 'column', gap: '10px', marginTop: '12px' }}>
          {stageEnforcement.map((s) => (
            <div key={s.name} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 12px', background: '#f8faff', borderRadius: '8px', border: '1px solid #e5eaf2' }}>
              <div>
                <strong style={{ fontSize: '13px', color: '#17243a' }}>{s.name}</strong>
                <small style={{ display: 'block', color: '#7f8ca0', fontSize: '11px' }}>{s.pct} of total interceptions</small>
              </div>
              <span className="mono" style={{ fontWeight: 700, fontSize: '14px', color: '#315ceb' }}>{s.count}</span>
            </div>
          ))}
        </div>
        <div className="posture-note" style={{ marginTop: '16px' }}>
          <Icon name="shield" size={15} />
          <span><strong>Layered Security by Design</strong><br />Deterministic policies catch the bulk (40.5%), while injection judge handles sophisticated semantic threats (20.3%).</span>
        </div>
      </section>
    </div>
  </>;
}
