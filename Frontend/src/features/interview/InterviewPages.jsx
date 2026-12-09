import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Trash2, Zap } from 'lucide-react';
import { interview } from '../../services/api';
import { Badge, Button, Card, Confirm, Empty, ErrorNotice, Field, Page, Query, dateTime } from '../../components/ui';
import { useResumes } from '../resumes/hooks';

const TYPES = { mixed: 'Mixed', behavioral: 'Behavioural', technical: 'Technical', hr: 'HR' };
const LEVELS = { '': 'From my resume and role', junior: 'Junior', mid: 'Mid', senior: 'Senior' };

export const InterviewHome = () => {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [params] = useSearchParams();
  const list = useResumes();
  const ready = list.data?.filter((r) => r.stage === 'completed') ?? [];
  const [v, setV] = useState({ job_title: params.get('role') || '', company: '', interview_type: 'mixed', level: '', question_count: 5, resume_id: '', job_description: '' });
  const set = (k) => ({ value: v[k], onChange: (e) => setV({ ...v, [k]: e.target.value }) });
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: interview.sessions });
  const [asking, setAsking] = useState(null);
  const start = useMutation({ mutationFn: () => interview.create({ ...v, question_count: Number(v.question_count), resume_id: v.resume_id ? Number(v.resume_id) : null }), onSuccess: (s) => { client.invalidateQueries({ queryKey: ['sessions'] }); client.invalidateQueries({ queryKey: ['dashboard'] }); navigate(`/app/interview/mock/${s.id}`); } });
  const remove = useMutation({ mutationFn: interview.remove, onSuccess: () => { setAsking(null); client.invalidateQueries({ queryKey: ['sessions'] }); client.invalidateQueries({ queryKey: ['dashboard'] }); } });
  return (
    <Page title="Interview practice" subtitle="Answer questions against the clock, then review your own answers with a checklist.">
      <Card as="form" aria-label="New session" onSubmit={(e) => { e.preventDefault(); start.mutate(); }} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field label="Role"><input required={!v.resume_id} maxLength={200} placeholder="e.g. Data analyst" {...set('job_title')} /></Field>
        <Field label="Company (optional)"><input maxLength={200} {...set('company')} /></Field>
        <Field label="Resume (optional)" hint="Questions are picked for the skills in it."><select {...set('resume_id')}><option value="">None</option>{ready.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}</select></Field>
        <Field label="Type"><select {...set('interview_type')}>{Object.entries(TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Level"><select {...set('level')}>{Object.entries(LEVELS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Questions"><input type="number" min={1} max={15} required {...set('question_count')} /></Field>
        <Field label="Job description (optional)" className="sm:col-span-2 lg:col-span-3"><textarea rows={3} maxLength={30000} {...set('job_description')} /></Field>
        <ErrorNotice error={start.error} className="sm:col-span-2 lg:col-span-3" />
        <Button type="submit" icon={Zap} loading={start.isPending}>Start practice</Button>
      </Card>
      <h2 className="text-lg font-semibold text-white">Your sessions</h2>
      <Query query={sessions}>{(rows) => (!rows.length ? <Empty icon={Zap} title="No sessions yet">Start one above.</Empty> : (
        <ul className="space-y-3">{rows.map((s) => (
          <Card as="li" key={s.id} className="flex flex-wrap items-center gap-4 py-4">
            <div className="min-w-0 flex-1"><Link to={`/app/interview/mock/${s.id}`} className="font-semibold text-white hover:underline">{s.job_title || 'General practice'}{s.company && ` at ${s.company}`}</Link><p className="text-sm text-slate-300">{dateTime(s.started_at)} · {TYPES[s.interview_type] ?? s.interview_type} · {s.answered} of {s.total} answered</p></div>
            <Badge tone={s.status === 'completed' ? 'green' : 'blue'}>{s.status === 'completed' ? 'Completed' : 'In progress'}</Badge>
            <Button small variant="secondary" to={`/app/interview/mock/${s.id}`}>{s.status === 'completed' ? 'Open' : 'Continue'}</Button>
            <button type="button" aria-label={`Delete session ${s.job_title || ''}`} onClick={() => setAsking(s)} className="rounded-lg p-2 text-slate-300 hover:bg-white/10 hover:text-rose-300"><Trash2 size={16} /></button>
          </Card>
        ))}</ul>
      ))}</Query>
      {asking && <Confirm title="Delete this session?" loading={remove.isPending} error={remove.error} onClose={() => setAsking(null)} onConfirm={() => remove.mutate(asking.id)}>Your answers in it are deleted for good.</Confirm>}
    </Page>
  );
};

export const QuestionBank = () => {
  const list = useResumes();
  const ready = list.data?.filter((r) => r.stage === 'completed') ?? [];
  const [form, setForm] = useState({ role: '', type: 'mixed', level: '', resume_id: '' });
  const [asked, setAsked] = useState(form);
  const set = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  const query = useQuery({ queryKey: ['questions', asked], staleTime: Infinity, queryFn: () => interview.questions({ ...asked, resume_id: asked.resume_id || undefined, count: 20 }) });
  return (
    <Page title="Question bank" subtitle="Written by people, not generated. Each question comes with the points a good answer covers." actions={<Button variant="secondary" to={`/app/interview${form.role ? `?role=${encodeURIComponent(form.role)}` : ''}`}>Practise these</Button>}>
      <Card as="form" aria-label="Question filters" onSubmit={(e) => { e.preventDefault(); setAsked(form); query.refetch(); }} className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Field label="Role"><input maxLength={200} {...set('role')} /></Field>
        <Field label="Type"><select {...set('type')}>{Object.entries(TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Level"><select {...set('level')}><option value="">Any</option><option value="junior">Junior</option><option value="mid">Mid</option><option value="senior">Senior</option></select></Field>
        <Field label="Resume"><select {...set('resume_id')}><option value="">None</option>{ready.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}</select></Field>
        <Button type="submit" loading={query.isFetching}>Show questions</Button>
      </Card>
      <Query query={query}>{(d) => (
        <ul className="space-y-3">{d.questions.map((q) => (
          <Card as="li" key={q.id}><details><summary className="cursor-pointer font-medium text-white">{q.question} <Badge>{TYPES[q.type] ?? q.type}</Badge></summary><p className="mt-3 text-sm text-slate-300">{q.why}</p><h3 className="mt-3 text-sm font-semibold text-slate-100">A good answer covers</h3><ul className="list-disc pl-5 text-sm text-slate-200">{q.outline.map((o) => <li key={o}>{o}</li>)}</ul><p className="mt-3 text-sm text-slate-200"><strong>Tip:</strong> {q.tips}</p></details></Card>
        ))}</ul>
      )}</Query>
    </Page>
  );
};
