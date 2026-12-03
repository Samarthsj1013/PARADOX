import { Component, useEffect, useState, type ReactNode } from 'react';
import { NavLink, Outlet, Route, Routes } from 'react-router-dom';
import { getHealth, getMetadata, type Metadata } from './api/client';
import MetricsPanel from './MetricsPanel';
import QualityPanel from './QualityPanel';
import AnomalyPanel from './AnomalyPanel';

const modules = [
  ['/', 'Executive Command Centre'], ['/quality', 'Data Quality Centre'], ['/anomalies', 'Anomaly Intelligence'],
  ['/investigations', 'Investigation Workspace'], ['/contributions', 'Contribution Analysis'], ['/graph', 'Business Dependency Graph'],
  ['/what-if', 'What-If Simulator'], ['/memory', 'Investigation Memory'], ['/experiments', 'Experiment Laboratory'], ['/reports', 'Reports and Audit'],
];
function Shell() {
  const [state, setState] = useState<'loading' | 'online' | 'error'>('loading');
  const [meta, setMeta] = useState<Metadata | null>(null);
  useEffect(() => { Promise.all([getHealth(), getMetadata()]).then(([health, metadata]) => { if (health.status !== 'alive') throw new Error('Unhealthy'); setMeta(metadata); setState('online'); }).catch(() => setState('error')); }, []);
  return <div className="app"><aside><div className="brand">P<span>ARADOX</span><small>INVESTIGATION PLATFORM</small></div><p className="nav-label">WORKSPACE</p><nav>{modules.map(([path, label], i) => <NavLink end={path === '/'} key={path} to={path}><span className="number">{String(i+1).padStart(2,'0')}</span>{label}</NavLink>)}</nav><div className="side-note">ANALYTICS FOUNDATION<br/><strong>Phase 05</strong></div></aside><div className="workspace"><header><div>PARADOX <span>/</span> WORKSPACE</div><div className={`status ${state}`}><i/> {state === 'loading' ? 'Connecting to backend' : state === 'online' ? 'Backend connected' : 'Backend unavailable'}</div></header><main><Outlet/><section className="system"><div><span className="eyebrow">SYSTEM STATUS</span><h2>Foundation services</h2><p>Live connectivity and registered capabilities.</p></div><div className="system-grid"><div><small>Backend</small><strong>{state === 'loading' ? 'Checking…' : state === 'online' ? 'Connected' : 'Unavailable'}</strong></div><div><small>API version</small><strong>{meta?.api_version ?? '—'}</strong></div><div><small>Analytical engines</small><strong>{meta ? `${meta.engines.filter(e => e.status === 'planned').length} planned` : '—'}</strong></div></div>{state === 'error' && <p role="alert" className="error">Could not reach the backend. Start the API and check its configured address.</p>}</section></main></div></div>;
}
function ModulePage({ title }: { title: string }) { return <><div className="breadcrumbs">WORKSPACE / {title.toUpperCase()}</div><div className="heading"><div><span className="eyebrow">ANALYTICS WORKSPACE</span><h1>{title}</h1><p>Evidence-driven investigation, built on a transparent analytical foundation.</p></div><span className="badge">{title === 'Executive Command Centre' ? 'METRICS' : title === 'Data Quality Centre' ? 'QUALITY' : title === 'Anomaly Intelligence' ? 'ANOMALY' : 'PLANNED'}</span></div>{title === 'Executive Command Centre' ? <MetricsPanel/> : title === 'Data Quality Centre' ? <QualityPanel/> : title === 'Anomaly Intelligence' ? <AnomalyPanel/> : <section className="empty"><div className="icon">◇</div><h2>Module in development</h2><p>This workspace will become available as the analytical engines are implemented.</p></section>}</>; }
class RouteBoundary extends Component<{children: ReactNode}, {failed: boolean}> {
  state = {failed: false};
  static getDerivedStateFromError() { return {failed: true}; }
  render() { return this.state.failed ? <section role="alert"><h1>Unable to open this page</h1><p>Try reloading the page.</p></section> : this.props.children; }
}
export default function App() { return <Routes><Route element={<Shell/>}>{modules.map(([path,title]) => <Route key={path} path={path} element={<RouteBoundary key={path}><ModulePage title={title}/></RouteBoundary>}/>) }<Route path="*" element={<ModulePage title="Page not found"/>}/></Route></Routes>; }
