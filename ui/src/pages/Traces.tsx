import { useMemo, useState } from 'react';
import { Icon } from '../components/Icon';
import { EmptyState, PageHeader, StageTimeline, TraceJson, VerdictBadge, formatTimestamp } from '../components/ConsoleUI';
import { useGuardrail } from '../state/GuardrailContext';

export function Traces() {
  const { runs } = useGuardrail();
  const [selectedId, setSelectedId] = useState(runs[0]?.id ?? null);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('ALL');
  const filtered = useMemo(() => runs.filter((run) => {
    const text = `${run.requestId} ${run.tool} ${run.role} ${run.scenarioTitle}`.toLowerCase();
    return (filter === 'ALL' || run.verdict === filter) && text.includes(query.toLowerCase());
  }), [runs, filter, query]);
  const selected = filtered.find((run) => run.id === selectedId) ?? filtered[0];

  return <>
    <PageHeader eyebrow="REQUEST TELEMETRY" title="Live traces" subtitle="Follow each request through the defense pipeline." actions={<span className="trace-stream-status"><span className="status-dot blue pulse-dot" /> DEMO STREAM <span className="mono">LOCAL</span></span>} />
    <section className="trace-workspace panel">
      <aside className="trace-list-pane">
        <div className="trace-list-heading"><div><strong>Request traces</strong><span>{filtered.length} records</span></div><button className="icon-button" aria-label="Trace filters"><Icon name="filter" size={16} /></button></div>
        <label className="table-search trace-search"><Icon name="search" size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Filter traces…" /></label>
        <div className="trace-filter-tabs">{['ALL', 'SAFE', 'BLOCKED', 'ESCALATED'].map((item) => <button key={item} className={filter === item ? 'active' : ''} onClick={() => setFilter(item)}>{item === 'ALL' ? 'All' : item[0] + item.slice(1).toLowerCase()}</button>)}</div>
        <div className="trace-list">{filtered.length ? filtered.map((run) => <button key={run.id} className={`trace-list-item${selected?.id === run.id ? ' selected' : ''}`} onClick={() => setSelectedId(run.id)}>
          <span className={`trace-item-mark mark-${run.verdict.toLowerCase()}`}><Icon name={run.verdict === 'SAFE' ? 'check' : run.verdict === 'BLOCKED' ? 'x' : 'alert'} size={13} /></span>
          <span className="trace-item-copy"><strong>{run.scenarioTitle}</strong><small className="mono">{run.requestId}</small><small>{run.tool} <span>·</span> {formatTimestamp(run.timestamp, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</small></span>
          <span className={`trace-item-bar bar-${run.verdict.toLowerCase()}`} />
        </button>) : <EmptyState title="No matching traces" body="Try another search or verdict filter." icon="search" />}</div>
        <div className="trace-list-footer"><span><span className="status-dot blue" /> Auto-refresh paused in demo</span></div>
      </aside>
      <section className="trace-detail-pane">{selected ? <>
        <div className="trace-detail-head"><div><div className="eyebrow">REQUEST DETAIL</div><h2>{selected.scenarioTitle}</h2><span className="mono trace-request-id">{selected.requestId}</span></div><VerdictBadge verdict={selected.approval === 'APPROVED' ? 'APPROVED' : selected.approval === 'ABORTED' ? 'ABORTED' : selected.verdict} /></div>
        <div className="trace-facts"><div><span>TOOL</span><strong className="mono">{selected.tool}</strong></div><div><span>AGENT ROLE</span><strong>{selected.role}</strong></div><div><span>ROUNDTRIP</span><strong className="mono">{selected.latency > 1000 ? `${(selected.latency / 1000).toFixed(2)} s` : `${selected.latency.toFixed(1)} ms`}</strong></div><div><span>RECEIVED</span><strong>{formatTimestamp(selected.timestamp, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })}</strong></div></div>
        <div className={`trace-reason reason-${selected.verdict.toLowerCase()}`}><span className="reason-icon"><Icon name={selected.verdict === 'SAFE' ? 'check' : selected.verdict === 'BLOCKED' ? 'lock' : 'alert'} size={16} /></span><div><span>AGGREGATOR DECISION</span><p>{selected.reason}</p></div></div>
        <div className="trace-section-title"><div><h3>Defense stage results</h3><small>Eight ordered checks · execution halts on BLOCK</small></div><span className="stage-total">{selected.stages.filter((stage) => stage.state === 'pass').length} / 8 passed</span></div>
        <StageTimeline run={selected} />
        <TraceJson run={selected} />
      </> : <EmptyState title="Select a trace" body="Choose a request from the list to inspect its decision record." icon="pulse" />}</section>
    </section>
    <div className="trace-note"><Icon name="lock" size={14} /> All records shown are local demonstration data; PostgreSQL audit storage is not connected.</div>
  </>;
}
