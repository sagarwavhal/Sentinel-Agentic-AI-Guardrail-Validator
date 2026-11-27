import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Icon } from '../components/Icon';
import { EmptyState, PageHeader, VerdictBadge, formatTimestamp } from '../components/ConsoleUI';
import { useGuardrail } from '../state/GuardrailContext';

export function Audit() {
  const { runs } = useGuardrail();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('ALL');
  const [period, setPeriod] = useState('All time');
  const filtered = useMemo(() => runs.filter((run) => {
    const matchText = `${run.requestId} ${run.scenarioTitle} ${run.tool} ${run.role} ${run.reason}`.toLowerCase().includes(query.toLowerCase());
    const verdict = run.approval === 'APPROVED' ? 'APPROVED' : run.approval === 'ABORTED' ? 'ABORTED' : run.verdict;
    const age = Date.now() - new Date(run.timestamp).getTime();
    const maxAge = period === 'Last 24 hours' ? 24 * 60 * 60 * 1000 : period === 'Last 7 days' ? 7 * 24 * 60 * 60 * 1000 : Infinity;
    return matchText && age <= maxAge && (filter === 'ALL' || verdict === filter);
  }), [runs, query, filter, period]);
  const count = (verdict: string) => runs.filter((run) => run.verdict === verdict).length;

  return <>
    <PageHeader eyebrow="IMMUTABLE RECORD" title="Audit log" subtitle="A chronological record of demo validations and reviewer decisions." actions={<button className="button button-secondary" onClick={() => { const csv = ['request_id,scenario,tool,role,verdict,approval,timestamp', ...filtered.map((run) => [run.requestId, run.scenarioTitle, run.tool, run.role, run.verdict, run.approval ?? '', run.timestamp].map((value) => `"${String(value).replaceAll('"', '""')}"`).join(','))].join('\n'); const link = document.createElement('a'); link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); link.download = 'sentinel-demo-audit.csv'; link.click(); URL.revokeObjectURL(link.href); }}><Icon name="download" size={15} /> Export CSV</button>} />

    <div className="audit-metrics"><div className="audit-metric"><span className="audit-metric-icon"><Icon name="activity" size={16} /></span><div><small>TOTAL VALIDATIONS</small><strong>{runs.length}</strong></div></div><div className="audit-metric"><span className="audit-metric-icon audit-icon-green"><Icon name="check" size={16} /></span><div><small>SAFE</small><strong>{count('SAFE')}</strong></div></div><div className="audit-metric"><span className="audit-metric-icon audit-icon-red"><Icon name="x" size={16} /></span><div><small>BLOCKED</small><strong>{count('BLOCKED')}</strong></div></div><div className="audit-metric"><span className="audit-metric-icon audit-icon-amber"><Icon name="alert" size={16} /></span><div><small>ESCALATED</small><strong>{count('ESCALATED')}</strong></div></div></div>

    <section className="panel audit-table-panel">
      <div className="audit-tools"><div className="audit-filter-tabs">{['ALL', 'SAFE', 'BLOCKED', 'ESCALATED', 'APPROVED', 'ABORTED'].map((item) => <button key={item} className={filter === item ? 'active' : ''} onClick={() => setFilter(item)}>{item === 'ALL' ? 'All events' : item[0] + item.slice(1).toLowerCase()}</button>)}</div><div className="audit-search-tools"><label className="table-search"><Icon name="search" size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search audit records…" /></label><select aria-label="Time period" value={period} onChange={(event) => setPeriod(event.target.value)}><option>All time</option><option>Last 24 hours</option><option>Last 7 days</option></select><button className="icon-button" aria-label="More filters"><Icon name="filter" size={16} /></button></div></div>
      <div className="table-wrap"><table className="data-table audit-table"><thead><tr><th>REQUEST ID</th><th>EVENT</th><th>ACTOR / ROLE</th><th>TOOL</th><th>DECISION</th><th>REVIEW</th><th>TIMESTAMP</th><th></th></tr></thead><tbody>{filtered.map((run) => <tr key={run.id} className="clickable-row" onClick={() => navigate('/traces')}><td className="mono cell-id">{run.requestId}</td><td><strong>{run.scenarioTitle}</strong><small className="table-subline">{run.reason.slice(0, 72)}{run.reason.length > 72 ? '…' : ''}</small></td><td><span className="actor-mini"><span className="avatar avatar-soft">{run.role.slice(0, 2).toUpperCase()}</span><span>{run.role} agent</span></span></td><td className="mono">{run.tool}</td><td><VerdictBadge verdict={run.verdict} compact /></td><td>{run.approval === 'APPROVED' || run.approval === 'ABORTED' ? <VerdictBadge verdict={run.approval} compact /> : run.approval === 'FIRST_SIGNED' ? <span className="review-pending"><span className="status-dot amber" /> 1 of 2 signed</span> : run.approval === 'PENDING' ? <span className="review-pending"><span className="status-dot amber" /> Pending</span> : <span className="table-dash">—</span>}</td><td>{formatTimestamp(run.timestamp, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })}</td><td><button className="icon-button row-action" aria-label="Inspect record"><Icon name="chevron" size={15} /></button></td></tr>)}</tbody></table></div>
      {filtered.length === 0 && <EmptyState title="No audit records found" body="Clear the search or choose another verdict filter." icon="search" />}
      <div className="audit-footer"><span>Showing <b>{filtered.length}</b> of {runs.length} browser demo records</span><span className="audit-integrity"><Icon name="lock" size={13} /> Append-only illustration <i /> PostgreSQL not connected</span></div>
    </section>
    <div className="audit-integrity-note"><span className="integrity-icon"><Icon name="shield" size={15} /></span><span><strong>Audit integrity in production</strong> — the README describes committing each verdict to <code>guardrail.audit</code> before returning. This front-end preview keeps demonstration records in browser localStorage only.</span></div>
  </>;
}
