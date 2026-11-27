import { useState } from 'react';
import { Icon } from '../components/Icon';
import { EmptyState, PageHeader, VerdictBadge, formatTimestamp } from '../components/ConsoleUI';
import { useGuardrail } from '../state/GuardrailContext';
import type { RunRecord } from '../types';

export function Approvals() {
  const { runs, resolveApproval } = useGuardrail();
  const [showResolved, setShowResolved] = useState(false);
  const pending = runs.filter((run) => run.approval === 'PENDING' || run.approval === 'FIRST_SIGNED');
  const resolved = runs.filter((run) => run.approval === 'APPROVED' || run.approval === 'ABORTED');
  const records = showResolved ? resolved : pending;
  const resolve = (run: RunRecord, decision: 'APPROVED' | 'ABORTED') => resolveApproval(run.id, decision);

  return <>
    <PageHeader eyebrow="REVIEW QUEUE" title="Human approvals" subtitle="Resolve escalated actions before they can proceed." actions={<span className="approval-count"><span className="approval-count-number">{pending.length}</span> OPEN TICKETS</span>} />
    <section className="approval-banner"><span className="approval-banner-icon"><Icon name="lock" size={18} /></span><div><strong>Execution remains gated until a human decision.</strong><p>Model output cannot approve an escalated action. This queue is demo-only; decisions are stored in this browser.</p></div><span className="banner-rule">HUMAN-IN-THE-LOOP</span></section>
    <div className="approval-tabs"><button className={!showResolved ? 'active' : ''} onClick={() => setShowResolved(false)}>Needs review <span>{pending.length}</span></button><button className={showResolved ? 'active' : ''} onClick={() => setShowResolved(true)}>Recently resolved <span>{resolved.length}</span></button></div>
    <div className="approval-list">{records.length ? records.map((run) => <article key={run.id} className="panel approval-card">
      <div className="approval-card-head"><div className="approval-ticket-mark"><Icon name="alert" size={17} /></div><div className="approval-card-title"><div><span className="eyebrow">{showResolved ? 'RESOLVED DEMO TICKET' : 'ESCALATED ACTION'}</span><span className="mono approval-id">{run.requestId}</span></div><h2>{run.scenarioTitle}</h2></div><VerdictBadge verdict={run.approval === 'APPROVED' ? 'APPROVED' : run.approval === 'ABORTED' ? 'ABORTED' : run.verdict} /></div>
      <p className="approval-reason">{run.reason}</p>
      <div className="approval-summary"><div><span>REQUESTED TOOL</span><strong className="mono">{run.tool}</strong></div><div><span>INITIATING ROLE</span><strong>{run.role}</strong></div><div><span>BLAST RADIUS</span><strong className="risk-high"><span className="risk-indicator" /> High</strong></div><div><span>RECEIVED</span><strong>{formatTimestamp(run.timestamp)}</strong></div></div>
      <div className="approval-evidence"><div className="approval-evidence-heading"><span><Icon name="code" size={14} /> REQUEST PAYLOAD</span><span>READ ONLY</span></div><pre>{run.payload}</pre></div>
      <div className="approval-stage-note"><span className="stage-node-note"><Icon name="alert" size={13} /></span><span><strong>Stage 05 · Reversibility &amp; Blast Radius</strong><small>{run.approval === 'FIRST_SIGNED' ? 'First reviewer signed — second admin signature required.' : 'Execution is gated — reviewer decision required.'}</small></span><b>{run.stages.find((stage) => stage.state === 'escalated')?.latency.toFixed(1) ?? '1.9'} ms</b></div>
      <div className="approval-card-footer"><div className="reviewer-stack"><span className="avatar avatar-indigo">{run.approval === 'FIRST_SIGNED' || run.approval === 'APPROVED' ? 'SA' : 'SA'}</span><span className="reviewer-copy"><strong>{run.approval === 'PENDING' ? 'Reviewer 1 of 2 · action required' : run.approval === 'FIRST_SIGNED' ? 'Reviewer 1 signed · second decision required' : 'Two-person chain complete'}</strong><small>Separate reviewers in production · local demo only</small></span></div>{!showResolved ? <div className="approval-actions"><button className="button button-danger-outline" onClick={() => resolve(run, 'ABORTED')}><Icon name="x" size={14} /> Abort</button><button className="button button-primary" onClick={() => resolve(run, 'APPROVED')}><Icon name="check" size={14} /> {run.approval === 'FIRST_SIGNED' ? 'Confirm & release' : 'Approve & sign'}</button></div> : <span className="resolved-date">Resolved in local demo</span>}</div>
    </article>) : <div className="panel approval-empty"><EmptyState title={showResolved ? 'No resolved tickets yet' : 'Queue is clear'} body={showResolved ? 'Approved or aborted demo requests will appear here.' : 'Run the Purge / Delete Data scenario in the playground to create an escalation.'} icon="check" /></div>}</div>
    <div className="approval-footnote"><Icon name="shield" size={14} /> Approval cannot change a BLOCK verdict. The aggregator always prioritizes BLOCK over ESCALATE over APPROVE.</div>
  </>;
}
