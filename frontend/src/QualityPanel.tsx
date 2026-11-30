import { useEffect, useState } from 'react';
import { getDatasets, getMetrics, getQuality, getQualityGate, type Dataset, type MetricDefinition, type QualityGate, type QualityReport } from './api/client';

export default function QualityPanel() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [metrics, setMetrics] = useState<MetricDefinition[]>([]);
  const [dataset, setDataset] = useState('');
  const [metric, setMetric] = useState('gross_sales');
  const [report, setReport] = useState<QualityReport | null>(null);
  const [gate, setGate] = useState<QualityGate | null>(null);
  const [status, setStatus] = useState('Loading approved datasets…');
  useEffect(() => { Promise.all([getDatasets(), getMetrics()]).then(([d, m]) => { setDatasets(d); setMetrics(m); setDataset(d[0]?.dataset_id ?? ''); setStatus(d.length ? '' : 'No approved datasets are available.'); }).catch(() => setStatus('Unable to load dataset information.')); }, []);
  async function run() {
    setStatus('Assessing quality…'); setReport(null); setGate(null);
    try { const [r, g] = await Promise.all([getQuality(dataset), getQualityGate(dataset, metric)]); setReport(r); setGate(g); setStatus(''); }
    catch { setStatus('Unable to assess this dataset.'); }
  }
  return <section className="system"><div><span className="eyebrow">APPROVED DATA</span><h2>Data quality assessment</h2><p>Findings are based on observed records. Rule coverage is still being completed.</p></div>
    <div className="metric-controls"><label>Dataset <select value={dataset} onChange={e => setDataset(e.target.value)}><option value="">Select dataset</option>{datasets.map(d => <option key={d.dataset_id} value={d.dataset_id}>{d.dataset_type} · {d.dataset_id.slice(0, 8)}</option>)}</select></label>
    <label>Metric <select value={metric} onChange={e => setMetric(e.target.value)}>{metrics.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label><button type="button" disabled={!dataset || !metric} onClick={run}>Assess</button></div>
    {status && <p role="status">{status}</p>}{gate && <p><strong>Metric gate: {gate.status}</strong> · {gate.reason}</p>}
    {report && <><p>{report.total_checks} checks · {report.summary.critical_findings} confirmed critical findings</p><h3>Quality dimensions</h3><ul>{Object.entries(report.summary.dimensions).map(([name, counts]) => <li key={name}>{name}: {counts.passed} passed, {counts.findings} findings, {counts.unavailable} unavailable</li>)}</ul><h3>Findings</h3>{report.checks.length < report.total_checks && <p>Showing {report.checks.length} of {report.total_checks} checks; critical findings appear first.</p>}{report.checks.filter(c => c.status !== 'pass').length === 0 ? <p>No findings in the evaluated checks.</p> : <ul>{report.checks.filter(c => c.status !== 'pass').map((c, i) => <li key={`${c.rule_id}-${c.relation}-${i}`}>{c.rule_id} · {c.relation} · {c.classification} · affected {c.affected_count ?? 'unknown'}</li>)}</ul>}{report.limitations.map(l => <p key={l}>{l}</p>)}</>}
  </section>;
}
