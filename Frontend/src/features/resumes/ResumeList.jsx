import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, FileText, Plus, Search, Trash2, Upload } from 'lucide-react';
import { useMutation } from '@tanstack/react-query';
import { resumes } from '../../services/api';
import { Badge, Button, Card, Confirm, Empty, ErrorNotice, Field, Page, Query, date, saveBlob, scoreTone } from '../../components/ui';
import { isRunning, useResumeMutation, useResumes } from './hooks';

const ResumeList = () => {
  const list = useResumes();
  const [q, setQ] = useState('');
  const [picked, setPicked] = useState([]);
  const [asking, setAsking] = useState(null);
  const remove = useResumeMutation((ids) => (ids.length === 1 ? resumes.remove(ids[0]) : resumes.bulkRemove(ids)), () => { setAsking(null); setPicked([]); });
  const pdf = useMutation({ mutationFn: (r) => resumes.pdf(r.id).then((res) => saveBlob(res.data, `${(r.title || 'resume').replace(/\.(pdf|docx)$/i, '')}.pdf`)) });
  return (
    <Page title="My resumes" actions={<><Button variant="secondary" icon={Plus} to="/app/resumes/new">Write a new one</Button><Button icon={Upload} to="/app/resumes/upload">Upload</Button></>}>
      <Query query={list}>{(rows) => {
        if (!rows.length) return <Empty icon={FileText} title="No resumes yet" action={<><Button to="/app/resumes/upload">Upload a resume</Button><Button variant="secondary" to="/app/resumes/new">Write a new one</Button></>}>Upload a PDF or DOCX, or write one here.</Empty>;
        const shown = rows.filter((r) => `${r.title} ${r.target_role || ''}`.toLowerCase().includes(q.toLowerCase()));
        return (
          <>
            <div className="flex flex-wrap items-end gap-3">
              <div className="relative w-full max-w-sm"><Field label="Filter by title or role" hideLabel><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by title or role" className="pl-9" /></Field><Search size={16} aria-hidden className="pointer-events-none absolute top-2.5 left-3 text-slate-400" /></div>
              {picked.length > 0 && <Button variant="danger" icon={Trash2} onClick={() => setAsking(picked)}>Delete {picked.length} selected</Button>}
            </div>
            <ErrorNotice error={pdf.error} />
            {!shown.length && <p className="text-slate-300">No resume matches “{q}”.</p>}
            <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {shown.map((r) => (
                <Card as="li" key={r.id} className="flex flex-col gap-3">
                  <div className="flex items-start gap-3">
                    <input type="checkbox" aria-label={`Select ${r.title}`} checked={picked.includes(r.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, r.id] : picked.filter((x) => x !== r.id))} className="mt-1.5 h-4 w-4 accent-blue-500" />
                    <div className="min-w-0 flex-1">
                      <Link to={`/app/resumes/${r.id}`} className="block truncate font-semibold text-white hover:underline">{r.title}</Link>
                      <p className="truncate text-sm text-slate-300">{r.target_role || ' '}</p>
                    </div>
                    {isRunning(r) ? <Badge tone="blue">Processing</Badge> : r.stage === 'failed' ? <Badge tone="red">Failed</Badge> : r.ats_score != null && <Badge tone={scoreTone(r.ats_score)}>{r.ats_score}/100</Badge>}
                  </div>
                  {r.stage === 'failed' && <p className="text-sm text-rose-200">{r.stage_error}</p>}
                  {r.stage === 'completed' && !r.confirmed && <p className="text-sm"><Link className="text-amber-200 underline" to={`/app/resumes/${r.id}/review`}>Please check the extracted details</Link></p>}
                  <div className="mt-auto flex items-center justify-between border-t border-white/10 pt-3 text-sm text-slate-300">
                    <span>Updated {date(r.updated_at)}</span>
                    <span className="flex gap-1">
                      {r.stage === 'completed' && <button type="button" aria-label={`Download ${r.title} as PDF`} disabled={pdf.isPending} onClick={() => pdf.mutate(r)} className="rounded-lg p-2 hover:bg-white/10 hover:text-white"><Download size={16} /></button>}
                      <button type="button" aria-label={`Delete ${r.title}`} onClick={() => setAsking([r.id])} className="rounded-lg p-2 hover:bg-white/10 hover:text-rose-300"><Trash2 size={16} /></button>
                    </span>
                  </div>
                </Card>
              ))}
            </ul>
          </>
        );
      }}</Query>
      {asking && <Confirm title={`Delete ${asking.length === 1 ? 'this resume' : `${asking.length} resumes`}?`} loading={remove.isPending} error={remove.error} onClose={() => setAsking(null)} onConfirm={() => remove.mutate(asking)}>The file and all versions are deleted for good.</Confirm>}
    </Page>
  );
};
export default ResumeList;
