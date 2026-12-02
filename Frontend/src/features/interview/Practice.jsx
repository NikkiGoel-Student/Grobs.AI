import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Circle, Mic, MicOff } from 'lucide-react';
import { ai, interview } from '../../services/api';
import { Badge, Button, Card, cx, ErrorNotice, Field, Notice, Page, Query, dateTime } from '../../components/ui';

const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

/** Browser speech-to-text. The browser may send audio to its maker, so the user starts it explicitly. */
const Dictation = ({ onText }) => {
  const [on, setOn] = useState(false);
  const [error, setError] = useState('');
  const rec = useRef(null);
  useEffect(() => () => rec.current?.abort(), []);
  if (!Recognition) return null;
  const toggle = () => {
    if (on) { rec.current.stop(); return; }
    setError('');
    const r = new Recognition();
    Object.assign(r, { continuous: true, interimResults: false, lang: navigator.language });
    r.onresult = (e) => { for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) onText(e.results[i][0].transcript.trim()); };
    r.onerror = (e) => setError(e.error === 'not-allowed' ? 'The microphone is blocked. Allow it in the browser to dictate.' : e.error === 'no-speech' ? '' : 'Dictation stopped working. You can type instead.');
    r.onend = () => setOn(false);
    rec.current = r;
    r.start();
    setOn(true);
  };
  return <><Button variant="secondary" icon={on ? MicOff : Mic} aria-pressed={on} onClick={toggle}>{on ? 'Stop dictation' : 'Dictate'}</Button><span className="text-xs text-slate-300">{error || 'Dictation uses your browser’s speech service.'}</span></>;
};

const Attempt = ({ sessionId, question, attempt, number, latest, onSaved, aiOn }) => {
  const [checked, setChecked] = useState(attempt.review?.checked ?? []);
  const [note, setNote] = useState(attempt.review?.note ?? '');
  const review = useMutation({ mutationFn: () => interview.review(sessionId, attempt.id, { checked, note }), onSuccess: onSaved });
  const feedback = useMutation({ mutationFn: () => interview.aiFeedback(sessionId, attempt.id), onSuccess: onSaved });
  const c = attempt.coverage;
  const f = attempt.ai_feedback;
  return (
    <Card className="space-y-4">
      <h3 className="font-semibold text-white">Attempt {number} <span className="text-sm font-normal text-slate-300">{dateTime(attempt.created_at)} · {clock(attempt.time_taken_seconds || 0)}</span></h3>
      <p className="rounded-lg bg-slate-950/50 p-3 text-sm whitespace-pre-line text-slate-200">{attempt.answer_text}</p>
      {latest && c && (
        <>
          <div><h4 className="mb-2 text-sm font-semibold text-slate-100">Points your answer seems to touch: {c.touched} of {c.total} <span className="font-normal text-slate-300">(word comparison, not a grade)</span></h4>
            <ul className="space-y-1 text-sm">{c.points.map((p) => <li key={p.point} className={cx('flex gap-2', p.touched ? 'text-emerald-200' : 'text-slate-300')}>{p.touched ? <Check size={16} aria-label="touched" /> : <Circle size={16} aria-label="not found" />}{p.point}</li>)}</ul></div>
          <p className="text-sm text-slate-300">{c.words} words, about {clock(c.spoken_seconds)} when spoken. {c.has_number ? 'Includes a number.' : 'No number in it.'}{Object.keys(c.fillers).length > 0 && ` Filler words: ${Object.entries(c.fillers).map(([k, v]) => `${k} (${v})`).join(', ')}.`}</p>
          <fieldset className="space-y-1"><legend className="mb-1 text-sm font-semibold text-slate-100">Self-review: be honest with yourself</legend>
            {question.checklist.map((i) => <label key={i.key} className="flex items-center gap-2 text-sm text-slate-100"><input type="checkbox" className="h-4 w-4 accent-blue-500" checked={checked.includes(i.key)} onChange={(e) => setChecked(e.target.checked ? [...checked, i.key] : checked.filter((x) => x !== i.key))} />{i.label}</label>)}</fieldset>
          <Field label="What will you change next time?"><textarea rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          <div className="flex flex-wrap items-center gap-3"><Button small loading={review.isPending} onClick={() => review.mutate()}>Save self-review</Button>{review.isSuccess && <span role="status" className="text-sm text-emerald-200">Saved</span>}
            {aiOn && !f && <Button small variant="secondary" loading={feedback.isPending} onClick={() => feedback.mutate()}>Get AI feedback</Button>}</div>
          <ErrorNotice error={review.error || feedback.error} />
        </>
      )}
      {f && <Notice tone="info"><strong>AI feedback: {Math.round(f.score)}/100.</strong> {f.feedback}{f.strengths?.length > 0 && <> Strengths: {f.strengths.join('; ')}.</>}{f.improvements?.length > 0 && <> To improve: {f.improvements.join('; ')}.</>}</Notice>}
    </Card>
  );
};

const Question = ({ session, question, onSaved, aiOn }) => {
  const key = `answer-${question.id}`;
  const [text, setText] = useState(() => sessionStorage.getItem(key) || '');
  const [seconds, setSeconds] = useState(0);
  const [running, setRunning] = useState(false);
  useEffect(() => { if (!running) return undefined; const t = setInterval(() => setSeconds((s) => s + 1), 1000); return () => clearInterval(t); }, [running]);
  const change = (v) => { setText(v); sessionStorage.setItem(key, v); if (v && !running) setRunning(true); };
  const answer = useMutation({ mutationFn: () => interview.answer(session.id, question.id, { answer_text: text, time_taken_seconds: seconds }), onSuccess: () => { sessionStorage.removeItem(key); setText(''); setRunning(false); setSeconds(0); onSaved(); } });
  return (
    <div className="space-y-4">
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center gap-2"><Badge>{question.type}</Badge><span className="text-sm text-slate-300">{question.why}</span></div>
        <h2 className="text-xl font-semibold text-white">{question.question}</h2>
        <p className="text-sm text-slate-200"><strong>Tip:</strong> {question.tips}</p>
        <Field label={question.attempts.length ? 'Try again' : 'Your answer'} hint="The outline appears after your first attempt."><textarea rows={8} maxLength={8000} value={text} onChange={(e) => change(e.target.value)} /></Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button loading={answer.isPending} disabled={!text.trim()} onClick={() => answer.mutate()}>Submit answer</Button>
          <Dictation onText={(t) => setText((old) => { const v = old ? `${old} ${t}` : t; sessionStorage.setItem(key, v); setRunning(true); return v; })} />
          <span className="ml-auto flex items-center gap-2 text-slate-200"><span role="timer" aria-label="Time" className="font-mono text-lg">{clock(seconds)}</span><Button small variant="ghost" onClick={() => setRunning(!running)}>{running ? 'Pause' : 'Start timer'}</Button></span>
        </div>
        <ErrorNotice error={answer.error} />
      </Card>
      {question.outline && <Card><h3 className="mb-2 font-semibold text-white">A good answer covers</h3><ul className="list-disc pl-5 text-sm text-slate-200">{question.outline.map((o) => <li key={o}>{o}</li>)}</ul></Card>}
      {[...question.attempts].reverse().map((a, i) => <Attempt key={a.id} sessionId={session.id} question={question} attempt={a} number={question.attempts.length - i} latest={i === 0} onSaved={onSaved} aiOn={aiOn} />)}
    </div>
  );
};

const Practice = () => {
  const { id } = useParams();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['sessions', Number(id)], queryFn: () => interview.get(id) });
  const aiStatus = useQuery({ queryKey: ['ai-status'], queryFn: ai.status, staleTime: 5 * 60e3 });
  const [at, setAt] = useState(null);
  const refresh = () => ['sessions', 'dashboard', 'analytics'].forEach((k) => client.invalidateQueries({ queryKey: [k] }));
  const finish = useMutation({ mutationFn: () => interview.complete(id), onSuccess: refresh });
  const reopen = useMutation({ mutationFn: () => interview.reopen(id), onSuccess: refresh });
  return (
    <Query query={query}>{(s) => {
      const first = s.questions.findIndex((q) => !q.attempts.length);
      const i = at ?? Math.max(0, first);
      const q = s.questions[i];
      return (
        <Page title={s.job_title || 'Interview practice'} subtitle={[s.company, `${s.level} level`, `${s.answered} of ${s.total} answered`].filter(Boolean).join(' · ')} back="/app/interview"
          actions={s.status === 'completed' ? <Button variant="secondary" loading={reopen.isPending} onClick={() => reopen.mutate()}>Continue practising</Button> : <Button variant="secondary" loading={finish.isPending} onClick={() => finish.mutate()}>Finish session</Button>}>
          <ErrorNotice error={finish.error || reopen.error} />
          {s.status === 'completed' && (
            <Card><h2 className="mb-3 text-lg font-semibold text-white">Summary (self-review)</h2>
              <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">{[['Answered', `${s.answered} of ${s.total}`], ['Outline points touched', s.points_total ? `${s.points_touched} of ${s.points_total}` : '—'], ['Checklist', s.checklist_total ? `${s.checklist_done} of ${s.checklist_total}` : 'Not filled in'], ['Time', clock(s.seconds)]].map(([k, v]) => <div key={k}><dt className="text-sm text-slate-300">{k}</dt><dd className="text-xl font-semibold text-white">{v}</dd></div>)}</dl>
              <p className="mt-3 text-sm text-slate-300">These numbers count what you answered and ticked. They are not a grade.</p></Card>
          )}
          {!s.questions.length ? <Notice tone="warning">No questions were found for this choice. Start a new session with another role or type.</Notice> : (
            <>
              <nav aria-label="Questions" className="flex flex-wrap gap-2">{s.questions.map((x, n) => <button key={x.id} type="button" aria-current={n === i ? 'step' : undefined} aria-label={`Question ${n + 1}${x.attempts.length ? ', answered' : ''}`} onClick={() => setAt(n)} className={cx('h-10 w-10 rounded-xl border text-sm font-semibold', n === i ? 'border-blue-400 bg-blue-600 text-white' : x.attempts.length ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-100' : 'border-white/15 text-slate-200 hover:bg-white/10')}>{n + 1}</button>)}</nav>
              <Question key={q.id} session={s} question={q} onSaved={() => { setAt(i); refresh(); }} aiOn={aiStatus.data?.status === 'ok'} />
              <div className="flex justify-between"><Button variant="secondary" disabled={!i} onClick={() => setAt(i - 1)}>Previous</Button><Button variant="secondary" disabled={i === s.questions.length - 1} onClick={() => setAt(i + 1)}>Next question</Button></div>
            </>
          )}
        </Page>
      );
    }}</Query>
  );
};
export default Practice;
