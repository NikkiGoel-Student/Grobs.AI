import { useEffect, useState } from 'react';
import { useBeforeUnload, useNavigate, useParams } from 'react-router-dom';
import { FormProvider, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { resumes } from '../../services/api';
import { Button, Card, ErrorNotice, Field, Notice, Page, Query } from '../../components/ui';
import Editor from './Editor';
import Progress from './Progress';
import { isRunning, useResume, useResumeMutation } from './hooks';
import { EMPTY, clean, schema } from './schema';

const Form = ({ resume, title, back }) => {
  const navigate = useNavigate();
  const [meta, setMeta] = useState({ title: resume?.title ?? '', target_role: resume?.target_role ?? '' });
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { ...EMPTY, ...resume?.document, confidence: resume?.document?.confidence ?? {} }, mode: 'onBlur' });
  const { isDirty, errors, submitCount } = form.formState;
  const [saved, setSaved] = useState(false);
  const save = useResumeMutation((doc) => (resume ? resumes.update(resume.id, { ...meta, document: doc }) : resumes.create({ title: meta.title || null, target_role: meta.target_role || null, document: doc })),
    (r) => { setSaved(true); navigate(`/app/resumes/${r.id}`); });
  useBeforeUnload((e) => { if (isDirty && !saved) e.preventDefault(); });
  const wrong = submitCount > 0 && Object.keys(errors).length > 0;
  useEffect(() => { if (wrong) document.querySelector('[aria-invalid="true"]')?.focus(); }, [wrong, submitCount]);
  return (
    <Page title={title} back={back} actions={<Button loading={save.isPending} onClick={form.handleSubmit((v) => save.mutate(clean(v)))}>Save</Button>}>
      <FormProvider {...form}>
        <form noValidate className="space-y-5" onSubmit={form.handleSubmit((v) => save.mutate(clean(v)))}>
          <ErrorNotice error={save.error} />
          {wrong && <Notice tone="error">Some fields need attention. They are marked below.</Notice>}
          <Card className="grid gap-4 sm:grid-cols-2">
            <Field label="Resume title" hint="Only you see this."><input value={meta.title} maxLength={200} onChange={(e) => setMeta({ ...meta, title: e.target.value })} /></Field>
            <Field label="Target role"><input value={meta.target_role} maxLength={200} onChange={(e) => setMeta({ ...meta, target_role: e.target.value })} /></Field>
          </Card>
          <Editor />
          <div className="sticky bottom-0 z-10 -mx-4 flex justify-end gap-2 bg-slate-950/90 px-4 py-3"><Button variant="secondary" to={back}>Cancel</Button><Button type="submit" loading={save.isPending}>Save</Button></div>
        </form>
      </FormProvider>
    </Page>
  );
};

export const ResumeNew = () => <Form title="New resume" back="/app/resumes" />;

const ResumeEdit = () => {
  const { id } = useParams();
  const query = useResume(id);
  return <Query query={query}>{(r) => (isRunning(r) || !r.document ? <Page title={r.title} back="/app/resumes"><Progress resume={r} /></Page> : <Form key={r.id} resume={r} title="Edit resume" back={`/app/resumes/${id}`} />)}</Query>;
};
export default ResumeEdit;
