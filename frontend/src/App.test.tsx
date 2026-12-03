import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, test, vi } from 'vitest';
import { cleanup } from '@testing-library/react';
import App from './App';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
test('shows loading, live backend status, and navigation', async () => {
  vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve({ok:true,json:() => Promise.resolve(url.endsWith('/health') ? {status:'alive'} : {project:'PARADOX',api_version:'v1',engines:[{status:'planned'}]})})));
  render(<MemoryRouter><App/></MemoryRouter>);
  expect(screen.getByText('Connecting to backend')).toBeInTheDocument();
  await waitFor(() => expect(screen.getByText('Backend connected')).toBeInTheDocument());
  fireEvent.click(screen.getByText('Data Quality Centre'));
  expect(screen.getByRole('heading', {name:'Data Quality Centre'})).toBeInTheDocument();
});
test('shows connectivity failure', async () => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('offline'))));
  render(<MemoryRouter><App/></MemoryRouter>);
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach the backend');
});

test('loads approved metrics and displays live calculation', async () => {
  vi.stubGlobal('fetch', vi.fn((url: string) => {
    let body: unknown = {project:'PARADOX', api_version:'v1', engines:[]};
    if (url.endsWith('/health')) body = {status:'alive'};
    else if (url.endsWith('/api/v1/datasets')) body = [{dataset_id:'14368de0-2fcd-4916-b922-b6d5a57d1283', dataset_type:'synthetic', dataset_version:'1'}];
    else if (url.endsWith('/api/v1/metrics')) body = [{id:'gross_sales', name:'Gross sales'}];
    else if (url.includes('/evaluate?')) body = {status:'complete', value:123, currency:'INR', unit:'currency', unavailable_reason:null};
    else if (url.includes('/series?')) body = [{status:'complete', value:123, currency:'INR', unit:'currency', time_window:{start:'2023-01-01', end_exclusive:'2023-02-01'}}];
    return Promise.resolve({ok:true, json:() => Promise.resolve(body)});
  }));
  render(<MemoryRouter><App/></MemoryRouter>);
  await screen.findByText(/synthetic · 14368de0/);
  fireEvent.click(screen.getByRole('button', {name:'Calculate'}));
  expect(await screen.findByText('Monthly results')).toBeInTheDocument();
  expect(screen.getByText(/INR 123/)).toBeInTheDocument();
});

test('quality page displays API-backed findings and gate', async () => {
  vi.stubGlobal('fetch', vi.fn((url: string) => {
    let body: unknown = {project:'PARADOX', api_version:'v1', engines:[]};
    if (url.endsWith('/health')) body = {status:'alive'};
    else if (url.endsWith('/api/v1/datasets')) body = [{dataset_id:'14368de0-2fcd-4916-b922-b6d5a57d1283', dataset_type:'synthetic', dataset_version:'1'}];
    else if (url.endsWith('/api/v1/metrics')) body = [{id:'gross_sales', name:'Gross sales'}];
    else if (url.includes('/quality?')) body = {total_checks:1, checks:[{rule_id:'key.unique',relation:'orders',status:'finding',classification:'confirmed_defect',severity:'critical',affected_count:2}], summary:{critical_findings:1,dimensions:{uniqueness:{passed:0,findings:1,unavailable:0}}},limitations:[]};
    else if (url.includes('/quality/metrics/')) body = {status:'BLOCKED', reason:'Relevant defect'};
    return Promise.resolve({ok:true, json:() => Promise.resolve(body)});
  }));
  render(<MemoryRouter initialEntries={['/quality']}><App/></MemoryRouter>);
  await screen.findByText(/synthetic · 14368de0/);
  fireEvent.click(screen.getByRole('button', {name:'Assess'}));
  expect(await screen.findByText(/Metric gate: BLOCKED/)).toBeInTheDocument();
  expect(screen.getByText(/key.unique · orders · confirmed_defect · affected 2/)).toBeInTheDocument();
});

test('anomaly preview shows API-backed observations and incident evidence', async () => {
  vi.stubGlobal('fetch', vi.fn((url: string) => {
    let body: unknown = {project:'PARADOX', api_version:'v1', engines:[]};
    if (url.endsWith('/health')) body = {status:'alive'};
    else if (url.endsWith('/api/v1/datasets')) body = [{dataset_id:'14368de0-2fcd-4916-b922-b6d5a57d1283', dataset_type:'synthetic', dataset_version:'1'}];
    else if (url.endsWith('/api/v1/metrics')) body = [{id:'gross_sales', name:'Gross sales', supported_dimensions:['region']}];
    else if (url.endsWith('/anomalies/capabilities')) body = {metrics:{gross_sales:{chronological:true, retrospective:true, chronological_dimensions:['region'], retrospective_dimensions:['region']}}};
    else if (url.includes('/anomalies/')) body = {status:'anomalies_detected', mode:'chronological', quality:{status:'WARNING', reason:'Limited evidence'}, limitations:[], observations:[{date:'2024-01-15',value:250,status:'complete',observation_count:30,quality_status:'WARNING'}], incidents:[{incident_id:'one',date:'2024-01-15',end_date:'2024-01-15',severity:'high',evidence:[{date:'2024-01-15',detector:'rolling_mad',direction:'increase',observed:250,baseline:100,reference_count:10}]}]};
    return Promise.resolve({ok:true, json:() => Promise.resolve(body)});
  }));
  render(<MemoryRouter initialEntries={['/anomalies']}><App/></MemoryRouter>);
  await screen.findByText(/14368de0/);
  await waitFor(() => expect(screen.getByRole('button', {name:'Detect'})).toBeEnabled());
  fireEvent.click(screen.getByRole('button', {name:'Detect'}));
  expect(await screen.findByText(/Result: anomalies_detected/)).toBeInTheDocument();
  expect(screen.getByText(/rolling_mad: increase, observed 250, baseline 100/)).toBeInTheDocument();
  expect(screen.getByText(/quality WARNING/)).toBeInTheDocument();
});

test('anomaly preview respects source and mode capabilities', async () => {
  vi.stubGlobal('fetch', vi.fn((url: string) => {
    let body: unknown = {project:'PARADOX', api_version:'v1', engines:[]};
    if (url.endsWith('/health')) body = {status:'alive'};
    else if (url.endsWith('/api/v1/datasets')) body = [{dataset_id:'14368de0-2fcd-4916-b922-b6d5a57d1283', dataset_type:'real_uci_online_retail_ii', dataset_version:'1'}];
    else if (url.endsWith('/api/v1/metrics')) body = [{id:'gross_sales', name:'Gross sales'}];
    else if (url.endsWith('/anomalies/capabilities')) body = {metrics:{gross_sales:{chronological:false, retrospective:true, chronological_dimensions:[], retrospective_dimensions:['country', 'product']}}};
    return Promise.resolve({ok:true, json:() => Promise.resolve(body)});
  }));
  render(<MemoryRouter initialEntries={['/anomalies']}><App/></MemoryRouter>);
  expect(await screen.findByText(/unavailable for the selected dataset and mode/)).toBeInTheDocument();
  expect(screen.getByRole('button', {name:'Detect'})).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Mode'), {target:{value:'retrospective'}});
  expect(screen.getByRole('button', {name:'Detect'})).toBeEnabled();
  expect(screen.getByRole('option', {name:'country'})).toBeInTheDocument();
});
