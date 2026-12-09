import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { FormProvider, useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery } from '@tanstack/react-query';
import { resumes } from '../../services/api';
import { Button, ErrorNotice, Notice, Page, Query, Spinner } from '../../components/ui';
import Editor from './Editor';
import Progress from './Progress';
import { isRunning, useResume, useResumeMutation } from './hooks';
import { EMPTY, LOW, clean, schema } from './schema';

const Original = ({ resume }) => {
  const pdf = /\.pdf$/i.test(resume.filename || '');
  const file = useQuery({ queryKey: ['file', resume.id], queryFn: () => resumes.file(resume.id).then((b) => URL.createObjectURL(b)), enabled: resume.has_file && pdf, staleTime: Infinity });
  const url = file.data;
  if (!pdf) return <Notice>Your DOCX file cannot be shown here. Open it next to this window to compare.</Notice>;
  if (file.isError) return <ErrorNotice error={file.error} retry={file.refetch} />;
  return url ? <iframe title="Your original file" src={`${url}#toolbar=0&navpanes=0`} className="h-full w-full rounded-xl border border-white/10 bg-white" /> : <Spinner />;
};

const Review = ({ resume }) => {
  const navigate = useNavigate();
  const [share, setShare] = useState(false);
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { ...EMPTY, ...resume.document }, mode: 'onBlur' });
  const confidence = useWatch({ control: form.control, name: 'confidence' }) ?? {};
  const left = Object.values(confidence).filter((v) => v < LOW).length;
  const { errors, submitCount } = form.formState;
  const confirm = useResumeMutation((v) => resumes.confirm(resume.id, { document: clean(v), share_consent: share }), () => navigate(`/app/resumes/${resume.id}`));
  const next = () => {
    const el = document.querySelector('[data-unsure] input, [data-unsure] textarea');
    el?.scrollIntoView({ block: 'center' });
    el?.focus({ preventScroll: true });
  };
  return (
    <Page title="Check the details" subtitle={left ? `${left} field${left > 1 ? 's need' : ' needs'} a look. They are highlighted.` : 'Nothing is uncertain. Compare with your file and confirm.'} back={`/app/resumes/${resume.id}`}
      actions={<>{left > 0 && <Button variant="secondary" onClick={next}>Next uncertain field</Button>}<Button loading={confirm.isPending} onClick={form.handleSubmit((v) => confirm.mutate(v))}>Confirm</Button></>}>
      <ErrorNotice error={confirm.error} />
      {submitCount > 0 && Object.keys(errors).length > 0 && <Notice tone="error">Some fields need attention. They are marked below.</Notice>}
      <div className="grid gap-6 xl:grid-cols-2">
        <div className="xl:sticky xl:top-20 xl:h-[calc(100vh-6rem)]"><div className="h-[60vh] xl:h-full"><Original resume={resume} /></div></div>
        <FormProvider {...form}>
          <form noValidate onSubmit={form.handleSubmit((v) => confirm.mutate(v))} className="min-w-0 space-y-5">
            <Editor />
            <label className="flex gap-3 text-sm text-slate-200"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-blue-500" checked={share} onChange={(e) => setShare(e.target.checked)} />
              <span>You may use my corrections to improve the resume reader. (Optional. Off by default.)</span></label>
            <Button type="submit" loading={confirm.isPending}>Confirm</Button>
          </form>
        </FormProvider>
      </div>
    </Page>
  );
};

const ResumeReview = () => {
  const { id } = useParams();
  const query = useResume(id);
  return <Query query={query}>{(r) => (isRunning(r) || !r.document ? <Page title={r.title} back="/app/resumes"><Progress resume={r} /></Page> : <Review key={r.id} resume={r} />)}</Query>;
};
export default ResumeReview;
