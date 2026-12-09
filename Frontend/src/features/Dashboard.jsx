import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { FileText } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { users } from '../services/api';
import { Badge, Button, Card, Empty, Page, Query, date, scoreTone } from '../components/ui';

const Stat = ({ label, value, to }) => <Link to={to} className="card-glass block p-5 hover:border-blue-400/50"><p className="text-sm text-slate-300">{label}</p><p className="mt-1 text-3xl font-bold text-white">{value ?? '—'}</p></Link>;

const Dashboard = () => {
  const { user } = useAuth();
  const q = useQuery({ queryKey: ['dashboard'], queryFn: users.dashboard });
  return (
    <Page title={user?.full_name ? `Hello, ${user.full_name.split(' ')[0]}` : 'Dashboard'}>
      <Query query={q}>{(d) => (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Stat label="Resumes" value={d.resumes} to="/app/resumes" /><Stat label="Average score" value={d.average_score} to="/app/resumes" /><Stat label="Applications" value={d.applications} to="/app/jobs/tracker" />
            <Stat label="Saved jobs" value={d.saved_jobs} to="/app/jobs/saved" /><Stat label="Practice sessions" value={d.practice_sessions} to="/app/interview" />
          </div>
          {!d.resumes ? <Empty icon={FileText} title="Start with your resume" action={<><Button to="/app/resumes/upload">Upload a resume</Button><Button variant="secondary" to="/app/resumes/new">Write a new one</Button></>}>Upload a PDF or DOCX. You will see a score, suggestions and matching jobs.</Empty> : (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card><h2 className="mb-4 text-lg font-semibold text-white">Recent resumes</h2>
                <ul className="divide-y divide-white/10">{d.latest_resumes.map((r) => <li key={r.id} className="flex items-center gap-3 py-3"><Link to={`/app/resumes/${r.id}`} className="min-w-0 flex-1 truncate text-white hover:underline">{r.title}</Link>{r.stage === 'failed' ? <Badge tone="red">Failed</Badge> : r.ats_score != null && <Badge tone={scoreTone(r.ats_score)}>{r.ats_score}/100</Badge>}<span className="text-sm text-slate-300">{date(r.updated_at)}</span></li>)}</ul></Card>
              <Card><h2 className="mb-4 text-lg font-semibold text-white">Recent applications</h2>
                {d.latest_applications.length ? <ul className="divide-y divide-white/10">{d.latest_applications.map((a) => <li key={a.id} className="flex items-center gap-3 py-3"><span className="min-w-0 flex-1 truncate text-white">{a.job_title} <span className="text-slate-300">at {a.company}</span></span><Badge>{a.status}</Badge></li>)}</ul> : <p className="text-slate-300">No applications yet. <Link to="/app/jobs/recommended" className="text-blue-300 underline">See jobs that fit your resume</Link></p>}</Card>
            </div>
          )}
        </div>
      )}</Query>
    </Page>
  );
};
export default Dashboard;
