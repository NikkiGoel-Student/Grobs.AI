import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useAuth } from '../context/AuthContext';
import { auth, jobs, session, users } from '../services/api';
import { Button, Card, ErrorNotice, Field, Modal, Notice, Page, Query } from '../components/ui';

const FIELDS = [['full_name', 'Full name'], ['title', 'Job title'], ['phone', 'Phone'], ['location', 'Location'], ['linkedin_url', 'LinkedIn'], ['website', 'Website']];
const web = z.string().max(500).refine((v) => !/^[^/]*:/.test(v) || /^https?:\/\//i.test(v), 'Use a web address');

const Profile = ({ data }) => {
  const client = useQueryClient();
  const { reload } = useAuth();
  const schema = z.object({ full_name: z.string().max(200), title: z.string().max(200), phone: z.string().max(60), location: z.string().max(200), linkedin_url: web, website: web, experience_level: z.string(), bio: z.string().max(3000) });
  const { register, handleSubmit, formState: { errors, isDirty }, reset } = useForm({ resolver: zodResolver(schema), defaultValues: Object.fromEntries(Object.keys(schema.shape).map((k) => [k, data[k] ?? ''])) });
  const save = useMutation({ mutationFn: users.saveProfile, onSuccess: (d, v) => { reset(v); client.setQueryData(['profile'], d); reload(); } });
  return (
    <Card as="form" noValidate aria-label="Profile" onSubmit={handleSubmit((v) => save.mutate(v))} className="space-y-4">
      <h2 className="text-lg font-semibold text-white">Profile</h2><ErrorNotice error={save.error} />
      <div className="grid gap-4 sm:grid-cols-2"><Field label="Email" hint="The email identifies your account and cannot be changed here."><input value={data.email} disabled readOnly /></Field>{FIELDS.map(([k, l]) => <Field key={k} label={l} error={errors[k]?.message}><input {...register(k)} /></Field>)}
        <Field label="Experience level"><select {...register('experience_level')}><option value="">Not set</option><option value="entry">Entry</option><option value="mid">Mid</option><option value="senior">Senior</option><option value="lead">Lead</option></select></Field><Field label="About you" className="sm:col-span-2" error={errors.bio?.message}><textarea rows={4} {...register('bio')} /></Field></div>
      <div className="flex items-center gap-3"><Button type="submit" disabled={!isDirty} loading={save.isPending}>Save profile</Button>{save.isSuccess && !isDirty && <span role="status" className="text-sm text-emerald-200">Saved</span>}</div>
    </Card>
  );
};

const PREFS = [['email_notifications', 'Email me when a resume is ready'], ['job_alerts', 'Notify me about new jobs that match my resume']];

/** Checkbox that changes at once and goes back if saving fails. */
const Toggle = ({ name, label, value, save }) => {
  const [on, setOn] = useState(value);
  return (
    <label className="flex items-center gap-3 text-slate-100">
      <input type="checkbox" className="h-4 w-4 accent-blue-500" checked={on}
        onChange={(e) => { const next = e.target.checked; setOn(next); save.mutate({ [name]: next }, { onError: () => setOn(!next) }); }} />{label}
    </label>
  );
};

const Preferences = () => {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['settings'], queryFn: users.settings });
  const save = useMutation({ mutationFn: users.saveSettings, onSuccess: (d) => client.setQueryData(['settings'], d) });
  return (
    <Card className="space-y-3"><h2 className="text-lg font-semibold text-white">Notifications</h2><ErrorNotice error={save.error} />
      <Query query={query}>{(s) => PREFS.map(([k, l]) => <Toggle key={k} name={k} label={l} value={Boolean(s[k])} save={save} />)}</Query>
    </Card>
  );
};

const SOURCE = { resume: 'from your resume', settings: 'your choice', profile: 'from your profile' };

/** Where to look for jobs (Q7.3). Empty country = the one named in the latest resume. */
const JobPreferences = ({ s, save }) => {
  const countries = useQuery({ queryKey: ['countries'], queryFn: jobs.countries, staleTime: Infinity });
  const { register, handleSubmit, formState: { isDirty }, reset } = useForm({ defaultValues: { job_country: s.job_country, job_city: s.job_city, include_remote: s.include_remote } });
  const p = s.job_preferences || {};
  return (
    <Card as="form" aria-label="Job preferences" onSubmit={handleSubmit((v) => save.mutate(v, { onSuccess: (d) => reset({ job_country: d.job_country, job_city: d.job_city, include_remote: d.include_remote }) }))} className="space-y-4">
      <h2 className="text-lg font-semibold text-white">Job preferences</h2>
      <p className="text-sm text-slate-200">
        Recommendations show jobs in {p.country_name || 'any country'}{p.country && ` (${SOURCE[p.country_source] || p.country_source})`}{p.include_remote && p.country ? ' and remote jobs open to anyone' : ''}.
        {p.level && ` Level: ${p.level} (${SOURCE[p.level_source] || p.level_source}).`}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Country" hint="Leave on automatic to use the country named in your resume.">
          <select {...register('job_country')}><option value="">Automatic</option>{(countries.data || []).map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}</select>
        </Field>
        <Field label="Preferred city" hint="Jobs in this city are listed first."><input maxLength={100} {...register('job_city')} /></Field>
      </div>
      <label className="flex items-center gap-3 text-slate-100"><input type="checkbox" className="h-4 w-4 accent-blue-500" {...register('include_remote')} />Include remote jobs open to any country</label>
      <div className="flex items-center gap-3"><Button type="submit" disabled={!isDirty} loading={save.isPending}>Save job preferences</Button>{save.isSuccess && !isDirty && <span role="status" className="text-sm text-emerald-200">Saved</span>}</div>
    </Card>
  );
};

const JobSettings = () => {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['settings'], queryFn: users.settings });
  const save = useMutation({ mutationFn: users.saveSettings, onSuccess: (d) => { client.setQueryData(['settings'], d); client.invalidateQueries({ queryKey: ['recommended'] }); } });
  return <><ErrorNotice error={save.error} /><Query query={query}>{(s) => <JobPreferences s={s} save={save} />}</Query></>;
};

const Password = () => {
  const schema = z.object({ old: z.string().min(1, 'Enter your current password'), next: z.string().min(8, 'Use at least 8 characters').refine((v) => new TextEncoder().encode(v).length <= 72, 'Use at most 72 characters'), again: z.string() }).refine((v) => v.next === v.again, { path: ['again'], message: 'The passwords do not match' });
  const { register, handleSubmit, formState: { errors }, reset } = useForm({ resolver: zodResolver(schema) });
  const change = useMutation({ mutationFn: (v) => auth.changePassword(v.old, v.next), onSuccess: (t) => { session.save(t); reset(); } });
  return (
    <Card as="form" noValidate aria-label="Password" onSubmit={handleSubmit((v) => change.mutate(v))} className="space-y-4"><h2 className="text-lg font-semibold text-white">Password</h2><ErrorNotice error={change.error} />{change.isSuccess && <Notice tone="success">Password changed. All other devices were signed out.</Notice>}
      <Field label="Current password" error={errors.old?.message}><input type="password" autoComplete="current-password" {...register('old')} /></Field><Field label="New password" error={errors.next?.message}><input type="password" autoComplete="new-password" {...register('next')} /></Field><Field label="Repeat the new password" error={errors.again?.message}><input type="password" autoComplete="new-password" {...register('again')} /></Field><Button type="submit" loading={change.isPending}>Change password</Button></Card>
  );
};

const Danger = () => {
  const { end } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState('');
  const remove = useMutation({ mutationFn: () => auth.deleteAccount(password), // a full page load: nothing of the deleted account stays in memory, and no guard can redirect first
  onSuccess: () => { end(); window.location.replace('/'); } });
  return (
    <Card className="space-y-3 border-rose-500/30"><h2 className="text-lg font-semibold text-white">Delete account</h2><p className="text-slate-200">Deletes your resumes, files, applications, practice sessions and profile for good.</p><Button variant="danger" onClick={() => { setPassword(''); remove.reset(); setOpen(true); }}>Delete my account</Button>
      {open && <Modal title="Delete your account?" onClose={() => setOpen(false)}><form className="space-y-4" onSubmit={(e) => { e.preventDefault(); remove.mutate(); }}><p>This cannot be undone. Enter your password to confirm.</p><ErrorNotice error={remove.error} /><Field label="Password"><input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field><div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" variant="danger" loading={remove.isPending}>Delete everything</Button></div></form></Modal>}</Card>
  );
};

const SettingsPage = () => {
  const profile = useQuery({ queryKey: ['profile'], queryFn: users.profile });
  return <Page title="Profile & settings"><div className="space-y-6"><Query query={profile}>{(d) => <Profile data={d} />}</Query><JobSettings /><div className="grid gap-6 lg:grid-cols-2"><Preferences /><Password /></div><Danger /></div></Page>;
};
export default SettingsPage;
