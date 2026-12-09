import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ai, API_URL, refreshSession, session } from '../services/api';
import { readStream } from '../services/events';
import { Button, Card, cx, ErrorNotice, Field, Notice, Page, Query } from '../components/ui';

const ask = (messages) => fetch(`${API_URL}/api/ai/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${session.token}` }, body: JSON.stringify({ messages }) });

const Chat = () => {
  const status = useQuery({ queryKey: ['ai-status'], queryFn: ai.status });
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const send = async () => {
    const next = [...messages, { role: 'user', content: text.trim() }];
    setMessages(next); setText(''); setBusy(true); setError('');
    let reply = '';
    try {
      let res = await ask(next.slice(-39));
      if (res.status === 401) { await refreshSession(); res = await ask(next.slice(-39)); }
      if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error(b.reason || (typeof b.detail === 'string' ? b.detail : '') || 'The assistant could not answer. Please try again.'); }
      let done = false;
      await readStream(res, (name, data) => {
        if (name === 'failed') throw new Error(data.reason);
        if (name === 'done') done = true;
        else if (data.text) { reply += data.text; setMessages([...next, { role: 'assistant', content: reply }]); }
      });
      if (!done || !reply) throw new Error('The answer was cut off. Please try again.');
    } catch (e) {
      // a partial or failed answer is never kept as if it were complete
      setMessages(next.slice(0, -1)); setText(next.at(-1).content);
      setError(e instanceof TypeError ? 'The server cannot be reached.' : e.message);
    } finally { setBusy(false); }
  };
  return (
    <Page title="Career chat" subtitle="Answers are written by AI and can be wrong. Check important facts.">
      <Query query={status}>{(s) => (s.status !== 'ok' ? <Notice>{s.reason}</Notice> : (
        <>
          <Card aria-live="polite" className="min-h-64 space-y-4">{!messages.length && <p className="text-slate-300">Ask about your resume, a job or an interview. Your latest resume is used as context.</p>}{messages.map((m, i) => <div key={i} className={cx('max-w-[85%] rounded-2xl p-3 text-sm whitespace-pre-line', m.role === 'user' ? 'ml-auto bg-blue-600/40 text-white' : 'bg-slate-800 text-slate-100')}><span className="sr-only">{m.role === 'user' ? 'You: ' : 'Assistant: '}</span>{m.content}</div>)}</Card>
          <ErrorNotice error={error} />
          <form className="flex items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (text.trim() && !busy) send(); }}><Field label="Message" hideLabel className="flex-1"><textarea rows={2} maxLength={8000} value={text} onChange={(e) => setText(e.target.value)} /></Field><Button type="submit" loading={busy} disabled={!text.trim()}>Send</Button></form>
        </>
      ))}</Query>
    </Page>
  );
};
export default Chat;
