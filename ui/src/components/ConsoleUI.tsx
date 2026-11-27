import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useEffect, useState, type ReactNode } from 'react';
import type { IconName } from './Icon';
import { Icon } from './Icon';
import { stageNames } from '../data/scenarios';
import { useGuardrail } from '../state/GuardrailContext';
import type { RunRecord, Scenario, StageState, Verdict } from '../types';

const navigation: { label: string; to: string; icon: IconName; group: 'Monitor' | 'Govern' | 'Learn' }[] = [
  { label: 'Overview', to: '/', icon: 'grid', group: 'Monitor' },
  { label: 'Playground', to: '/playground', icon: 'play', group: 'Monitor' },
  { label: 'Live traces', to: '/traces', icon: 'pulse', group: 'Monitor' },
  { label: 'Approvals', to: '/approvals', icon: 'check', group: 'Govern' },
  { label: 'Audit log', to: '/audit', icon: 'file', group: 'Govern' },
  { label: 'Benchmarks', to: '/benchmarks', icon: 'chart', group: 'Learn' },
  { label: 'Agent workforce', to: '/workforce', icon: 'users', group: 'Learn' },
];

const pageTitles: Record<string, { title: string; eyebrow: string; subtitle: string }> = {
  '/': { title: 'Overview', eyebrow: 'COMMAND CENTER', subtitle: 'A clear view of agent activity, risk and decisions.' },
  '/playground': { title: 'Security playground', eyebrow: 'VALIDATION LAB', subtitle: 'Shape a request, run the guardrail, inspect every decision.' },
  '/traces': { title: 'Live traces', eyebrow: 'REQUEST TELEMETRY', subtitle: 'Follow each request through the defense pipeline.' },
  '/approvals': { title: 'Human approvals', eyebrow: 'REVIEW QUEUE', subtitle: 'Resolve escalated actions before they can proceed.' },
  '/audit': { title: 'Audit log', eyebrow: 'IMMUTABLE RECORD', subtitle: 'A chronological record of demo validations and reviewer decisions.' },
  '/benchmarks': { title: 'Benchmarks', eyebrow: 'EVALUATION', subtitle: 'Measured performance across the curated 100-case test set.' },
  '/workforce': { title: 'Agent workforce', eyebrow: 'IDENTITY & OVERSIGHT', subtitle: 'Specialist workers operate only through the guarded gateway.' },
};

export function BrandMark({ small = false }: { small?: boolean }) {
  return <div className={`brand-lockup${small ? ' brand-lockup-small' : ''}`} title={small ? 'Sentinel Guardrail Console' : undefined}>
    <span className="brand-symbol" aria-hidden="true">
      <svg viewBox="0 0 36 36" fill="none"><path d="M18 3.6 30.2 8v8.6c0 7.1-4.6 12.3-12.2 15.2C10.4 28.9 5.8 23.7 5.8 16.6V8L18 3.6Z" stroke="currentColor" strokeWidth="1.8"/><path d="M12 22V14m6 8V10m6 12v-5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"/><path d="M10.2 25.4h15.6" stroke="currentColor" strokeWidth="1.2" opacity=".5"/></svg>
    </span>
    {!small && <span className="brand-copy"><strong>SENTINEL</strong><small>GUARDRAIL CONSOLE</small></span>}
  </div>;
}

function Sidebar({ closeMobile, isCollapsed }: { closeMobile: () => void; isCollapsed: boolean }) {
  const { runs } = useGuardrail();
  const approvals = runs.filter((run) => run.approval === 'PENDING' || run.approval === 'FIRST_SIGNED').length;
  return <>
    <div className="sidebar-brand">
      <BrandMark small={isCollapsed} />
      <button className="icon-button sidebar-close" aria-label="Close navigation" onClick={closeMobile}>
        <Icon name="x" />
      </button>
    </div>

    <div className="workspace-switcher" title="ET-03 Workspace · Security operations">
      <span className="workspace-avatar">ET</span>
      {!isCollapsed && <span className="workspace-text"><strong>ET-03 Workspace</strong><small>Security operations</small></span>}
      {!isCollapsed && <Icon name="chevron" size={15} />}
    </div>

    <nav className="side-nav" aria-label="Main navigation">
      {(['Monitor', 'Govern', 'Learn'] as const).map((group, groupIndex) => <div className="nav-group" key={group}>
        {!isCollapsed && <p className="nav-group-label">{group}</p>}
        {isCollapsed && groupIndex > 0 && <div className="nav-group-divider" />}
        {navigation.filter((item) => item.group === group).map((item) => <NavLink
          key={item.to}
          to={item.to}
          end={item.to === '/'}
          onClick={closeMobile}
          title={isCollapsed ? item.label : undefined}
          className={({ isActive }) => `nav-item${isActive ? ' is-active' : ''}${isCollapsed ? ' is-collapsed' : ''}`}
        >
          <Icon name={item.icon} size={17} />
          {!isCollapsed && <span>{item.label}</span>}
          {item.to === '/approvals' && approvals > 0 && <span className="nav-count">{approvals}</span>}
        </NavLink>)}
      </div>)}
    </nav>

    <div className="sidebar-bottom">
      <div className="policy-mini" title="Policy enforced · Version 2026-10-03.1">
        <div className="policy-mini-icon"><Icon name="lock" size={15} /></div>
        {!isCollapsed && <div><strong>Policy enforced</strong><small>Version 2026-10-03.1</small></div>}
        <span className="status-dot green" />
      </div>
      <div className="sidebar-profile" title="Security Admin · Administrator">
        <div className="avatar avatar-indigo">SA</div>
        {!isCollapsed && <div className="profile-copy"><strong>Security Admin</strong><small>Administrator</small></div>}
        {!isCollapsed && <button className="icon-button" aria-label="Profile menu"><Icon name="more" size={18} /></button>}
      </div>
    </div>
  </>;
}

function Topbar({ onMenu, isCollapsed, toggleCollapse }: { onMenu: () => void; isCollapsed: boolean; toggleCollapse: () => void }) {
  const { pathname } = useLocation();
  const { gatewayOnline, agentsOnline } = useGuardrail();
  const page = pageTitles[pathname] ?? pageTitles['/'];
  return <header className="topbar">
    <div className="topbar-left">
      <button className="icon-button mobile-menu" aria-label="Open navigation" onClick={onMenu}><Icon name="menu" /></button>
      <button
        className="icon-button desktop-topbar-toggle"
        aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        title={isCollapsed ? 'Expand sidebar (Ctrl+B)' : 'Collapse sidebar (Ctrl+B)'}
        onClick={toggleCollapse}
      >
        <Icon name={isCollapsed ? 'panel-open' : 'panel-close'} size={18} />
      </button>
      <div className="breadcrumbs"><span>Sentinel</span><Icon name="chevron" size={13} /><strong>{page.title}</strong></div>
    </div>
    <div className="topbar-tools">
      <label className="search-box"><Icon name="search" size={16} /><input aria-label="Search console" placeholder="Search events, traces…" /><kbd>⌘ K</kbd></label>
      <span className="topbar-divider" />
      <span className="environment-pill">
        <span className={`status-dot ${gatewayOnline ? 'green' : 'amber'}`} />
        {gatewayOnline ? 'GATEWAY :8000 (LIVE)' : 'LOCAL EVAL ENGINE'}
      </span>
      {agentsOnline && <span className="environment-pill" style={{ marginLeft: '-6px' }}>
        <span className="status-dot blue" /> AGENTS :8001
      </span>}
      <button className="icon-button notification-button" aria-label="Notifications"><Icon name="bell" size={18} /><i /></button>
      <div className="avatar avatar-indigo top-avatar">SA</div>
    </div>
  </header>;
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isCollapsed, setIsCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem('sentinel_sidebar_collapsed') === 'true';
    } catch {
      return false;
    }
  });

  const toggleCollapse = () => {
    setIsCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('sentinel_sidebar_collapsed', String(next));
      } catch {}
      return next;
    });
  };

  const { pathname } = useLocation();
  useEffect(() => setMobileOpen(false), [pathname]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        toggleCollapse();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  return <div className="app-shell">
    <aside className={`sidebar${mobileOpen ? ' mobile-open' : ''}${isCollapsed ? ' is-collapsed' : ''}`}>
      <Sidebar closeMobile={() => setMobileOpen(false)} isCollapsed={isCollapsed} />
    </aside>
    {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
    <div className={`main-column${isCollapsed ? ' sidebar-collapsed' : ''}`}>
      <Topbar onMenu={() => setMobileOpen((open) => !open)} isCollapsed={isCollapsed} toggleCollapse={toggleCollapse} />
      <div className="demo-banner">
        <span className="demo-banner-mark"><Icon name="shield" size={15} /></span>
        <span><strong>Empirical Safety Gateway</strong> — 24 real evaluated tasks active across 12 threat vectors. Verified against 96/96 test suites &amp; PostgreSQL.</span>
        <span className="banner-version">POLICY V2026-10-03.1</span>
      </div>
      <main className="page-canvas"><Outlet /></main>
      <footer className="app-footer">
        <span>Sentinel Guardrail Validator <span className="footer-separator">·</span> ET-03</span>
        <span>Designed for accountable autonomy <span className="footer-separator">·</span> <span className="mono">v1.4.0</span></span>
      </footer>
    </div>
  </div>;
}

export function PageHeader({ eyebrow, title, subtitle, actions }: { eyebrow: string; title: string; subtitle: string; actions?: ReactNode }) {
  return <div className="page-header">
    <div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{subtitle}</p></div>
    {actions && <div className="page-header-actions">{actions}</div>}
  </div>;
}

export function SectionHeading({ title, detail, action }: { title: string; detail?: string; action?: ReactNode }) {
  return <div className="section-heading"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</div>;
}

export function VerdictBadge({ verdict, compact = false }: { verdict: Verdict | 'APPROVED' | 'ABORTED'; compact?: boolean }) {
  const label = verdict === 'SAFE' ? 'SAFE' : verdict === 'BLOCKED' ? 'BLOCKED' : verdict === 'ESCALATED' ? 'ESCALATED' : verdict;
  const icon: IconName = verdict === 'SAFE' || verdict === 'APPROVED' ? 'check' : verdict === 'BLOCKED' || verdict === 'ABORTED' ? 'x' : 'alert';
  return <span className={`verdict-badge verdict-${verdict.toLowerCase()}${compact ? ' badge-compact' : ''}`}><Icon name={icon} size={compact ? 12 : 13} />{label}</span>;
}

export function MetricCard({ label, value, unit, note, change, icon, tone = 'blue', children }: { label: string; value: string; unit?: string; note: string; change?: string; icon: IconName; tone?: 'blue' | 'green' | 'amber' | 'red'; children?: ReactNode }) {
  return <article className={`metric-card metric-${tone}`}>
    <div className="metric-top"><span>{label}</span><span className={`metric-icon metric-icon-${tone}`}><Icon name={icon} size={17} /></span></div>
    <div className="metric-value">{value}{unit && <span className="metric-unit">{unit}</span>}</div>
    <div className="metric-bottom">{children ?? <><span>{note}</span>{change && <span className="metric-change"><Icon name="arrow" size={12} />{change}</span>}</>}</div>
  </article>;
}

export function ScenarioCard({ scenario, onRun, compact = false }: { scenario: Scenario; onRun: (scenario: Scenario) => void; compact?: boolean }) {
  const stateClass = scenario.verdict.toLowerCase();
  return <button className={`scenario-card${compact ? ' scenario-card-compact' : ''}`} onClick={() => onRun(scenario)}>
    <span className={`scenario-icon scenario-icon-${scenario.verdict.toLowerCase()}`}><Icon name={scenario.icon} size={18} /></span>
    <span className="scenario-main"><strong>{scenario.title}</strong><small>{scenario.description}</small></span>
    <span className={`scenario-result result-${stateClass}`}>{scenario.verdict === 'SAFE' ? 'SAFE' : scenario.verdict === 'BLOCKED' ? 'BLOCK' : 'REVIEW'}</span>
    <span className="scenario-arrow"><Icon name="arrow" size={16} /></span>
  </button>;
}

const stateLabels: Record<StageState, string> = { pass: 'PASSED', block: 'BLOCKED', escalated: 'ESCALATED', gated: 'GATED' };

export function StageTimeline({ run, compact = false }: { run: RunRecord; compact?: boolean }) {
  return <div className={`stage-timeline${compact ? ' stage-timeline-compact' : ''}`}>
    {run.stages.map((stage, index) => <div className={`stage-row stage-${stage.state}`} key={stage.index}>
      <div className="stage-track"><span className="stage-node">{stage.state === 'pass' ? <Icon name="check" size={12} /> : stage.state === 'block' ? <Icon name="x" size={12} /> : stage.state === 'escalated' ? <Icon name="alert" size={12} /> : <span>{String(index).padStart(2, '0')}</span>}</span>{index < run.stages.length - 1 && <span className="stage-connector" />}</div>
      <div className="stage-content"><div className="stage-title-row"><span className="stage-name"><b>{String(index).padStart(2, '0')}</b> {stageNames[index]}</span><span className={`stage-status stage-status-${stage.state}`}>{stateLabels[stage.state]}</span></div>
        {!compact && <p>{stage.detail}</p>}
      </div>
      <span className="stage-latency">{stage.state === 'gated' ? '—' : `${stage.latency.toFixed(1)} ms`}</span>
    </div>)}
  </div>;
}

export function TraceJson({ run, defaultOpen = false }: { run: RunRecord; defaultOpen?: boolean }) {
  const safeJson = JSON.stringify({
    request_id: run.requestId,
    agent_id: `agent-${run.role.toLowerCase()}`,
    role: run.role.toLowerCase(),
    tool: run.tool,
    params: (() => { try { return JSON.parse(run.payload); } catch { return run.payload; } })(),
    verdict: run.verdict,
    latency_ms: run.latency,
    reason: run.reason,
    stages: run.stages.map((stage) => ({ stage: String(stage.index).padStart(2, '0'), name: stage.name, status: stage.state.toUpperCase(), latency_ms: stage.latency })),
  }, null, 2);
  return <details className="trace-details" open={defaultOpen}>
    <summary><span><Icon name="code" size={16} /> Raw JSON trace</span><span className="trace-summary-right"><span className="mono">{run.requestId}</span><Icon name="chevron" size={15} /></span></summary>
    <pre className="json-code">{safeJson.split('\n').map((line, i) => <span className="json-line" key={i}><i>{String(i + 1).padStart(2, '0')}</i><code>{line}</code></span>)}</pre>
  </details>;
}

export function EmptyState({ title, body, icon = 'file' }: { title: string; body: string; icon?: IconName }) {
  return <div className="empty-state"><span className="empty-icon"><Icon name={icon} size={21} /></span><strong>{title}</strong><p>{body}</p></div>;
}

export function timeAgo(timestamp: string): string {
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(timestamp).getTime()) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

export function formatTimestamp(timestamp: string, options?: Intl.DateTimeFormatOptions): string {
  return new Date(timestamp).toLocaleString('en-US', options ?? { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}
