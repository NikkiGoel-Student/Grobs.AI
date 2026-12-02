import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ClipboardList, ExternalLink, Pencil, Plus, Trash2 } from 'lucide-react';
import { applications } from '../../services/api';
import { Badge, Button, Card, Confirm, Empty, ErrorNotice, Field, Modal, Page, Query, Tabs, date, safeHref } from '../../components/ui';

const STATUS = { applied: 'Applied', reviewing: 'In review', interview: 'Interview', offer: 'Offer', rejected: 'Rejected', withdrawn: 'Withdrawn' };
const TONE = { applied: 'blue', reviewing: 'blue', interview: 'amber', offer: 'green', rejected: 'red', withdrawn: 'grey' };
const today = () => new Date().toLocaleDateString('sv');

const Form = ({ row, onClose, save }) => {
  const [v, setV] = useState({ job_title: row?.job_title ?? '', company: row?.company ?? '', status: row?.status ?? 'applied', applied_date: row?.applied_date ?? today(), follow_up_date: row?.follow_up_date ?? '', next_step: row?.next_step ?? '', notes: row?.notes ?? '' });
  const set = (k) => ({ value: v[k], onChange: (e) => setV({ ...v, [k]: e.target.value }) });
  return (
    <Modal title={row ? 'Edit application' : 'Add application'} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate({ id: row?.id, body: { ...v, applied_date: v.applied_date || null, follow_up_date: v.follow_up_date || null } }); }}>
        <ErrorNotice error={save.error} />
        <Field label="Job title"><input required maxLength={300} {...set('job_title')} /></Field><Field label="Company"><input required maxLength={200} {...set('company')} /></Field>
        <Field label="Status"><select {...set('status')}>{Object.entries(STATUS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <div className="grid gap-3 sm:grid-cols-2"><Field label="Applied on"><input type="date" {...set('applied_date')} /></Field><Field label="Follow up on" hint="We remind you that day."><input type="date" {...set('follow_up_date')} /></Field></div>
        <Field label="Next step"><input maxLength={300} {...set('next_step')} /></Field><Field label="Notes"><textarea rows={3} maxLength={5000} {...set('notes')} /></Field>
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={save.isPending}>Save</Button></div>
      </form>
    </Modal>
  );
};

const Tracker = () => {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['applications'], queryFn: applications.list });
  const [editing, setEditing] = useState(null);
  const [asking, setAsking] = useState(null);
  const [tab, setTab] = useState('all');
  const done = () => { ['applications', 'dashboard', 'analytics'].forEach((k) => client.invalidateQueries({ queryKey: [k] })); setEditing(null); setAsking(null); };
  const save = useMutation({ mutationFn: ({ id, body }) => (id ? applications.update(id, body) : applications.create(body)), onSuccess: done });
  const status = useMutation({ mutationFn: ({ id, value }) => applications.update(id, { status: value }), onSuccess: done });
  const remove = useMutation({ mutationFn: applications.remove, onSuccess: done });
  return (
    <Page title="Applications" actions={<Button icon={Plus} onClick={() => { save.reset(); setEditing({}); }}>Add application</Button>}>
      <ErrorNotice error={status.error} />
      <Query query={query}>{(rows) => (!rows.length ? <Empty icon={ClipboardList} title="No applications yet" action={<Button to="/app/jobs">Search jobs</Button>}>Track a job from its page, or add one yourself.</Empty> : (
        <>
          <Tabs label="Status" value={tab} onChange={setTab} tabs={[['all', `All (${rows.length})`], ...Object.entries(STATUS).map(([k, l]) => [k, `${l} (${rows.filter((r) => r.status === k).length})`])]} />
          <ul className="space-y-3">{rows.filter((r) => tab === 'all' || r.status === tab).map((a) => (
            <Card as="li" key={a.id} className="flex flex-wrap items-center gap-4">
              <div className="min-w-0 flex-1"><p className="font-semibold text-white">{a.job_title} <Badge tone={TONE[a.status]}>{STATUS[a.status] ?? a.status}</Badge></p><p className="text-sm text-slate-200">{a.company} · applied {date(a.applied_date)}{a.follow_up_date && ` · follow up ${date(a.follow_up_date)}`}</p>{a.next_step && <p className="text-sm text-slate-300">Next: {a.next_step}</p>}{a.notes && <p className="mt-1 text-sm whitespace-pre-line text-slate-300">{a.notes}</p>}</div>
              <Field label={`Status of ${a.job_title}`} hideLabel className="w-36"><select value={a.status} onChange={(e) => status.mutate({ id: a.id, value: e.target.value })}>{Object.entries(STATUS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
              <div className="flex">{safeHref(a.job_link) && <a href={safeHref(a.job_link)} target="_blank" rel="noopener noreferrer" aria-label={`Open listing of ${a.job_title}`} className="rounded-lg p-2 text-slate-300 hover:bg-white/10"><ExternalLink size={16} /></a>}<button type="button" aria-label={`Edit ${a.job_title}`} onClick={() => { save.reset(); setEditing(a); }} className="rounded-lg p-2 text-slate-300 hover:bg-white/10"><Pencil size={16} /></button><button type="button" aria-label={`Delete ${a.job_title}`} onClick={() => setAsking(a)} className="rounded-lg p-2 text-slate-300 hover:bg-white/10 hover:text-rose-300"><Trash2 size={16} /></button></div>
            </Card>
          ))}</ul>
        </>
      ))}</Query>
      {editing && <Form row={editing.id ? editing : null} save={save} onClose={() => setEditing(null)} />}
      {asking && <Confirm title="Delete this application?" loading={remove.isPending} error={remove.error} onClose={() => setAsking(null)} onConfirm={() => remove.mutate(asking.id)}>{asking.job_title} at {asking.company}</Confirm>}
    </Page>
  );
};
export default Tracker;
