import { Suspense, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BarChart3, Bell, Bookmark, Calendar, ClipboardList, CreditCard, FileText, HelpCircle, LayoutDashboard, LogOut, Menu, MessageSquare, Search, Settings, Shield, Sparkles, Trash2, Upload, X, Zap } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ai, notifications } from '../services/api';
import { useLiveEvents } from '../services/events';
import ErrorBoundary from './ErrorBoundary';
import Logo from './Logo';
import VerifyBanner from './VerifyBanner';
import { cx, dateTime, ErrorNotice, Spinner } from './ui';

const NAV = [
  ['', [['/app/dashboard', 'Dashboard', LayoutDashboard]]],
  ['Resumes', [['/app/resumes', 'My resumes', FileText], ['/app/resumes/upload', 'Upload', Upload]]],
  ['Jobs', [['/app/jobs', 'Search', Search], ['/app/jobs/recommended', 'Recommended', Sparkles], ['/app/jobs/saved', 'Saved', Bookmark], ['/app/jobs/tracker', 'Applications', ClipboardList]]],
  ['Interview', [['/app/interview', 'Practice', Zap], ['/app/interview/questions', 'Question bank', HelpCircle]]],
  ['You', [['/app/calendar', 'Calendar', Calendar], ['/app/analytics', 'Analytics', BarChart3], ['/app/billing', 'Billing', CreditCard], ['/app/settings', 'Profile & settings', Settings]]],
];
const EXACT = ['/app/resumes', '/app/jobs', '/app/interview'];

const NavItems = ({ onNavigate }) => {
  const { user } = useAuth();
  // Career chat appears only when the AI provider is available (D-013)
  const aiStatus = useQuery({ queryKey: ['ai-status'], queryFn: ai.status, staleTime: 5 * 60e3 });
  const item = ([to, label, Icon]) => (
    <NavLink key={to} to={to} end={EXACT.includes(to)} onClick={onNavigate}
      className={({ isActive }) => cx('flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium', isActive ? 'bg-blue-600/25 text-blue-200' : 'text-slate-300 hover:bg-white/5 hover:text-white')}>
      <Icon size={18} aria-hidden />{label}
    </NavLink>
  );
  return (
    <nav aria-label="Main" className="flex-1 space-y-4 overflow-y-auto px-3 py-2">
      {NAV.map(([group, items]) => (
        <div key={group}>
          {group && <p className="px-3 pb-1 text-xs font-semibold tracking-wide text-slate-400 uppercase">{group}</p>}
          {items.map(item)}
          {group === 'Interview' && aiStatus.data?.status === 'ok' && item(['/app/chat', 'Career chat', MessageSquare])}
        </div>
      ))}
      {user?.is_admin && item(['/admin', 'Admin', Shield])}
    </nav>
  );
};

const Notifications = () => {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const client = useQueryClient();
  const list = useQuery({ queryKey: ['notifications'], queryFn: notifications.list });
  const refresh = { onSettled: () => client.invalidateQueries({ queryKey: ['notifications'] }) };
  const readAll = useMutation({ mutationFn: notifications.readAll, ...refresh });
  const remove = useMutation({ mutationFn: notifications.remove, ...refresh });
  const read = useMutation({ mutationFn: notifications.read, ...refresh });
  const unread = list.data?.filter((n) => !n.is_read).length ?? 0;
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (e.type === 'keydown' ? e.key === 'Escape' : !box.current?.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', close); };
  }, [open]);
  return (
    <div ref={box} className="relative">
      <button type="button" aria-expanded={open} aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'} onClick={() => setOpen(!open)} className="relative rounded-xl p-2 text-slate-300 hover:bg-white/10 hover:text-white">
        <Bell size={20} />
        {unread > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-5 rounded-full bg-rose-600 px-1 text-center text-xs font-bold text-white">{unread > 9 ? '9+' : unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[min(22rem,calc(100vw-2rem))] rounded-2xl border border-white/15 bg-slate-900 shadow-2xl">
          <div className="flex items-center justify-between border-b border-white/10 p-3">
            <h2 className="font-semibold text-white">Notifications</h2>
            {unread > 0 && <button type="button" className="text-sm text-blue-300 hover:underline" onClick={() => readAll.mutate()}>Mark all as read</button>}
          </div>
          <ErrorNotice error={list.error} className="m-3" />
          <ul className="max-h-96 overflow-y-auto">
            {list.data?.length === 0 && <li className="p-6 text-center text-sm text-slate-300">Nothing yet.</li>}
            {list.data?.map((n) => (
              <li key={n.id} className={cx('flex gap-2 border-b border-white/5 p-3', !n.is_read && 'bg-blue-500/10')}>
                <div className="min-w-0 flex-1 text-sm">
                  {n.action_url?.startsWith('/app/') ? <Link to={n.action_url} onClick={() => { setOpen(false); if (!n.is_read) read.mutate(n.id); }} className="font-medium text-white hover:underline">{n.title}</Link> : <p className="font-medium text-white">{n.title}</p>}
                  <p className="text-slate-300">{n.message}</p>
                  <p className="mt-1 text-xs text-slate-400">{dateTime(n.created_at)}</p>
                </div>
                <button type="button" aria-label={`Delete notification: ${n.title}`} onClick={() => remove.mutate(n.id)} className="self-start rounded p-1 text-slate-400 hover:text-rose-300"><Trash2 size={15} /></button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

const AppLayout = () => {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [menu, setMenu] = useState(false);
  const [q, setQ] = useState('');
  useLiveEvents(Boolean(user));
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  const account = (
    <div className="flex items-center gap-3 border-t border-white/10 p-4">
      <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-white">{user?.full_name || user?.email}</p><p className="truncate text-xs text-slate-400">{user?.email}</p></div>
      <button type="button" aria-label="Sign out" title="Sign out" onClick={async () => { await signOut(); navigate('/login'); }} className="rounded-lg p-2 text-slate-300 hover:bg-white/10 hover:text-white"><LogOut size={18} /></button>
    </div>
  );
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:rounded focus:bg-blue-600 focus:px-4 focus:py-2 focus:text-white">Skip to main content</a>
      <aside className="sidebar-glass fixed inset-y-0 left-0 z-40 hidden w-64 flex-col lg:flex"><div className="p-5"><Logo to="/app/dashboard" /></div><NavItems />{account}</aside>
      {menu && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button type="button" aria-label="Close menu" className="absolute inset-0 bg-black/60" onClick={() => setMenu(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col border-r border-white/10 bg-slate-900">
            <div className="flex items-center justify-between p-5"><Logo to="/app/dashboard" /><button type="button" aria-label="Close menu" onClick={() => setMenu(false)} className="text-slate-300"><X size={22} /></button></div>
            <NavItems onNavigate={() => setMenu(false)} />{account}
          </aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="glass-dark sticky top-0 z-30 flex h-16 items-center gap-3 px-4 sm:px-8">
          <button type="button" aria-label="Open menu" aria-expanded={menu} onClick={() => setMenu(true)} className="rounded-lg p-2 text-slate-200 hover:bg-white/10 lg:hidden"><Menu size={22} /></button>
          <form role="search" className="relative max-w-md flex-1" onSubmit={(e) => { e.preventDefault(); if (q.trim()) navigate(`/app/jobs?q=${encodeURIComponent(q.trim())}`); }}>
            <Search size={16} aria-hidden className="absolute top-1/2 left-3 -translate-y-1/2 text-slate-400" />
            <input aria-label="Search jobs" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search jobs…" className="h-10 w-full rounded-xl border border-white/10 bg-slate-900/60 pr-3 pl-9 text-sm text-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/40" />
          </form>
          <div className="ml-auto"><Notifications /></div>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto max-w-7xl p-4 pb-16 focus:outline-none sm:p-8">
          <VerifyBanner />
          <ErrorBoundary key={pathname}><Suspense fallback={<Spinner />}><Outlet /></Suspense></ErrorBoundary>
        </main>
      </div>
    </div>
  );
};

export default AppLayout;
