/* eslint-disable react-refresh/only-export-components */
import { cloneElement, useEffect, useId, useRef } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, Info, X } from 'lucide-react';
import { twMerge } from 'tailwind-merge';
import { errorText } from '../services/api';

export const cx = (...c) => twMerge(c.filter(Boolean).join(' '));

const VARIANTS = {
  primary: 'bg-blue-600 hover:bg-blue-500 text-white',
  secondary: 'bg-slate-800 hover:bg-slate-700 text-white border-white/10',
  ghost: 'text-slate-300 hover:text-white hover:bg-white/10',
  danger: 'bg-rose-700 hover:bg-rose-600 text-white',
};
export const buttonClass = (variant = 'primary', small) => cx(
  'inline-flex items-center justify-center gap-2 rounded-xl border border-transparent font-semibold transition-colors disabled:opacity-50 disabled:pointer-events-none',
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-400', small ? 'px-3 py-1.5 text-sm' : 'px-5 py-2.5 text-sm', VARIANTS[variant]);

export const Button = ({ variant, small, icon: Icon, loading, children, className, disabled, type = 'button', to, ...rest }) => {
  const body = <>{loading ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden /> : Icon && <Icon size={16} aria-hidden />}{children}</>;
  if (to) return <Link to={to} className={cx(buttonClass(variant, small), className)} {...rest}>{body}</Link>;
  return <button type={type} disabled={disabled || loading} aria-busy={loading || undefined} className={cx(buttonClass(variant, small), className)} {...rest}>{body}</button>;
};

export const Card = ({ as: As = 'section', className, ...rest }) => <As className={cx('card-glass p-5 sm:p-6', className)} {...rest} />;

export const Page = ({ title, subtitle, back, actions, children }) => {
  useEffect(() => { document.title = `${title} · GROBS.AI`; }, [title]);
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          {back && <Link to={back} aria-label="Back" className="mt-1 rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white"><ArrowLeft size={20} /></Link>}
          <div className="min-w-0">
            <h1 className="text-2xl font-bold break-words text-white sm:text-3xl">{title}</h1>
            {subtitle && <p className="mt-1 text-slate-300">{subtitle}</p>}
          </div>
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
};

export const Spinner = ({ label = 'Loading…' }) => (
  <div role="status" className="flex items-center justify-center gap-3 py-16 text-slate-300">
    <span className="h-8 w-8 animate-spin rounded-full border-2 border-blue-400 border-t-transparent" aria-hidden />{label}
  </div>
);

const TONES = { error: 'border-rose-500/40 bg-rose-500/10 text-rose-100', warning: 'border-amber-500/40 bg-amber-500/10 text-amber-100', info: 'border-blue-500/40 bg-blue-500/10 text-blue-100', success: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-100' };
export const Notice = ({ tone = 'info', children, action, className }) => (
  <div role={tone === 'error' ? 'alert' : 'status'} className={cx('flex flex-wrap items-center gap-3 rounded-xl border p-4 text-sm', TONES[tone], className)}>
    {tone === 'info' || tone === 'success' ? <Info size={18} aria-hidden className="shrink-0" /> : <AlertTriangle size={18} aria-hidden className="shrink-0" />}
    <div className="min-w-0 flex-1">{children}</div>{action}
  </div>
);
export const ErrorNotice = ({ error, retry, className }) => error ? (
  <Notice tone="error" className={className} action={retry && <Button small variant="secondary" onClick={() => retry()}>Try again</Button>}>{typeof error === 'string' ? error : errorText(error)}</Notice>
) : null;

/** Loading, error and data of a query in one place, so no page forgets a state. */
export const Query = ({ query, children, label }) => {
  if (query.isPending) return <Spinner label={label} />;
  if (query.isError) return <ErrorNotice error={query.error} retry={query.refetch} />;
  return children(query.data);
};

export const Empty = ({ icon: Icon, title, children, action }) => (
  <Card className="py-14 text-center">
    {Icon && <Icon size={40} className="mx-auto mb-4 text-slate-400" aria-hidden />}
    <h2 className="text-lg font-semibold text-white">{title}</h2>
    <p className="mx-auto mt-2 max-w-md text-slate-300">{children}</p>
    {action && <div className="mt-6 flex flex-wrap justify-center gap-3">{action}</div>}
  </Card>
);

export const inputClass = 'w-full rounded-xl border border-white/15 bg-slate-900/70 px-3 py-2 text-sm text-white placeholder:text-slate-400 focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-500/40 aria-[invalid=true]:border-rose-400';
/** Label, control, hint and error wired together for screen readers. */
export const Field = ({ label, hint, error, className, children, hideLabel }) => {
  const id = useId();
  const described = [hint && `${id}-h`, error && `${id}-e`].filter(Boolean).join(' ') || undefined;
  return (
    <div className={className}>
      <label htmlFor={id} className={hideLabel ? 'sr-only' : 'mb-1 block text-sm font-medium text-slate-200'}>{label}</label>
      {cloneElement(children, { id, 'aria-invalid': error ? true : undefined, 'aria-describedby': described, className: cx(inputClass, children.props.className) })}
      {hint && <p id={`${id}-h`} className="mt-1 text-xs text-slate-300">{hint}</p>}
      {error && <p id={`${id}-e`} role="alert" className="mt-1 text-xs text-rose-300">{error}</p>}
    </div>
  );
};

const BADGES = { grey: 'bg-slate-700/60 text-slate-100', green: 'bg-emerald-500/20 text-emerald-200', red: 'bg-rose-500/20 text-rose-200', amber: 'bg-amber-500/20 text-amber-200', blue: 'bg-blue-500/20 text-blue-200' };
export const Badge = ({ tone = 'grey', className, ...rest }) => <span className={cx('inline-flex items-center gap-1 rounded-lg px-2 py-0.5 text-xs font-medium', BADGES[tone], className)} {...rest} />;

export const scoreTone = (n) => (n >= 75 ? 'green' : n >= 50 ? 'amber' : 'red');
export const Bar = ({ value, max = 100, label }) => (
  <div role="progressbar" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={max} className="h-2 overflow-hidden rounded-full bg-slate-700">
    <div className={cx('h-full rounded-full', { green: 'bg-emerald-400', amber: 'bg-amber-400', red: 'bg-rose-400' }[scoreTone((100 * value) / (max || 1))])} style={{ width: `${Math.min(100, (100 * value) / (max || 1))}%` }} />
  </div>
);

export const Modal = ({ title, onClose, children, wide }) => {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={ref} onCancel={(e) => { e.preventDefault(); onClose(); }} aria-label={title}
      className={cx('m-auto max-h-[90vh] w-[calc(100%-2rem)] overflow-y-auto rounded-2xl border border-white/15 bg-slate-900 p-6 text-slate-100 backdrop:bg-black/70', wide ? 'max-w-3xl' : 'max-w-lg')}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 className="text-lg font-semibold text-white">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Close" className="rounded-lg p-1 text-slate-300 hover:bg-white/10 hover:text-white"><X size={20} /></button>
      </div>
      {children}
    </dialog>
  );
};

export const Confirm = ({ title, children, action = 'Delete', onConfirm, onClose, loading, error }) => (
  <Modal title={title} onClose={onClose}>
    <div className="text-slate-200">{children}</div>
    <ErrorNotice error={error} className="mt-4" />
    <div className="mt-6 flex justify-end gap-2">
      <Button variant="secondary" onClick={onClose}>Cancel</Button>
      <Button variant="danger" loading={loading} onClick={onConfirm}>{action}</Button>
    </div>
  </Modal>
);

export const Tabs = ({ tabs, value, onChange, label }) => (
  <div role="tablist" aria-label={label} className="flex gap-1 overflow-x-auto border-b border-white/10">
    {tabs.map(([key, text]) => (
      <button key={key} type="button" role="tab" aria-selected={value === key} onClick={() => onChange(key)}
        className={cx('border-b-2 px-4 py-2.5 text-sm font-medium whitespace-nowrap', value === key ? 'border-blue-400 text-white' : 'border-transparent text-slate-300 hover:text-white')}>{text}</button>
    ))}
  </div>
);

export const date = (v) => (v ? new Date(v).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '');
export const dateTime = (v) => (v ? new Date(v).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '');
/** Only web addresses become links. */
export const safeHref = (u) => (!u ? undefined : /^https?:\/\//i.test(u) ? u : /^[\w-]+:/.test(u) ? undefined : `https://${u}`);
export const saveBlob = (blob, name) => {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
