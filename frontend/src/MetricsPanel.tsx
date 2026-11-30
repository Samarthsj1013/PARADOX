import { useEffect, useState } from 'react';
import { getDatasets, getMetric, getMetrics, getSeries, type Dataset, type MetricDefinition, type MetricValue } from './api/client';

export default function MetricsPanel() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [metrics, setMetrics] = useState<MetricDefinition[]>([]);
  const [dataset, setDataset] = useState('');
  const [metric, setMetric] = useState('gross_sales');
  const [start, setStart] = useState('2023-01-01');
  const [end, setEnd] = useState('2025-01-01');
  const [result, setResult] = useState<MetricValue | null>(null);
  const [series, setSeries] = useState<MetricValue[]>([]);
  const [status, setStatus] = useState('Loading datasets and metrics…');
  useEffect(() => {
    Promise.all([getDatasets(), getMetrics()]).then(([d, m]) => {
      if (!Array.isArray(d) || !Array.isArray(m)) throw new Error('Invalid response');
      setDatasets(d); setMetrics(m); setDataset(d[0]?.dataset_id ?? '');
      setStatus(d.length ? '' : 'No approved datasets are available.');
    }).catch(() => setStatus('Dataset and metric information is unavailable.'));
  }, []);
  async function run() {
    setStatus('Calculating…'); setResult(null); setSeries([]);
    try {
      const query = new URLSearchParams({snapshot: dataset, start, end});
      const [value, points] = await Promise.all([getMetric(metric, query), getSeries(metric, query)]);
      setResult(value); setSeries(points); setStatus('');
    } catch { setStatus('Unable to calculate this metric. Check the dates and dataset.'); }
  }
  return <section className="system"><div><span className="eyebrow">APPROVED DATA</span><h2>Metric explorer</h2><p>Values use approved snapshots and the metric definition shown by the API.</p></div>
    <div className="metric-controls"><label>Dataset <select value={dataset} onChange={e => setDataset(e.target.value)}><option value="">Select dataset</option>{datasets.map(d => <option key={d.dataset_id} value={d.dataset_id}>{d.dataset_type} · {d.dataset_id.slice(0,8)}</option>)}</select></label>
    <label>Metric <select value={metric} onChange={e => setMetric(e.target.value)}>{metrics.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
    <label>Start <input type="date" value={start} onChange={e => setStart(e.target.value)}/></label><label>End (exclusive) <input type="date" value={end} onChange={e => setEnd(e.target.value)}/></label>
    <button type="button" disabled={!dataset || !metric} onClick={run}>Calculate</button></div>
    {status && <p>{status}</p>}{result && <p><strong>{result.value === null ? 'Unavailable' : `${result.currency ?? ''} ${result.value.toLocaleString(undefined,{maximumFractionDigits:2})}`}</strong> · {result.status}{result.unavailable_reason ? ` — ${result.unavailable_reason}` : ''}</p>}
    {series.length > 0 && <div><h3>Monthly results</h3><table><thead><tr><th>Month</th><th>Value</th><th>Status</th></tr></thead><tbody>{series.map(p => <tr key={p.time_window.start}><td>{p.time_window.start}</td><td>{p.value === null ? '—' : p.value.toLocaleString(undefined,{maximumFractionDigits:2})}</td><td>{p.status}</td></tr>)}</tbody></table></div>}
  </section>;
}
