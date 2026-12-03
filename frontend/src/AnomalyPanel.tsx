import { useEffect, useState } from 'react';
import { getAnomalies, getAnomalyCapabilities, getDatasets, getMetrics, type AnomalyAssessment, type AnomalyCapability, type Dataset, type MetricDefinition } from './api/client';

function SeriesChart({ result }: { result: AnomalyAssessment }) {
  const observations = result.observations;
  const numeric = observations.flatMap(o => o.value === null ? [] : [o.value]);
  const baselines = result.incidents.flatMap(i => i.evidence.map(e => e.baseline));
  const values = [...numeric, ...baselines].filter(Number.isFinite);
  if (!values.length) return null;
  const lo = Math.min(...values), hi = Math.max(...values);
  const x = (index: number) => 20 + 560 * index / Math.max(1, observations.length - 1);
  const y = (value: number) => 160 - 140 * (value - lo) / (hi - lo || 1);
  return <svg viewBox="0 0 600 180" role="img" aria-label="Observed metric values with detected anomaly and expected baseline markers" style={{width:'100%', maxWidth:800}}>
    {observations.slice(1).map((item, index) => item.value !== null && observations[index].value !== null && <line key={item.date} x1={x(index)} y1={y(observations[index].value!)} x2={x(index + 1)} y2={y(item.value)} stroke="#457b9d" strokeWidth="2"/>)}
    {result.incidents.flatMap(incident => incident.evidence.map((evidence, index) => {
      const position = observations.findIndex(o => o.date === evidence.date);
      return position < 0 ? null : <g key={`${incident.incident_id}-${index}`}><circle cx={x(position)} cy={y(evidence.observed)} r="4" fill="#c63030"><title>{evidence.date}: observed {evidence.observed}</title></circle><circle cx={x(position)} cy={y(evidence.baseline)} r="3" fill="#b37800"><title>Detector baseline {evidence.baseline}</title></circle></g>;
    }))}
  </svg>;
}

export default function AnomalyPanel() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [metrics, setMetrics] = useState<MetricDefinition[]>([]);
  const [capabilities, setCapabilities] = useState<Record<string, AnomalyCapability>>({});
  const [dataset, setDataset] = useState('');
  const [metric, setMetric] = useState('gross_sales');
  const [start, setStart] = useState('2024-01-01');
  const [end, setEnd] = useState('2024-02-01');
  const [mode, setMode] = useState('chronological');
  const [grain, setGrain] = useState('day');
  const [dimension, setDimension] = useState('');
  const [segment, setSegment] = useState('');
  const [result, setResult] = useState<AnomalyAssessment | null>(null);
  const [status, setStatus] = useState('Loading approved datasets…');
  useEffect(() => { Promise.all([getDatasets(), getMetrics()]).then(([d, m]) => { setDatasets(d); setMetrics(m); setDataset(d[0]?.dataset_id ?? ''); setStatus(d.length ? '' : 'No approved datasets are available.'); }).catch(() => setStatus('Unable to load datasets and metrics.')); }, []);
  useEffect(() => {
    let active = true;
    setCapabilities({}); setDimension(''); setSegment(''); setResult(null);
    if (dataset) getAnomalyCapabilities(dataset).then(value => { if (active) setCapabilities(value.metrics); }).catch(() => { if (active) setStatus('Unable to load anomaly capabilities.'); });
    return () => { active = false; };
  }, [dataset]);
  async function run() {
    setStatus('Detecting anomalies…'); setResult(null);
    try {
      const query = new URLSearchParams({start, end, grain, mode});
      if (dimension && segment) { query.set('dimension', dimension); query.set('segment', segment); }
      const response = await getAnomalies(dataset, metric, query);
      setResult(response); setStatus('');
    } catch { setStatus('Unable to run detection. Check the dataset, dates and filters.'); }
  }
  const capability = capabilities[metric];
  const supported = mode === 'chronological' ? capability?.chronological : capability?.retrospective;
  const dimensions = (mode === 'chronological' ? capability?.chronological_dimensions : capability?.retrospective_dimensions) ?? [];
  return <section className="system"><div><span className="eyebrow">APPROVED DATA</span><h2>Anomaly assessment</h2><p>Event-time simulation is limited to supported synthetic metrics; detection results are descriptive.</p></div>
    <div className="metric-controls"><label>Dataset <select value={dataset} onChange={e => setDataset(e.target.value)}><option value="">Select dataset</option>{datasets.map(d => <option key={d.dataset_id} value={d.dataset_id}>{d.dataset_type} · {d.dataset_id.slice(0, 8)}</option>)}</select></label>
    <label>Metric <select value={metric} onChange={e => { setMetric(e.target.value); setDimension(''); setSegment(''); }}>{metrics.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
    <label>Start <input type="date" value={start} onChange={e => setStart(e.target.value)}/></label><label>End (exclusive) <input type="date" value={end} onChange={e => setEnd(e.target.value)}/></label>
    <label>Grain <select value={grain} onChange={e => setGrain(e.target.value)}><option value="day">Daily</option><option value="week">Weekly</option><option value="month">Monthly</option></select></label>
    <label>Mode <select value={mode} onChange={e => { setMode(e.target.value); setDimension(''); setSegment(''); }}><option value="chronological">Event-time simulation</option><option value="retrospective">Retrospective</option></select></label>
    <label>Dimension <select value={dimension} onChange={e => setDimension(e.target.value)}><option value="">All</option>{dimensions.map(d => <option key={d} value={d}>{d}</option>)}</select></label>
    {dimension && <label>Segment value <input value={segment} onChange={e => setSegment(e.target.value)} maxLength={128}/></label>}
    <button type="button" disabled={!dataset || !metric || !supported || (!!dimension && !segment)} onClick={run}>Detect</button></div>
    {capability && !supported && <p>This metric is unavailable for the selected dataset and mode.</p>}
    {status && <p role="status">{status}</p>}{result && <><p><strong>Result: {result.status}</strong> · quality {result.quality.status} {result.quality.reason}</p>{result.limitations.map(l => <p key={l}>{l}</p>)}
    <h3>Incidents</h3>{result.incidents.length === 0 ? <p>No incidents returned.</p> : <ul>{result.incidents.map(incident => <li key={incident.incident_id}><strong>{incident.date}{incident.end_date !== incident.date ? ` to ${incident.end_date}` : ''} · {incident.severity}</strong><ul>{incident.evidence.map((item, i) => <li key={`${item.detector}-${i}`}>{item.detector}: {item.direction}, observed {item.observed}, baseline {item.baseline}, reference observations {item.reference_count}{item.quality_status === 'WARNING' ? ` · quality warning: ${item.quality_reason ?? 'see assessment'}` : ''}{item.reference_quality_warnings?.length ? ` · warnings in ${item.reference_quality_warnings.length} reference periods` : ''}</li>)}</ul></li>)}</ul>}
    <h3>Observed series</h3>{result.observations.length === 0 ? <p>No observations available.</p> : <><SeriesChart result={result}/><p>Blue: observed values; red: anomalies; amber: detector baselines at incident dates.</p><table><thead><tr><th>Date</th><th>Value</th><th>Status</th><th>Quality</th></tr></thead><tbody>{result.observations.map(o => <tr key={o.date}><td>{o.date}</td><td>{o.value ?? 'Unavailable'}</td><td>{o.status}</td><td>{o.quality_status ?? result.quality.status}</td></tr>)}</tbody></table></>}</>}
  </section>;
}
