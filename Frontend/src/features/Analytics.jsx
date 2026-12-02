import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Bar as Column, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { users } from '../services/api';
import { Badge, Bar, Card, Field, Page, Query, date, dateTime } from '../components/ui';

const Stat = ({ label, value, note }) => <Card className="p-5"><p className="text-sm text-slate-300">{label}</p><p className="mt-1 text-3xl font-bold text-white">{value ?? '—'}</p>{note && <p className="mt-1 text-xs text-slate-300">{note}</p>}</Card>;

const Analytics = () => {
  const [range, setRange] = useState('30d');
  const query = useQuery({ queryKey: ['analytics', range], queryFn: () => users.analytics(range), placeholderData: (p) => p });
  return (
    <Page title="Analytics" subtitle="Counted from your own resumes, applications and practice." actions={<Field label="Period" hideLabel><select value={range} onChange={(e) => setRange(e.target.value)}><option value="7d">Last 7 days</option><option value="30d">Last 30 days</option><option value="90d">Last 90 days</option><option value="1y">Last year</option></select></Field>}>
      <Query query={query}>{(d) => (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4"><Stat label="Applications" value={d.applications} /><Stat label="Reached interview" value={d.interview_rate == null ? null : `${d.interview_rate}%`} note={d.interview_rate == null ? 'No applications in this period' : 'Share of your applications'} /><Stat label="Offers" value={d.offer_rate == null ? null : `${d.offer_rate}%`} /><Stat label="Average resume score" value={d.average_score} note={d.average_score == null ? 'No scored resumes' : 'All resumes'} /></div>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card><h2 className="mb-4 font-semibold text-white">Applications over time</h2>{d.applications ? <><div aria-hidden className="h-64"><ResponsiveContainer><BarChart data={d.trend}><CartesianGrid stroke="#334155" vertical={false} /><XAxis dataKey="from" tick={{ fill: '#cbd5e1', fontSize: 12 }} tickFormatter={(v) => v.slice(5)} /><YAxis allowDecimals={false} tick={{ fill: '#cbd5e1', fontSize: 12 }} width={28} /><Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155' }} labelFormatter={(v) => `From ${date(v)}`} /><Column dataKey="applications" name="Applications" fill="#60a5fa" radius={[4, 4, 0, 0]} isAnimationActive={false} /></BarChart></ResponsiveContainer></div><table className="sr-only"><caption>Applications over time</caption><thead><tr><th>From</th><th>Applications</th></tr></thead><tbody>{d.trend.map((t) => <tr key={t.from}><td>{t.from}</td><td>{t.applications}</td></tr>)}</tbody></table></> : <p className="text-slate-300">No applications in this period. <Link className="text-blue-300 underline" to="/app/jobs">Search jobs</Link></p>}</Card>
            <Card><h2 className="mb-4 font-semibold text-white">Status</h2>{d.by_status.length ? <ul className="space-y-3">{d.by_status.map((s) => <li key={s.status}><div className="mb-1 flex justify-between text-sm text-slate-100"><span className="capitalize">{s.status}</span><span>{s.count}</span></div><div className="h-2 rounded-full bg-slate-700" aria-hidden><div className="h-2 rounded-full bg-blue-400" style={{ width: `${(100 * s.count) / d.applications}%` }} /></div></li>)}</ul> : <p className="text-slate-300">Nothing to show yet.</p>}</Card>
            <Card><h2 className="mb-4 font-semibold text-white">Resume scores</h2>{d.scores.length ? <ul className="space-y-3">{d.scores.map((s, i) => <li key={i}><div className="mb-1 flex justify-between gap-3 text-sm text-slate-100"><span className="truncate">{s.title}</span><span>{s.score}/100</span></div><Bar value={s.score} label={s.title} /></li>)}</ul> : <p className="text-slate-300">No scored resumes.</p>}</Card>
            <Card><h2 className="mb-4 font-semibold text-white">Skills in your resumes</h2>{d.skills.length ? <ul className="flex flex-wrap gap-2">{d.skills.map((s) => <li key={s.name}><Badge>{s.name} · {s.resumes}</Badge></li>)}</ul> : <p className="text-slate-300">No skills found yet.</p>}</Card>
          </div>
          <Card><h2 className="mb-4 font-semibold text-white">Recent activity</h2>{d.activity.length ? <ul className="divide-y divide-white/10">{d.activity.map((a, i) => <li key={i} className="flex flex-wrap items-center gap-3 py-2 text-sm"><Badge>{a.type}</Badge><span className="min-w-0 flex-1 truncate text-white">{a.title}</span><span className="text-slate-300">{a.status.replace('_', ' ')} · {dateTime(a.at)}</span></li>)}</ul> : <p className="text-slate-300">No activity yet.</p>}</Card>
        </div>
      )}</Query>
    </Page>
  );
};
export default Analytics;
