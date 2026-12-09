import { useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Pencil, Sparkles } from 'lucide-react';
import { jobs as jobsApi, resumes, ai } from '../../services/api';
import { Badge, Bar, Button, Card, Empty, ErrorNotice, Field, Notice, Page, Query, Tabs, dateTime, saveBlob, scoreTone } from '../../components/ui';
import Progress from './Progress';
import { isRunning, useResume, useResumeMutation } from './hooks';

const Preview = ({ resume }) => {
  const options = useQuery({ queryKey: ['templates'], queryFn: resumes.templates, staleTime: Infinity });
  const template = resume.template_name;
  const html = useQuery({ queryKey: ['resumes', resume.id, 'html', template, resume.updated_at], queryFn: () => resumes.html(resume.id, template) });
  const choose = useResumeMutation((t) => resumes.update(resume.id, { template_name: t }));
  const pdf = useMutation({ mutationFn: () => resumes.pdf(resume.id, template).then((r) => saveBlob(r.data, `${(resume.document.basics.name || resume.title).replace(/[^\w -]/g, '')}.pdf`)) });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Template" className="w-72"><select value={template} disabled={choose.isPending} onChange={(e) => choose.mutate(e.target.value)}>{(options.data?.templates ?? [{ name: template, label: template }]).map((t) => <option key={t.name} value={t.name}>{t.label}</option>)}</select></Field>
        <Button icon={Download} loading={pdf.isPending} disabled={options.data && !options.data.pdf_available} onClick={() => pdf.mutate()}>Download PDF</Button>
      </div>
      {options.data && !options.data.pdf_available && <Notice tone="warning">PDF export is not set up on this server.</Notice>}
      <ErrorNotice error={pdf.error || choose.error} />
      <Query query={html}>{(doc) => <iframe title="Resume preview" sandbox="" srcDoc={doc} className="h-[80vh] w-full rounded-xl border border-white/10 bg-white" />}</Query>
    </div>
  );
};

const Score = ({ resume }) => {
  const q = useQuery({ queryKey: ['resumes', resume.id, 'score', resume.updated_at], queryFn: () => resumes.score(resume.id) });
  return (
    <Query query={q}>{(s) => (
      <div className="space-y-4">
        <Card className="flex flex-wrap items-center gap-6"><p className="text-5xl font-bold text-white">{s.score}<span className="text-xl font-normal text-slate-300"> / {s.max}</span></p>
          <p className="max-w-xl text-slate-200">How easily software and recruiters can read this resume, from a fixed checklist. It is calculated by rules, not AI, and does not depend on any job. To compare with a job, use Match.</p></Card>
        <ul className="grid gap-4 md:grid-cols-2">
          {s.items.map((i) => (
            <Card as="li" key={i.key} className="space-y-2"><div className="flex justify-between"><h3 className="font-semibold text-white">{i.label}</h3><span className="text-slate-200">{i.points} / {i.max}</span></div><Bar value={i.points} max={i.max} label={i.label} />
              <p className="text-sm text-slate-200">{i.reason}</p>{i.fix && <p className="text-sm text-amber-200">{i.fix}</p>}</Card>
          ))}
        </ul>
      </div>
    )}</Query>
  );
};

const setAt = (doc, path, value) => {
  const next = structuredClone(doc);
  const keys = path.split('.');
  const last = keys.pop();
  keys.reduce((o, k) => o[k], next)[last] = value;
  return next;
};
const getAt = (doc, path) => path.split('.').reduce((o, k) => o?.[k], doc);

const Suggestion = ({ s, resume, onDone, canRewrite }) => {
  const editable = /\.bullets\.\d+$|^basics\.summary$/.test(s.path) && Boolean(s.text);
  const [text, setText] = useState(s.text);
  const [open, setOpen] = useState(false);
  const apply = useResumeMutation((value) => resumes.update(resume.id, { document: setAt(resume.document, s.path, value), label: 'Accepted a suggestion' }), () => onDone(s.id));
  const rewrite = useMutation({ mutationFn: () => resumes.rewrite(resume.id, [s.text]) });
  const proposal = rewrite.data?.rewrites[0];
  const stale = editable && getAt(resume.document, s.path) !== s.text;
  return (
    <Card as="li" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">{s.severity === 'important' && <Badge tone="amber">Important</Badge>}<Badge>{s.rule.replaceAll('_', ' ')}</Badge>{s.where && <span className="text-sm text-slate-300">{s.where}</span>}</div>
      <p className="text-slate-100">{s.message}</p>
      {editable && <blockquote className="border-l-2 border-white/20 pl-3 text-sm text-slate-300">{s.text}</blockquote>}
      {s.options.length > 0 && <ul className="space-y-2">{s.options.map((o) => <li key={o} className="flex items-start gap-3 rounded-lg bg-emerald-500/10 p-2 text-sm text-slate-100"><span className="flex-1">{o}</span><Button small variant="secondary" disabled={stale} loading={apply.isPending && apply.variables === o} onClick={() => apply.mutate(o)}>Use this</Button></li>)}</ul>}
      {proposal && (proposal.changed ? (
        <div className="rounded-lg bg-blue-500/10 p-3 text-sm"><p className="text-slate-100">{proposal.rewrite}</p>
          {proposal.flags.length > 0 ? <Notice tone="warning" className="mt-2">The AI added something that is not in your text: {proposal.flags.join(', ')}. Use it only if it is true: edit it below.</Notice> : <Button small className="mt-2" disabled={stale} onClick={() => apply.mutate(proposal.rewrite)}>Use the AI version</Button>}</div>
      ) : <p className="text-sm text-slate-300">The AI found nothing to improve.</p>)}
      {open && <Field label="Your version"><textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} /></Field>}
      <ErrorNotice error={apply.error || rewrite.error} />
      <div className="flex flex-wrap gap-2">
        {editable && (open ? <Button small loading={apply.isPending} disabled={!text.trim() || text === s.text || stale} onClick={() => apply.mutate(text.trim())}>Save my version</Button> : <Button small variant="secondary" onClick={() => setOpen(true)}>Edit</Button>)}
        {!editable && <Button small variant="secondary" to={`/app/resumes/${resume.id}/edit`}>Open the editor</Button>}
        {canRewrite && editable && s.path.includes('bullets') && !proposal && <Button small variant="secondary" icon={Sparkles} loading={rewrite.isPending} onClick={() => rewrite.mutate()}>Suggest with AI</Button>}
        <Button small variant="ghost" onClick={() => onDone(s.id)}>Dismiss</Button>
      </div>
    </Card>
  );
};

const Suggestions = ({ resume }) => {
  const key = `dismissed-${resume.id}`;
  const [gone, setGone] = useState(() => JSON.parse(sessionStorage.getItem(key) || '[]'));
  const aiStatus = useQuery({ queryKey: ['ai-status'], queryFn: ai.status, staleTime: 5 * 60e3 });
  const q = useQuery({ queryKey: ['resumes', resume.id, 'suggestions', resume.updated_at], queryFn: () => resumes.suggestions(resume.id), placeholderData: (p) => p });
  const done = (id, text) => { const n = [...gone, `${id}|${text}`]; setGone(n); sessionStorage.setItem(key, JSON.stringify(n)); };
  return (
    <Query query={q}>{(d) => {
      const list = d.suggestions.filter((s) => !gone.includes(`${s.id}|${s.text}`));
      return (
        <div className="space-y-4">
          <p className="text-slate-200">{list.length} suggestion{list.length === 1 ? '' : 's'} from writing rules. Nothing changes until you accept it, and nothing is added that you did not write.</p>
          {!list.length ? <Empty title="No suggestions left">Your resume follows all the writing rules we check.</Empty> : <ul className="space-y-4">{list.map((s) => <Suggestion key={`${s.id}|${s.text}`} s={s} resume={resume} canRewrite={aiStatus.data?.status === 'ok'} onDone={(id) => done(id, s.text)} />)}</ul>}
        </div>
      );
    }}</Query>
  );
};

const SkillList = ({ title, items, tone, empty, children }) => (
  <Card><h3 className="mb-3 font-semibold text-white">{title} ({items.length})</h3>{items.length ? children ?? <ul className="flex flex-wrap gap-2">{items.map((m) => <li key={m.name}><Badge tone={tone}>{m.name}{!m.required && ' (optional)'}</Badge></li>)}</ul> : <p className="text-sm text-slate-300">{empty}</p>}</Card>
);

const Match = ({ resume }) => {
  const [params] = useSearchParams();
  const client = useQueryClient();
  const jobId = params.get('job') ? Number(params.get('job')) : null;
  const job = useQuery({ queryKey: ['job', jobId], queryFn: () => jobsApi.get(jobId), enabled: Boolean(jobId) });
  const [text, setText] = useState('');
  const [have, setHave] = useState([]);
  const body = () => (jobId ? { job_id: jobId } : { job_description: text });
  const match = useMutation({ mutationFn: () => resumes.match(resume.id, body()), onSuccess: () => { setHave([]); tailor.reset(); save.reset(); client.invalidateQueries({ queryKey: ['billing'] }); } });
  const tailor = useMutation({ mutationFn: () => resumes.tailor(resume.id, { ...body(), confirmed_skills: have }) });
  const save = useResumeMutation(() => resumes.tailor(resume.id, { ...body(), confirmed_skills: have, save: true }), () => { client.invalidateQueries({ queryKey: ['resumes'] }); match.mutate(); });
  const m = match.data;
  return (
    <div className="space-y-4">
      <Card className="space-y-4">
        {jobId ? <Query query={job}>{(j) => <p className="text-slate-100">Comparing with <strong className="text-white">{j.title}</strong> at {j.company}.</p>}</Query>
          : <Field label="Job description" hint="Paste the whole text, including the requirements."><textarea rows={8} maxLength={30000} value={text} onChange={(e) => setText(e.target.value)} /></Field>}
        <Button loading={match.isPending} disabled={!jobId && text.trim().length < 40} onClick={() => match.mutate()}>Compare</Button>
        <ErrorNotice error={match.error} />
        {save.isSuccess && <Notice tone="success">Saved as a new version of this resume. You can restore the old one under Versions.</Notice>}
      </Card>
      {m && (
        <>
          {m.status !== 'ok' ? <Notice tone="warning">{m.reason}</Notice> : (
            <Card className="space-y-2"><p className="flex items-baseline gap-3"><span className="text-4xl font-bold text-white">{m.score}%</span><Badge tone={scoreTone(m.score)}>match</Badge></p><p className="text-slate-200">{m.explanation}</p>
              <p className="text-sm text-slate-300">{m.similarity_points == null ? `Skills: ${m.skill_coverage}%. Text matching was not available, so the score is the skill part only.` : `Skills: ${m.skill_coverage}% (70% of the score). Similarity of the texts: ${m.similarity_points}% (30% of the score).`}</p></Card>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            <SkillList title="In your resume" items={m.matched} tone="green" empty="None of the skills this job names were found." />
            <SkillList title="Missing" items={m.missing} empty="No skill is missing.">
              <fieldset><legend className="mb-2 text-sm text-slate-300">Tick only what you really can do. It is added to your skills when you save.</legend>
                {m.missing.map((s) => <label key={s.name} className="flex items-center gap-2 py-0.5 text-sm text-slate-100"><input type="checkbox" className="h-4 w-4 accent-blue-500" checked={have.includes(s.name)} onChange={(e) => { setHave(e.target.checked ? [...have, s.name] : have.filter((x) => x !== s.name)); tailor.reset(); }} />{s.name}{!s.required && ' (optional)'}</label>)}</fieldset>
            </SkillList>
          </div>
          <Card className="space-y-3"><h3 className="font-semibold text-white">Tailor this resume to the job</h3><p className="text-sm text-slate-200">Puts matching skills and the most relevant bullets first. The wording stays yours.</p>
            <Button variant="secondary" loading={tailor.isPending} onClick={() => tailor.mutate()}>Show changes</Button>
            <ErrorNotice error={tailor.error || save.error} />
            {tailor.data && (tailor.data.changes.length ? <><ul className="list-disc space-y-1 pl-5 text-sm text-slate-100">{tailor.data.changes.map((c) => <li key={c}>{c}</li>)}</ul>{tailor.data.added.length > 0 && tailor.data.before != null && <p className="text-sm text-slate-300">Skill match: {tailor.data.before}% → {tailor.data.after}%</p>}<Button loading={save.isPending} onClick={() => save.mutate()}>Save as a new version</Button></> : <Notice>This resume is already in the best order for this job.</Notice>)}
          </Card>
        </>
      )}
    </div>
  );
};

const Versions = ({ resume }) => {
  const q = useQuery({ queryKey: ['resumes', resume.id, 'versions', resume.updated_at], queryFn: () => resumes.versions(resume.id) });
  const restore = useResumeMutation((v) => resumes.restore(resume.id, v));
  return (
    <Query query={q}>{(rows) => (
      <div className="space-y-3"><ErrorNotice error={restore.error} />
        <ul className="space-y-3">{rows.map((v, i) => <Card as="li" key={v.id} className="flex flex-wrap items-center gap-3 py-4"><div className="flex-1"><p className="font-medium text-white">Version {v.number}: {v.label}</p><p className="text-sm text-slate-300">{dateTime(v.created_at)}</p></div>{v.ats_score != null && <Badge tone={scoreTone(v.ats_score)}>{v.ats_score}/100</Badge>}
          {i === 0 ? <Badge tone="blue">Current</Badge> : v.restorable && <Button small variant="secondary" loading={restore.isPending && restore.variables === v.id} onClick={() => restore.mutate(v.id)}>Restore</Button>}</Card>)}</ul></div>
    )}</Query>
  );
};

const TABS = [['preview', 'Preview & PDF'], ['score', 'Score'], ['suggestions', 'Suggestions'], ['match', 'Match a job'], ['versions', 'Versions']];
const VIEWS = { preview: Preview, score: Score, suggestions: Suggestions, match: Match, versions: Versions };

const ResumeDetail = () => {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const query = useResume(id);
  const tab = VIEWS[params.get('tab')] ? params.get('tab') : 'preview';
  const View = VIEWS[tab];
  return (
    <Query query={query}>{(r) => (
      <Page title={r.title} subtitle={r.target_role} back="/app/resumes" actions={r.document && !isRunning(r) && <><Button variant="secondary" to={`/app/jobs/recommended?resume=${r.id}`}>Find jobs</Button><Button icon={Pencil} to={`/app/resumes/${r.id}/edit`}>Edit</Button></>}>
        {isRunning(r) || !r.document ? <Progress resume={r} /> : (
          <>
            {r.stage === 'failed' && <Notice tone="error">{r.stage_error}</Notice>}
            {!r.confirmed && <Notice tone="warning" action={<Button small to={`/app/resumes/${r.id}/review`}>Check now</Button>}>You have not checked the extracted details yet.</Notice>}
            {r.warning && <Notice tone="warning">{r.warning}</Notice>}
            <Tabs label="Resume views" tabs={TABS} value={tab} onChange={(t) => setParams((p) => { p.set('tab', t); return p; }, { replace: true })} />
            <View resume={r} />
          </>
        )}
      </Page>
    )}</Query>
  );
};
export default ResumeDetail;
