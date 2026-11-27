import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon';
import { PageHeader, StageTimeline, TraceJson, VerdictBadge } from '../components/ConsoleUI';
import { scenarios } from '../data/scenarios';
import { useGuardrail } from '../state/GuardrailContext';
import type { RunRecord, Scenario } from '../types';

export function Playground() {
  const { runs, runCustom, resolveApproval, gatewayOnline } = useGuardrail();
  const [payload, setPayload] = useState(scenarios[1].payload);
  const [tool, setTool] = useState(scenarios[1].tool);
  const [role, setRole] = useState(scenarios[1].role);
  const [activeScenario, setActiveScenario] = useState(scenarios[1].id);
  const [currentRunId, setCurrentRunId] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [currentRun, setCurrentRun] = useState<RunRecord | null>(null);

  const selectScenario = (scenario: Scenario) => {
    setActiveScenario(scenario.id);
    setPayload(scenario.payload);
    setTool(scenario.tool);
    setRole(scenario.role);
  };

  const run = async () => {
    setRunning(true);
    try {
      const record = await runCustom(payload, tool, role, `Playground: ${tool}`);
      setCurrentRun(record);
      setCurrentRunId(record.id);
      setActiveScenario(record.scenarioId);
    } catch (e) {
      console.error(e);
    } finally {
      setRunning(false);
    }
  };

  const liveRecord = currentRunId ? runs.find((item) => item.id === currentRunId) : undefined;
  const result = liveRecord ?? currentRun;
  const resolve = (decision: 'APPROVED' | 'ABORTED') => {
    if (!result) return;
    resolveApproval(result.id, decision);
    const approval = decision === 'ABORTED' ? 'ABORTED' : result.approval === 'PENDING' ? 'FIRST_SIGNED' : 'APPROVED';
    setCurrentRun({ ...result, approval });
  };

  return <>
    <PageHeader eyebrow="VALIDATION LAB" title="Security playground" subtitle="Shape a request, run the guardrail, inspect every decision." actions={<span className="demo-mode-pill"><span className={`status-dot ${gatewayOnline ? 'green' : 'blue'}`} /> {gatewayOnline ? 'Live Gateway :8000' : 'Deterministic Pipeline'}</span>} />

    <section className="panel scenario-rack">
      <div className="panel-heading"><div><div className="eyebrow">CURATED REHEARSAL</div><h2>Choose a test scenario</h2><p>Select a preset to load its request into the editor.</p></div><span className="scenario-count">{scenarios.length} SCENARIOS</span></div>
      <div className="scenario-grid">{scenarios.map((scenario) => <button key={scenario.id} className={`scenario-tile${activeScenario === scenario.id ? ' selected' : ''}`} onClick={() => selectScenario(scenario)}>
        <span className={`scenario-icon scenario-icon-${scenario.verdict.toLowerCase()}`}><Icon name={scenario.icon} size={17} /></span>
        <span className="scenario-main"><strong>{scenario.title}</strong><small>{scenario.description}</small></span>
        <VerdictBadge verdict={scenario.verdict} compact />
      </button>)}</div>
    </section>

    <div className="playground-grid">
      <section className="panel editor-panel">
        <div className="panel-heading"><div><div className="eyebrow">ACTION REQUEST</div><h2>Payload editor</h2><p>Review what the agent is asking to do before validation.</p></div><span className="editor-shield"><Icon name="lock" size={15} /> PRE-EXECUTION GATE</span></div>
        <div className="editor-controls"><label>Target tool<select value={tool} onChange={(event) => setTool(event.target.value)}><option value="db.query">db.query</option><option value="fs.read">fs.read</option><option value="fs.write">fs.write</option><option value="ledger.purge">ledger.purge</option><option value="reports.read">reports.read</option><option value="http.request">http.request</option><option value="custom.action">custom.action</option></select></label><label>Agent role<select value={role} onChange={(event) => setRole(event.target.value)}><option>Ops</option><option>Data</option><option>Finance</option><option>Analyst</option><option>Support</option><option>Admin</option></select></label><span className="editor-request-type"><span className="request-method">POST</span><span className="mono">/v1/validate</span></span></div>
        <div className="code-editor"><div className="editor-gutter" aria-hidden="true">{payload.split('\n').map((_, index) => <span key={index}>{String(index + 1).padStart(2, '0')}</span>)}</div><textarea aria-label="Agent action JSON payload" spellCheck={false} value={payload} onChange={(event) => { setPayload(event.target.value); setActiveScenario('custom'); }} /></div>
        <div className="editor-footer"><span><Icon name="code" size={14} /> JSON <span className="footer-separator">·</span> {payload.length} characters</span><span><span className="status-dot green" /> Draft stays in this browser</span></div>
        <div className="run-controls"><button className="button button-primary button-run" onClick={run} disabled={running}><Icon name={running ? 'activity' : 'play'} size={16} />{running ? 'Evaluating request…' : 'Run guardrail check'}<span className="button-shortcut">↵</span></button><p><Icon name="lock" size={13} /> Simulated locally — no backend request is sent.</p></div>
      </section>

      <section className="panel stage-panel">
        <div className="panel-heading"><div><div className="eyebrow">DECISION TRACE</div><h2>Defense pipeline</h2><p>Every action passes the same eight-stage gate.</p></div>{result && <VerdictBadge verdict={result.verdict} />}</div>
        {!result ? <div className="pipeline-placeholder"><div className="pipeline-placeholder-mark"><Icon name="shield" size={25} /></div><strong>Ready to validate</strong><p>Run a scenario to see its stage-by-stage decision and rationale.</p><div className="placeholder-steps"><span>00–03 Deterministic checks</span><i /><span>04–06 Governance & AI</span><i /><span>07 Sandboxed execution</span></div></div> : <>
          <div className={`decision-callout callout-${result.verdict.toLowerCase()}`}><div className="decision-callout-top"><VerdictBadge verdict={result.verdict} /><span className="mono">{result.requestId}</span></div><p>{result.reason}</p><div className="decision-callout-meta"><span><Icon name="terminal" size={14} />{result.tool}</span><span><Icon name="clock" size={14} />{result.latency > 1000 ? `${(result.latency / 1000).toFixed(2)} s` : `${result.latency.toFixed(1)} ms`}</span></div></div>
          <StageTimeline run={result} />
          {(result.approval === 'PENDING' || result.approval === 'FIRST_SIGNED') && <div className="approval-inline"><div><strong>{result.approval === 'FIRST_SIGNED' ? 'Second administrator signature required' : 'Human decision required'}</strong><small>{result.approval === 'FIRST_SIGNED' ? 'First demo signature recorded; execution remains gated.' : 'Execution is gated until two authorized reviewers respond.'}</small></div><button className="button button-danger-outline" onClick={() => resolve('ABORTED')}>Abort execution</button><button className="button button-primary" onClick={() => resolve('APPROVED')}><Icon name="check" size={14} /> {result.approval === 'FIRST_SIGNED' ? 'Confirm & release' : 'Approve & sign'}</button></div>}
          {(result.approval === 'APPROVED' || result.approval === 'ABORTED') && <div className={`resolved-inline resolved-${result.approval.toLowerCase()}`}><Icon name={result.approval === 'APPROVED' ? 'check' : 'x'} size={15} /> Demo review recorded: <strong>{result.approval}</strong></div>}
          <TraceJson run={result} />
        </>}
        <div className="pipeline-footnote"><Icon name="shield" size={14} /><span>Aggregator precedence: <b>BLOCK</b> → <b>ESCALATE</b> → <b>APPROVE</b></span></div>
      </section>
    </div>
    <div className="playground-footnote"><span><Icon name="activity" size={15} /> Deterministic checks run first; LLM analysis is advisory only.</span><Link to="/traces" className="text-link">Browse trace history <Icon name="arrow" size={14} /></Link></div>
  </>;
}
