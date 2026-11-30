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
