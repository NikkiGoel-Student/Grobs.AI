import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useAuth } from '../context/AuthContext';
import { auth, session } from '../services/api';
import { Button, Card, ErrorNotice, Field, Notice, Spinner } from '../components/ui';
import Logo from '../components/Logo';

const password = z.string().min(8, 'Use at least 8 characters').refine((v) => new TextEncoder().encode(v).length <= 72, 'Use at most 72 characters').refine((v) => v.trim(), 'Password cannot be blank');
const email = z.email('Enter a valid email address');

const Shell = ({ title, subtitle, children, footer }) => {
  useEffect(() => { document.title = `${title} · GROBS.AI`; }, [title]);
  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-4">
      <div className="mb-6"><Logo to="/" /></div>
      <Card className="w-full max-w-md bg-slate-900/80 p-8">
        <h1 className="text-2xl font-bold text-white">{title}</h1>
        {subtitle && <p className="mt-1 text-slate-300">{subtitle}</p>}
        <div className="mt-6">{children}</div>
      </Card>
      {footer && <p className="mt-6 text-slate-200">{footer}</p>}
    </main>
  );
};
const A = (p) => <Link className="font-semibold text-blue-300 hover:underline" {...p} />;

export const LoginPage = () => {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(z.object({ email, password: z.string().min(1, 'Enter your password') })) });
  const login = useMutation({
    mutationFn: async (v) => signIn(await auth.login(v.email, v.password)),
    onSuccess: () => navigate(location.state?.from?.pathname?.startsWith('/') ? location.state.from.pathname + (location.state.from.search || '') : '/app/dashboard', { replace: true }),
  });
  return (
    <Shell title="Log in" footer={<>No account yet? <A to="/register">Create one</A></>}>
      <form noValidate onSubmit={handleSubmit((v) => login.mutate(v))} className="space-y-4">
        {location.state?.message && <Notice tone="success">{location.state.message}</Notice>}
        <ErrorNotice error={login.error} />
        <Field label="Email" error={errors.email?.message}><input type="email" autoComplete="email" {...register('email')} /></Field>
        <Field label="Password" error={errors.password?.message}><input type="password" autoComplete="current-password" {...register('password')} /></Field>
        <div className="text-right text-sm"><A to="/forgot-password">Forgot your password?</A></div>
        <Button type="submit" loading={login.isPending} className="w-full">Log in</Button>
      </form>
    </Shell>
  );
};

export const RegisterPage = () => {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(z.object({ full_name: z.string().trim().min(1, 'Enter your name').max(200), email, password })) });
  const create = useMutation({ mutationFn: async (v) => signIn(await auth.register(v)), onSuccess: () => navigate('/app/dashboard', { replace: true }) });
  return (
    <Shell title="Create your account" footer={<>Already registered? <A to="/login">Log in</A></>}>
      <form noValidate onSubmit={handleSubmit((v) => create.mutate(v))} className="space-y-4">
        <ErrorNotice error={create.error} />
        <Field label="Full name" error={errors.full_name?.message}><input autoComplete="name" {...register('full_name')} /></Field>
        <Field label="Email" error={errors.email?.message}><input type="email" autoComplete="email" {...register('email')} /></Field>
        <Field label="Password" hint="At least 8 characters" error={errors.password?.message}><input type="password" autoComplete="new-password" {...register('password')} /></Field>
        <Button type="submit" loading={create.isPending} className="w-full">Create account</Button>
      </form>
    </Shell>
  );
};

export const ForgotPasswordPage = () => {
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(z.object({ email })) });
  const send = useMutation({ mutationFn: (v) => auth.forgot(v.email) });
  return (
    <Shell title="Reset your password" footer={<A to="/login">Back to log in</A>}>
      {send.isSuccess ? <Notice tone="success">If an account with this email exists, we sent a link. It works once, for one hour. Check your spam folder too.</Notice> : (
        <form noValidate onSubmit={handleSubmit((v) => send.mutate(v))} className="space-y-4">
          <ErrorNotice error={send.error} />
          <Field label="Email" error={errors.email?.message}><input type="email" autoComplete="email" {...register('email')} /></Field>
          <Button type="submit" loading={send.isPending} className="w-full">Send reset link</Button>
        </form>
      )}
    </Shell>
  );
};

export const ResetPasswordPage = () => {
  const [params] = useSearchParams();
  const [token] = useState(params.get('token') || '');
  const navigate = useNavigate();
  const { end } = useAuth();
  // the token must not stay in the address bar or the browser history
  useEffect(() => { window.history.replaceState(null, '', '/reset-password'); }, []);
  const schema = z.object({ password, again: z.string() }).refine((v) => v.password === v.again, { path: ['again'], message: 'The passwords do not match' });
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(schema) });
  const reset = useMutation({ mutationFn: (v) => auth.reset(token, v.password), onSuccess: () => { if (session.token) end(); navigate('/login', { replace: true, state: { message: 'Your password was changed. Log in with the new one.' } }); } });
  if (!token) return <Shell title="Reset your password" footer={<A to="/forgot-password">Request a link</A>}><Notice tone="warning">This page needs the link from your email.</Notice></Shell>;
  return (
    <Shell title="Choose a new password" footer={<A to="/forgot-password">Request a new link</A>}>
      <form noValidate onSubmit={handleSubmit((v) => reset.mutate(v))} className="space-y-4">
        <ErrorNotice error={reset.error} />
        <Field label="New password" hint="At least 8 characters. All other devices will be signed out." error={errors.password?.message}><input type="password" autoComplete="new-password" {...register('password')} /></Field>
        <Field label="Repeat the new password" error={errors.again?.message}><input type="password" autoComplete="new-password" {...register('again')} /></Field>
        <Button type="submit" loading={reset.isPending} className="w-full">Change password</Button>
      </form>
    </Shell>
  );
};

export const VerifyEmailPage = () => {
  const [params] = useSearchParams();
  const { user, reload } = useAuth();
  const token = params.get('token') || '';
  const { mutate, ...verify } = useMutation({ mutationFn: auth.verify, onSuccess: () => { if (session.token) reload().catch(() => {}); } });
  useEffect(() => { if (token) mutate(token); }, [token, mutate]);
  return (
    <Shell title="Confirm your email" footer={<A to={user ? '/app/dashboard' : '/login'}>{user ? 'Go to the dashboard' : 'Go to log in'}</A>}>
      {!token ? <Notice tone="warning">This page needs the link from your email.</Notice> : verify.isSuccess ? <Notice tone="success">Thank you, your email address is confirmed.</Notice>
        : verify.isError ? <ErrorNotice error={verify.error} /> : <Spinner label="Checking the link…" />}
    </Shell>
  );
};
