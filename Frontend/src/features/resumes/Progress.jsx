import { Check } from 'lucide-react';
import { resumes } from '../../services/api';
import { Button, Card, cx, ErrorNotice, Notice } from '../../components/ui';
import { useResumeMutation } from './hooks';

const STEPS = [['queued', 'Waiting'], ['extracting', 'Reading the file'], ['parsing', 'Finding sections'], ['embedding', 'Preparing job matching'], ['scoring', 'Scoring']];

/** Processing state of one resume. Ends on completed or failed; failed always offers a way on. */
const Progress = ({ resume }) => {
  const retry = useResumeMutation(() => resumes.retry(resume.id));
  if (resume.stage === 'failed') {
    return (
      <Card>
        <Notice tone="error">{resume.stage_error || 'Processing failed.'}</Notice>
        <ErrorNotice error={retry.error} className="mt-3" />
        <div className="mt-4 flex flex-wrap gap-2">
          {resume.has_file && <Button loading={retry.isPending} onClick={() => retry.mutate()}>Try again</Button>}
          <Button variant="secondary" to="/app/resumes/upload">Upload another file</Button>
          <Button variant="secondary" to="/app/resumes/new">Write it yourself</Button>
        </div>
      </Card>
    );
  }
  const at = STEPS.findIndex(([k]) => k === resume.stage);
  return (
    <Card aria-live="polite">
      <h2 className="mb-4 font-semibold text-white">Processing your resume</h2>
      <ol className="space-y-3">
        {STEPS.map(([key, label], i) => (
          <li key={key} aria-current={i === at ? 'step' : undefined} className={cx('flex items-center gap-3 text-sm', i <= at ? 'text-white' : 'text-slate-400')}>
            <span className="flex h-6 w-6 items-center justify-center rounded-full border border-white/20" aria-hidden>
              {i < at ? <Check size={14} className="text-emerald-300" /> : i === at ? <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-blue-400 border-t-transparent" /> : i + 1}
            </span>{label}
          </li>
        ))}
      </ol>
      <p className="mt-4 text-sm text-slate-300">This takes a few seconds. You can leave this page: we will notify you.</p>
    </Card>
  );
};
export default Progress;
