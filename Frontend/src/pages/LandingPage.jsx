import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Check, FileSearch, FileText, ListChecks, Search, Target, Zap } from 'lucide-react';
import { billing } from '../services/api';
import PublicLayout from '../components/PublicLayout';
import { Badge, Button, Card } from '../components/ui';

const FEATURES = [
  [FileSearch, 'Read any resume', 'Upload a PDF or DOCX. Every field we are unsure about is highlighted, so you can check it next to the original.'],
  [FileText, 'Edit and export', 'Edit every section and download an ATS-safe PDF. The preview is the PDF, so there are no surprises.'],
  [ListChecks, 'A score that explains itself', 'A fixed rubric with points and reasons. No mystery number, no keyword tricks.'],
  [Target, 'Match a job', 'Paste a job description and see which skills match, which are missing, and how to order what you already have.'],
  [Search, 'Real job listings', 'Openings read from public company job boards every few hours, with the reason each one fits you.'],
  [Zap, 'Interview practice', 'Questions picked for your role and skills, a timer, and a checklist to review your own answers.'],
];

const LandingPage = () => {
  useEffect(() => { document.title = 'GROBS.AI · Resume, jobs and interview practice'; }, []);
  const plans = useQuery({ queryKey: ['plans'], queryFn: billing.plans });
  return (
    <PublicLayout>
      <section className="mx-auto max-w-4xl px-4 py-20 text-center sm:py-28">
        <h1 className="text-4xl font-black tracking-tight text-white sm:text-6xl">Your resume, jobs and interviews in one place</h1>
        <p className="mx-auto mt-6 max-w-2xl text-lg text-slate-200">Upload your resume, fix what the parser was unsure about, see how it matches real jobs, and practise the interview.</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3"><Button to="/register" className="px-7 py-3 text-base">Start for free</Button><Button to="/login" variant="secondary" className="px-7 py-3 text-base">Log in</Button></div>
      </section>
      <section id="features" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-12">
        <h2 className="mb-8 text-center text-3xl font-bold text-white">What you can do</h2>
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(([Icon, title, text]) => <Card key={title} as="article"><Icon size={26} className="mb-4 text-blue-300" aria-hidden /><h3 className="font-semibold text-white">{title}</h3><p className="mt-2 text-sm text-slate-200">{text}</p></Card>)}
        </div>
      </section>
      {plans.data?.plans?.length > 0 && (
        <section id="pricing" className="mx-auto max-w-4xl scroll-mt-20 px-4 py-12">
          <h2 className="mb-8 text-center text-3xl font-bold text-white">Plans</h2>
          <div className="grid gap-5 sm:grid-cols-2">
            {plans.data.plans.map((p) => (
              <Card key={p.id} as="article">
                <div className="flex items-center justify-between"><h3 className="text-lg font-semibold text-white">{p.name}</h3>{p.price > 0 && !p.purchasable && <Badge>Not on sale yet</Badge>}</div>
                <p className="mt-2 text-3xl font-bold text-white">{p.price ? `$${p.price}` : 'Free'}{p.price > 0 && <span className="text-base font-normal text-slate-300"> / month</span>}</p>
                <ul className="mt-4 space-y-2 text-sm text-slate-200">{p.features.map((f) => <li key={f} className="flex gap-2"><Check size={16} className="mt-0.5 text-emerald-300" aria-hidden />{f}</li>)}</ul>
              </Card>
            ))}
          </div>
        </section>
      )}
    </PublicLayout>
  );
};
export default LandingPage;
