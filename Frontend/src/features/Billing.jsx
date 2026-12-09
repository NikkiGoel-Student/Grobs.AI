import { useSearchParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Check } from 'lucide-react';
import { billing } from '../services/api';
import { Badge, Button, Card, ErrorNotice, Notice, Page, Query, date } from '../components/ui';

const LABEL = { resumes: 'Resumes', job_matches: 'Job matches this month', tailored: 'Tailored versions this month' };

const Billing = () => {
  const [params] = useSearchParams();
  const back = params.get('checkout');
  const plans = useQuery({ queryKey: ['plans'], queryFn: billing.plans });
  // after checkout the plan changes when Stripe's webhook arrives, usually within seconds
  const mine = useQuery({ queryKey: ['billing'], queryFn: billing.mine, refetchInterval: (q) => (back === 'success' && q.state.data?.plan.code === 'free' && q.state.dataUpdateCount < 20 ? 3000 : false) });
  const go = { onSuccess: ({ url }) => window.location.assign(url) };
  const checkout = useMutation({ mutationFn: billing.checkout, ...go });
  const portal = useMutation({ mutationFn: billing.portal, ...go });
  return (
    <Page title="Billing">
      {back === 'cancelled' && <Notice>Checkout was cancelled. You were not charged.</Notice>}
      {back === 'success' && mine.data && (mine.data.plan.code !== 'free' ? <Notice tone="success">Payment confirmed. You are on the {mine.data.plan.name} plan.</Notice> : mine.dataUpdateCount < 20 ? <Notice>Waiting for the payment confirmation from Stripe…</Notice> : <Notice tone="warning">We have not received the confirmation yet. It can take a few minutes. Reload this page later.</Notice>)}
      <ErrorNotice error={checkout.error || portal.error} />
      <Query query={mine}>{(m) => (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-semibold text-white">Your plan: {m.plan.name}</h2>{m.subscription && <Badge tone={m.subscription.status === 'active' ? 'green' : 'amber'}>{m.subscription.status.replace('_', ' ')}</Badge>}{m.can_manage && <Button small variant="secondary" loading={portal.isPending} onClick={() => portal.mutate()}>Manage billing</Button>}</div>
          {m.subscription?.status === 'past_due' && <Notice tone="warning">Your last payment failed. Please update your card under Manage billing.</Notice>}
          {m.subscription?.renews_or_ends && <p className="text-slate-200">{m.subscription.cancel_at_period_end ? 'Ends' : 'Renews'} on {date(m.subscription.renews_or_ends)}.</p>}
          <dl className="grid gap-4 sm:grid-cols-3">{Object.entries(m.usage).map(([k, v]) => <div key={k}><dt className="text-sm text-slate-300">{LABEL[k]}</dt><dd className="text-xl font-semibold text-white">{v} <span className="text-sm font-normal text-slate-300">of {m.plan.limits[k] ?? 'unlimited'}</span></dd></div>)}</dl>
        </Card>
      )}</Query>
      <Query query={plans}>{(d) => (
        <>
          {!d.payments_available && <Notice>Payments are not set up yet, so paid plans cannot be bought at the moment. Nothing will be charged.</Notice>}
          {d.test_mode && <Notice tone="warning">Test mode: no real money is charged.</Notice>}
          <div className="grid gap-5 md:grid-cols-2">{d.plans.map((p) => (
            <Card key={p.id} as="article" className="flex flex-col"><h3 className="text-lg font-semibold text-white">{p.name}</h3><p className="text-slate-300">{p.description}</p><p className="mt-3 text-3xl font-bold text-white">{p.price ? `$${p.price}` : 'Free'}{p.price > 0 && <span className="text-base font-normal text-slate-300"> / month</span>}</p><ul className="my-4 space-y-2 text-sm text-slate-200">{p.features.map((f) => <li key={f} className="flex gap-2"><Check size={16} className="mt-0.5 text-emerald-300" aria-hidden />{f}</li>)}</ul>
              <div className="mt-auto">{mine.data?.plan.code === p.code ? <Badge tone="green">Current plan</Badge> : p.price > 0 && <Button disabled={!p.purchasable || Boolean(mine.data?.subscription)} loading={checkout.isPending} onClick={() => checkout.mutate(p.code)}>Subscribe</Button>}</div></Card>
          ))}</div>
        </>
      )}</Query>
    </Page>
  );
};
export default Billing;
