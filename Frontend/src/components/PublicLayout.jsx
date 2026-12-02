import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Menu, X } from 'lucide-react';
import { Button } from './ui';
import Logo from './Logo';

const LINKS = [['/#features', 'Features'], ['/#pricing', 'Pricing']];

const PublicLayout = ({ children }) => {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex min-h-screen flex-col">
      <header className="glass-dark sticky top-0 z-40">
        <nav aria-label="Site" className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo to="/" />
          <div className="hidden items-center gap-6 md:flex">
            {LINKS.map(([href, label]) => <a key={href} href={href} className="text-sm text-slate-200 hover:text-white">{label}</a>)}
            <Link to="/login" className="text-sm font-semibold text-white hover:text-blue-300">Log in</Link>
            <Button to="/register">Create account</Button>
          </div>
          <button type="button" className="text-white md:hidden" aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
        </nav>
        {open && (
          <div className="space-y-3 border-t border-white/10 p-4 md:hidden">
            {LINKS.map(([href, label]) => <a key={href} href={href} onClick={() => setOpen(false)} className="block text-slate-200">{label}</a>)}
            <Link to="/login" className="block font-semibold text-white">Log in</Link>
            <Button to="/register" className="w-full">Create account</Button>
          </div>
        )}
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t border-white/10 py-8 text-center text-sm text-slate-300">© {new Date().getFullYear()} GROBS.AI</footer>
    </div>
  );
};
export default PublicLayout;
