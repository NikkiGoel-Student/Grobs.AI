import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { admin } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { Badge, Button, Card, ErrorNotice, Field, Notice, Page, Query, Tabs, dateTime } from '../components/ui';

const Stat = ({ label, value, note }) => <Card className="p-5"><p className="text-sm text-slate-300">{label}</p><p className="mt-1 text-2xl font-bold text-white">{value ?? '—'}</p>{note && <p className="text-xs text-slate-300">{note}</p>}</Card>;
const Table = ({ label, head, rows }) => <div className="overflow-x-auto"><table aria-label={label} className="w-full text-left text-sm"><thead><tr className="border-b border-white/15 text-slate-300">{head.map((h) => <th key={h} scope="col" className="px-3 py-2 font-medium">{h}</th>)}</tr></thead><tbody className="divide-y divide-white/10 text-slate-100">{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="px-3 py-2">{c}</td>)}</tr>)}</tbody></table>{!rows.length && <p className="p-4 text-slate-300">Nothing here.</p>}</div>;
const Pager = ({ d, page, set }) => d.total > d.size && <div className="flex items-center justify-center gap-4"><Button small variant="secondary" disabled={page <= 1} onClick={() => set(page - 1)}>Previous</Button><span>Page {page} of {Math.ceil(d.total / d.size)}</span><Button small variant="secondary" disabled={page * d.size >= d.total} onClick={() => set(page + 1)}>Next</Button></div>;
const ms = (v) => (v == null ? null : `${(v / 1000).toFixed(1)} s`);

const Overview = () => {
  const q = useQuery({ queryKey: ['admin', 'overview'], queryFn: admin.overview });
  const h = useQuery({ queryKey: ['admin', 'health'], queryFn: admin.health, refetchInterval: 30000 });
  return (
    <div className="space-y-6">
      <Query query={h}>{(d) => <Card><h2 className="mb-3 font-semibold text-white">Health</h2><ul className="flex flex-wrap gap-2">{Object.entries(d.checks).map(([k, v]) => <li key={k}><Badge tone={v === 'ok' ? 'green' : 'red'}>{k}: {v}{d.latency_ms[k] != null && ` (${d.latency_ms[k]} ms)`}</Badge></li>)}<li><Badge tone={d.workers ? 'green' : 'red'}>workers: {d.workers}</Badge></li>{Object.entries(d.features).map(([k, v]) => <li key={k}><Badge tone={v ? 'green' : 'grey'}>{k}: {v ? 'on' : 'not set up'}</Badge></li>)}</ul>{d.warnings?.map((w) => <Notice key={w} tone="warning" className="mt-3">{w}</Notice>)}</Card>}</Query>
      <Query query={q}>{(d) => (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Stat label="Users" value={d.users.total} note={`${d.users.new_7d} new in 7 days, ${d.users.verified} verified`} /><Stat label="Resumes" value={d.resumes.total} note={`${d.resumes.new_7d} new in 7 days`} /><Stat label="Active jobs" value={d.jobs.active} note={`${d.jobs.without_vector} without vector`} /><Stat label="Applications" value={d.applications.total} note={`${d.applications.new_7d} new in 7 days`} />
            <Stat label="Uploads (7 days)" value={d.pipeline.uploads_7d} /><Stat label="Failure rate (7 days)" value={d.pipeline.failure_rate == null ? null : `${d.pipeline.failure_rate}%`} /><Stat label="Processing p50" value={ms(d.pipeline.p50_ms)} /><Stat label="Processing p95" value={ms(d.pipeline.p95_ms)} /></div>
          {d.pipeline.errors.length > 0 && <Card><h2 className="mb-3 font-semibold text-white">Most frequent failures</h2><Table label="Failures" head={['Message', 'Count']} rows={d.pipeline.errors.map((e) => [e.message, e.count])} /></Card>}
        </>
      )}</Query>
    </div>
  );
};

const Users = () => {
  const client = useQueryClient();
  const { user } = useAuth();
  const [text, setText] = useState('');
  const [q, setQ] = useState('');
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ['admin', 'users', q, page], queryFn: () => admin.users({ q, page }), placeholderData: (p) => p });
  const set = useMutation({ mutationFn: ({ id, action }) => admin.setActive(id, action), onSuccess: () => client.invalidateQueries({ queryKey: ['admin'] }) });
  return <Card className="space-y-4"><form role="search" className="flex items-end gap-3" onSubmit={(e) => { e.preventDefault(); setPage(1); setQ(text); }}><Field label="Email or name"><input value={text} onChange={(e) => setText(e.target.value)} /></Field><Button type="submit" variant="secondary">Search</Button></form><ErrorNotice error={set.error} /><Query query={query}>{(d) => <><Table label="Users" head={['Email', 'Name', 'Joined', 'Resumes', 'Status', '']} rows={d.users.map((u) => [u.email, u.full_name ?? '', dateTime(u.created_at), u.resumes, <span key="s" className="flex gap-1">{u.is_admin && <Badge tone="blue">admin</Badge>}<Badge tone={u.is_active ? 'green' : 'red'}>{u.is_active ? 'active' : 'deactivated'}</Badge>{!u.verified && <Badge>unverified</Badge>}</span>, u.id !== user.id && <Button key="b" small variant="secondary" loading={set.isPending && set.variables.id === u.id} onClick={() => set.mutate({ id: u.id, action: u.is_active ? 'deactivate' : 'activate' })}>{u.is_active ? 'Deactivate' : 'Activate'}</Button>])} /><Pager d={d} page={page} set={setPage} /></>}</Query></Card>;
};

const Resumes = () => {
  const [stage, setStage] = useState('');
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ['admin', 'resumes', stage, page], queryFn: () => admin.resumes({ stage, page }), placeholderData: (p) => p });
  return <Card className="space-y-4"><Field label="Stage" className="w-48"><select value={stage} onChange={(e) => { setPage(1); setStage(e.target.value); }}><option value="">All</option>{['queued', 'extracting', 'parsing', 'embedding', 'scoring', 'completed', 'failed'].map((s) => <option key={s}>{s}</option>)}</select></Field><p className="text-sm text-slate-300">Titles and contents are personal and are not shown.</p><Query query={query}>{(d) => <><Table label="Resumes" head={['ID', 'User', 'Stage', 'Time', 'Parser', 'Created', 'Error']} rows={d.resumes.map((r) => [r.id, r.user_id, <Badge key="s" tone={r.stage === 'failed' ? 'red' : r.stage === 'completed' ? 'green' : 'blue'}>{r.stage}</Badge>, ms(r.processing_ms) ?? '—', r.parser_version ?? '—', dateTime(r.created_at), r.stage_error ?? ''])} /><Pager d={d} page={page} set={setPage} /></>}</Query></Card>;
};

const Sources = () => {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['admin', 'sources'], queryFn: admin.sources });
  const run = useMutation({ mutationFn: admin.ingest, onSuccess: () => setTimeout(() => client.invalidateQueries({ queryKey: ['admin', 'sources'] }), 5000) });
  return <Card className="space-y-4"><div className="flex items-center gap-3"><Button variant="secondary" loading={run.isPending} onClick={() => run.mutate()}>Read all boards now</Button>{run.isSuccess && <span role="status" className="text-sm text-emerald-200">Queued</span>}</div><ErrorNotice error={run.error} /><Query query={query}>{(rows) => <Table label="Job sources" head={['Source', 'Status', 'Found', 'New', 'Finished', 'Error']} rows={rows.map((r) => [r.source, <Badge key="s" tone={r.status === 'ok' ? 'green' : 'red'}>{r.status}</Badge>, r.found, r.added, dateTime(r.finished_at), r.error ?? ''])} />}</Query></Card>;
};

const VIEWS = { overview: Overview, users: Users, resumes: Resumes, sources: Sources };
const Admin = () => {
  const [tab, setTab] = useState('overview');
  const View = VIEWS[tab];
  return <Page title="Admin"><Tabs label="Admin sections" value={tab} onChange={setTab} tabs={[['overview', 'Overview'], ['users', 'Users'], ['resumes', 'Resumes'], ['sources', 'Job sources']]} /><View /></Page>;
};
export default Admin;
