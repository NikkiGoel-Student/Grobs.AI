import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Upload } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { resumes } from '../../services/api';
import { Button, Card, cx, ErrorNotice, Field, Page } from '../../components/ui';
import { useResume, useResumeMutation } from './hooks';
import Progress from './Progress';

const MAX_MB = 10;

const Running = ({ id }) => {
  const navigate = useNavigate();
  const { data } = useResume(id);
  if (data?.stage === 'completed') {
    const low = Object.values(data.document?.confidence ?? {}).filter((v) => v < 0.6).length;
    return (
      <Card>
        <h2 className="text-lg font-semibold text-white">Your resume is ready</h2>
        <p className="mt-2 text-slate-200">{low ? `We were unsure about ${low} field${low > 1 ? 's' : ''}. Please check them next to your file.` : 'Every field was read clearly. Please take a quick look.'}</p>
        <div className="mt-5 flex flex-wrap gap-2"><Button onClick={() => navigate(`/app/resumes/${id}/review`)}>Check the details</Button><Button variant="secondary" to={`/app/resumes/${id}`}>Skip for now</Button></div>
      </Card>
    );
  }
  return data ? <Progress resume={data} /> : null;
};

const ResumeUpload = () => {
  const input = useRef(null);
  const client = useQueryClient();
  const [role, setRole] = useState('');
  const [sent, setSent] = useState(0);
  const [problem, setProblem] = useState('');
  const [over, setOver] = useState(false);
  const upload = useResumeMutation((file) => resumes.upload(file, role.trim(), setSent), (r) => client.invalidateQueries({ queryKey: ['resumes', r.id] }));

  const choose = (file) => {
    if (!file || upload.isPending) return;
    setProblem('');
    if (!/\.(pdf|docx)$/i.test(file.name)) setProblem('Please choose a PDF or DOCX file.');
    else if (file.size > MAX_MB * 1024 * 1024) setProblem(`This file is larger than ${MAX_MB} MB.`);
    else if (!file.size) setProblem('This file is empty.');
    else { setSent(0); upload.mutate(file); }
  };

  return (
    <Page title="Upload a resume" subtitle="PDF or DOCX, up to 10 MB" back="/app/resumes">
      <div className="mx-auto max-w-2xl space-y-5">
        {upload.data ? <Running id={upload.data.id} /> : (
          <>
            <Field label="Target role (optional)" hint="Used to pick jobs and interview questions."><input value={role} maxLength={200} onChange={(e) => setRole(e.target.value)} placeholder="e.g. Data analyst" /></Field>
            <Card onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); choose(e.dataTransfer.files[0]); }}
              className={cx('border-2 border-dashed py-14 text-center', over && 'border-blue-400 bg-blue-500/10')}>
              <Upload size={40} className="mx-auto mb-4 text-blue-300" aria-hidden />
              <p className="mb-4 text-slate-200">Drop your file here, or</p>
              <input ref={input} type="file" accept=".pdf,.docx" className="sr-only" aria-label="Resume file" tabIndex={-1} onChange={(e) => { choose(e.target.files[0]); e.target.value = ''; }} />
              <Button loading={upload.isPending} onClick={() => input.current.click()}>{upload.isPending ? `Uploading ${Math.round(sent * 100)}%` : 'Choose a file'}</Button>
              <p className="mt-4 text-sm text-slate-300">Your file is private. Only you can see it.</p>
            </Card>
            <ErrorNotice error={problem || upload.error} />
          </>
        )}
      </div>
    </Page>
  );
};
export default ResumeUpload;
