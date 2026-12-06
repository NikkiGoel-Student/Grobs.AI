import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bookmark, ExternalLink, Search } from 'lucide-react';
import { applications, errorText, jobs, users } from '../../services/api';
import { Badge, Button, Card, Empty, ErrorNotice, Field, Notice, Page, Query, dateTime, safeHref, scoreTone } from '../../components/ui';
import { useResumes } from '../resumes/hooks';

const useSave = () => {
  const client = useQueryClient();
  return useMutation({ mutationFn: (j) => (j.saved ? jobs.unsave(j.id) : jobs.save(j.id)), onSuccess: () => ['jobs', 'job', 'saved', 'recommended', 'dashboard'].forEach((k) => client.invalidateQueries({ queryKey: [k] })) });
};
const SaveButton = ({ job }) => {
  const save = useSave();
  return <><Button small variant="secondary" icon={Bookmark} aria-pressed={job.saved} loading={save.isPending} onClick={() => save.mutate(job)}>{job.saved ? 'Saved' : 'Save'}</Button>{save.isError && <span role="alert" className="text-sm text-rose-200">{errorText(save.error)}</span>}</>;
};

const JobCard = ({ job, children }) => (
  <Card as="li" className="space-y-3">
    <div className="flex flex-wrap items-start gap-3">
      <div className="min-w-0 flex-1"><Link to={`/app/jobs/${job.id}`} className="font-semibold text-white hover:underline">{job.title}</Link><p className="text-sm text-slate-200">{job.company}{job.location && ` · ${job.location}`}</p></div>
      {job.score != null && <Badge tone={scoreTone(job.score)}>{job.score}% match</Badge>}
    </div>
    <div className="flex flex-wrap gap-2">{job.remote && <Badge tone="blue">Remote</Badge>}{job.job_type && <Badge>{job.job_type}</Badge>}{job.salary_range && <Badge tone="green">{job.salary_range}</Badge>}{!job.is_active && <Badge tone="amber">No longer listed</Badge>}</div>
    {children}
    <div className="flex flex-wrap items-center gap-2"><Button small to={`/app/jobs/${job.id}`}>Details</Button><SaveButton job={job} /><span className="ml-auto text-xs text-slate-300">{job.source}{job.posted_date && ` · ${job.posted_date}`}</span></div>
  </Card>
);

export const JobSearch = () => {
  const [params, setParams] = useSearchParams();
  // the country defaults to the one in the person's job preferences (Q7.3); "any" turns it off
  const settings = useQuery({ queryKey: ['settings'], queryFn: users.settings });
  const countries = useQuery({ queryKey: ['countries'], queryFn: jobs.countries, staleTime: Infinity });
  const mine = settings.data?.job_preferences?.country || '';
  const now = { q: params.get('q') || '', location: params.get('location') || '', remote: params.get('remote') || '', days: params.get('days') || '', job_type: params.get('job_type') || '', sort: params.get('sort') || 'relevance', country: params.get('country') || mine || 'any' };
  const page = Number(params.get('page')) || 1;
  const query = useQuery({ queryKey: ['jobs', now, page], enabled: !settings.isPending, placeholderData: (p) => p, queryFn: () => jobs.search({ ...now, country: now.country === 'any' ? undefined : now.country, remote: now.remote || undefined, days: now.days || undefined, page }) });
  const go = (next) => setParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v)));
  return (
    <Page title="Job search" subtitle={query.data?.updated_at ? `Real openings from public job boards. Last updated ${dateTime(query.data.updated_at)}.` : undefined}>
      <Card as="form" role="search" aria-label="Job filters" key={params.toString()} onSubmit={(e) => { e.preventDefault(); go(Object.fromEntries(new FormData(e.currentTarget))); }} className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-7">
        <Field label="Title, skill or company" className="lg:col-span-2"><input name="q" defaultValue={now.q} maxLength={200} /></Field>
        <Field label="Country" hint={now.country !== 'any' ? 'Includes remote jobs open to anyone.' : undefined}><select name="country" defaultValue={now.country}><option value="any">Any country</option>{(countries.data || []).map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}</select></Field>
        <Field label="City or region"><input name="location" defaultValue={now.location} maxLength={100} /></Field>
        <Field label="Workplace"><select name="remote" defaultValue={now.remote}><option value="">Any</option><option value="true">Remote</option><option value="false">On site</option></select></Field>
        <Field label="Posted"><select name="days" defaultValue={now.days}><option value="">Any time</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select></Field>
        <Field label="Sort by"><select name="sort" defaultValue={now.sort}><option value="relevance">Relevance</option><option value="date">Newest</option></select></Field>
        <Button type="submit" icon={Search} className="lg:col-start-7">Search</Button>
      </Card>
      <Query query={query}>{(d) => (
        <>
          <p role="status" className="text-slate-200">{d.total.toLocaleString()} job{d.total === 1 ? '' : 's'}{d.mode === 'text' && now.q && ' (by words only: meaning-based search is not available right now)'}</p>
          {!d.jobs.length ? <Empty icon={Search} title="No jobs found">{d.updated_at ? 'Try fewer words or remove a filter.' : 'Job listings have not been loaded yet. They are read from public job boards every six hours.'}</Empty> : <ul className="grid gap-4 lg:grid-cols-2">{d.jobs.map((j) => <JobCard key={j.id} job={j}><p className="line-clamp-2 text-sm text-slate-300">{j.description}</p></JobCard>)}</ul>}
          {d.total > d.size && <nav aria-label="Pages" className="flex items-center justify-center gap-4"><Button variant="secondary" disabled={page <= 1} onClick={() => go({ ...now, page: String(page - 1) })}>Previous</Button><span className="text-slate-200">Page {page} of {Math.ceil(d.total / d.size)}</span><Button variant="secondary" disabled={page * d.size >= d.total} onClick={() => go({ ...now, page: String(page + 1) })}>Next</Button></nav>}
        </>
      )}</Query>
    </Page>
  );
};

export const JobDetail = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['job', Number(id)], queryFn: () => jobs.get(id) });
  const list = useResumes();
  const ready = list.data?.filter((r) => r.stage === 'completed') ?? [];
  const [chosen, setChosen] = useState('');
  const resumeId = chosen || ready[0]?.id;
  const track = useMutation({ mutationFn: (j) => applications.create({ job_id: j.id, job_title: j.title, company: j.company, resume_id: resumeId ? Number(resumeId) : null }), onSuccess: () => ['applications', 'dashboard', 'analytics'].forEach((k) => client.invalidateQueries({ queryKey: [k] })) });
  return (
    <Query query={query}>{(j) => (
      <Page title={j.title} subtitle={`${j.company}${j.location ? ` · ${j.location}` : ''}`} back="/app/jobs" actions={<><SaveButton job={j} />{safeHref(j.job_link) && <a href={safeHref(j.job_link)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-500"><ExternalLink size={16} aria-hidden />Apply on {j.source}</a>}</>}>
        {!j.is_active && <Notice tone="warning">This job is no longer listed by {j.company}.</Notice>}
        <Card className="flex flex-wrap items-end gap-3">
          {ready.length > 0 && <><Field label="Resume" className="w-64"><select value={resumeId} onChange={(e) => setChosen(e.target.value)}>{ready.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}</select></Field><Button variant="secondary" onClick={() => navigate(`/app/resumes/${resumeId}?tab=match&job=${j.id}`)}>Compare with this resume</Button></>}
          <Button variant="secondary" loading={track.isPending} disabled={track.isSuccess} onClick={() => track.mutate(j)}>{track.isSuccess ? 'Tracked' : 'I applied: track it'}</Button>
          {track.isSuccess && <Link to="/app/jobs/tracker" className="text-sm text-blue-300 underline">Open the tracker</Link>}
          <ErrorNotice error={track.error} className="w-full" />
        </Card>
        {j.skills.length > 0 && <Card><h2 className="mb-3 font-semibold text-white">Skills named in this job</h2><ul className="flex flex-wrap gap-2">{j.skills.map((s) => <li key={s}><Badge>{s}</Badge></li>)}</ul></Card>}
        <Card><h2 className="mb-3 font-semibold text-white">Description</h2><p className="text-sm leading-relaxed whitespace-pre-line text-slate-200">{j.description}</p></Card>
      </Page>
    )}</Query>
  );
};

export const Recommended = () => {
  const [params, setParams] = useSearchParams();
  const list = useResumes();
  const ready = list.data?.filter((r) => r.stage === 'completed' && r.ats_score != null) ?? [];
  const id = Number(params.get('resume')) || ready[0]?.id;
  const query = useQuery({ queryKey: ['recommended', id], queryFn: () => jobs.recommended(id), enabled: Boolean(id) });
  return (
    <Page title="Recommended jobs" subtitle="Compared with your resume by skills, title and text. Calculated by rules, not AI.">
      <Query query={list}>{() => (!ready.length ? <Empty icon={Search} title="Upload a resume first" action={<Button to="/app/resumes/upload">Upload a resume</Button>}>Recommendations are calculated from your resume.</Empty> : (
        <>
          <Field label="Based on" className="max-w-sm"><select value={id} onChange={(e) => setParams({ resume: e.target.value })}>{ready.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}</select></Field>
          <Query query={query} label="Comparing jobs…">{(d) => (
            <>
              {d.status !== 'ok' && <Notice tone="warning">{d.reason}</Notice>}
              {d.notice && <Notice tone="info">{d.notice}</Notice>}
              {d.filters && <p className="text-sm text-slate-200">{[d.filters.country_name ? `Jobs in ${d.filters.country_name}${d.filters.include_remote ? ' and remote jobs open to anyone' : ''}` : 'Jobs in every country', d.filters.city && `${d.filters.city} first`, d.filters.level && `${d.filters.level} level`].filter(Boolean).join(' · ')}. <Link to="/app/settings" className="text-blue-300 underline">Change</Link></p>}
              {!d.jobs.length && d.status !== 'unavailable' && <Empty icon={Search} title="No matching jobs yet" action={<Button to="/app/jobs">Search all jobs</Button>}>Add more skills to your resume, or check again after the next update.</Empty>}
              <ul className="grid gap-4 lg:grid-cols-2">{d.jobs.map((j) => (
                <JobCard key={j.id} job={j}>
                  <ul className="list-disc pl-5 text-sm text-slate-100">{j.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
                  {j.matched.length > 0 && <p className="text-sm text-slate-200"><span className="text-emerald-200">You have:</span> {j.matched.join(', ')}</p>}
                  {j.missing.length > 0 && <p className="text-sm text-slate-200"><span className="text-amber-200">Missing:</span> {j.missing.join(', ')}</p>}
                </JobCard>
              ))}</ul>
            </>
          )}</Query>
        </>
      ))}</Query>
    </Page>
  );
};

export const SavedJobs = () => {
  const query = useQuery({ queryKey: ['saved'], queryFn: jobs.saved });
  return <Page title="Saved jobs"><Query query={query}>{(rows) => (!rows.length ? <Empty icon={Bookmark} title="No saved jobs" action={<Button to="/app/jobs">Search jobs</Button>}>Save a job to find it here later.</Empty> : <ul className="grid gap-4 lg:grid-cols-2">{rows.map((s) => <JobCard key={s.id} job={s.job} />)}</ul>)}</Query></Page>;
};
