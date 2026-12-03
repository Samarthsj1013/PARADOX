export interface Health { status: string }
export interface Metadata { project: string; api_version: string; phase: string; engines: { id: string; status: string; version: string }[] }
const base = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${base}${path}`);
  if (!response.ok) throw new Error(`Backend returned ${response.status}`);
  return response.json() as Promise<T>;
}
export const getHealth = () => get<Health>('/health');
export const getMetadata = () => get<Metadata>('/api/v1/meta');

export interface Dataset { dataset_id: string; dataset_type: string; dataset_version: string }
export interface MetricDefinition { id: string; name: string; supported_dimensions?: string[] }
export interface MetricValue { status: string; value: number | null; unit: string; currency: string | null; unavailable_reason: string | null; time_window: { start: string; end_exclusive: string } }
export const getDatasets = () => get<Dataset[]>('/api/v1/datasets');
export const getMetrics = () => get<MetricDefinition[]>('/api/v1/metrics');
export const getMetric = (id: string, query: URLSearchParams) => get<MetricValue>(`/api/v1/metrics/${encodeURIComponent(id)}/evaluate?${query}`);
export const getSeries = (id: string, query: URLSearchParams) => get<MetricValue[]>(`/api/v1/metrics/${encodeURIComponent(id)}/series?${query}&grain=month`);

export interface QualityCheck { rule_id: string; relation: string; status: string; classification: string; severity?: string; affected_count?: number | null }
export interface QualityReport { total_checks: number; checks: QualityCheck[]; summary: { critical_findings: number; dimensions: Record<string, {passed: number; findings: number; unavailable: number}> }; limitations: string[] }
export interface QualityGate { status: string; reason: string }
export const getQuality = (id: string) => get<QualityReport>(`/api/v1/datasets/${encodeURIComponent(id)}/quality?limit=200`);
export const getQualityGate = (id: string, metric: string) => get<QualityGate>(`/api/v1/datasets/${encodeURIComponent(id)}/quality/metrics/${encodeURIComponent(metric)}`);

export interface AnomalyAlert { date: string; detector: string; observed: number; baseline: number; direction: string; relative_deviation: number | null; reference_count: number; quality_status?: string; quality_reason?: string | null; reference_quality_warnings?: string[] }
export interface AnomalyAssessment { status: string; mode: string; quality: QualityGate; limitations: string[]; observations: {date: string; value: number | null; status: string; observation_count: number | null; quality_status?: string}[]; incidents: {incident_id: string; date: string; end_date: string; severity: string; evidence: AnomalyAlert[]}[] }
export const getAnomalies = (dataset: string, metric: string, query: URLSearchParams) => get<AnomalyAssessment>(`/api/v1/datasets/${encodeURIComponent(dataset)}/anomalies/${encodeURIComponent(metric)}?${query}`);
export interface AnomalyCapability { retrospective: boolean; chronological: boolean; retrospective_dimensions: string[]; chronological_dimensions: string[] }
export const getAnomalyCapabilities = (dataset: string) => get<{metrics: Record<string, AnomalyCapability>}>(`/api/v1/datasets/${encodeURIComponent(dataset)}/anomalies/capabilities`);
