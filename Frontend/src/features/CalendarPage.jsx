import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Plus } from 'lucide-react';
import { calendar } from '../services/api';
import { Badge, Button, Card, cx, ErrorNotice, Field, Modal, Page, Query, date as show } from '../components/ui';

const iso = (d) => d.toLocaleDateString('sv');       // local YYYY-MM-DD; toISOString would shift the day
const TYPES = { interview: 'Interview', networking: 'Networking', preparation: 'Preparation' };
const STATUS = { scheduled: 'Scheduled', completed: 'Completed', cancelled: 'Cancelled' };

const Form = ({ event, onClose }) => {
  const client = useQueryClient();
  const [v, setV] = useState({ title: event.title ?? '', date: event.date, time: event.time ?? '10:00', platform: event.platform ?? '', type: event.type ?? 'interview', status: event.status ?? 'scheduled', description: event.description ?? '' });
  const set = (k) => ({ value: v[k], onChange: (e) => setV({ ...v, [k]: e.target.value }) });
  const onSuccess = () => { client.invalidateQueries({ queryKey: ['calendar'] }); onClose(); };
  const save = useMutation({ mutationFn: () => (event.id ? calendar.update(event.id, v) : calendar.create(v)), onSuccess });
  const remove = useMutation({ mutationFn: () => calendar.remove(event.id), onSuccess });
  return (
    <Modal title={event.id ? 'Edit event' : 'New event'} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <ErrorNotice error={save.error || remove.error} />
        <Field label="Title"><input required maxLength={200} {...set('title')} /></Field>
        <div className="grid gap-3 sm:grid-cols-2"><Field label="Date"><input type="date" required {...set('date')} /></Field><Field label="Time"><input type="time" required {...set('time')} /></Field><Field label="Type"><select {...set('type')}>{Object.entries(TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field><Field label="Status"><select {...set('status')}>{Object.entries(STATUS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field></div>
        <Field label="Place or link"><input maxLength={300} {...set('platform')} /></Field><Field label="Notes"><textarea rows={3} {...set('description')} /></Field>
        <div className="flex justify-end gap-2">{event.id && <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()} className="mr-auto">Delete</Button>}<Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={save.isPending}>Save</Button></div>
      </form>
    </Modal>
  );
};

const CalendarPage = () => {
  const query = useQuery({ queryKey: ['calendar'], queryFn: calendar.list });
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const [editing, setEditing] = useState(null);
  const shift = (n) => setMonth(new Date(month.getFullYear(), month.getMonth() + n, 1));
  const start = new Date(month);
  start.setDate(1 - ((month.getDay() + 6) % 7));
  const days = Array.from({ length: 42 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
  const today = iso(new Date());
  return (
    <Page title="Calendar" subtitle="You get a notification on the day of an event." actions={<Button icon={Plus} onClick={() => setEditing({ date: today })}>New event</Button>}>
      <Query query={query}>{(events) => {
        const upcoming = events.filter((e) => e.date >= today && e.status === 'scheduled').sort((a, b) => `${a.date}${a.time}`.localeCompare(`${b.date}${b.time}`)).slice(0, 6);
        return (
          <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
            <Card className="p-3 sm:p-5">
              <div className="mb-4 flex items-center justify-between"><button type="button" aria-label="Previous month" onClick={() => shift(-1)} className="rounded-lg p-2 hover:bg-white/10"><ChevronLeft /></button><h2 aria-live="polite" className="text-lg font-semibold text-white">{month.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}</h2><button type="button" aria-label="Next month" onClick={() => shift(1)} className="rounded-lg p-2 hover:bg-white/10"><ChevronRight /></button></div>
              <div className="grid grid-cols-7 gap-1 text-center text-xs text-slate-300">{['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => <div key={d}>{d}</div>)}</div>
              <div className="mt-1 grid grid-cols-7 gap-1">{days.map((d) => {
                const key = iso(d);
                const own = events.filter((e) => e.date === key);
                return (
                  <div key={key} className={cx('min-h-16 rounded-lg border border-white/10 p-1 sm:min-h-24', d.getMonth() !== month.getMonth() && 'opacity-50', key === today && 'border-blue-400')}>
                    <button type="button" aria-label={`Add event on ${show(d)}`} onClick={() => setEditing({ date: key })} className="w-full rounded text-left text-xs text-slate-200 hover:bg-white/10">{d.getDate()}</button>
                    {own.map((e) => <button key={e.id} type="button" onClick={() => setEditing(e)} className={cx('mt-1 block w-full truncate rounded bg-blue-600/40 px-1 text-left text-xs text-white', e.status === 'cancelled' && 'line-through opacity-70', e.status === 'completed' && 'bg-emerald-600/40')}><span className="max-sm:sr-only">{e.time} {e.title}</span><span aria-hidden className="sm:hidden">•</span></button>)}
                  </div>
                );
              })}</div>
            </Card>
            <Card><h2 className="mb-3 font-semibold text-white">Coming up</h2>{upcoming.length ? <ul className="space-y-3">{upcoming.map((e) => <li key={e.id}><button type="button" onClick={() => setEditing(e)} className="text-left"><span className="font-medium text-white hover:underline">{e.title}</span> <Badge>{TYPES[e.type] ?? e.type}</Badge><span className="block text-sm text-slate-300">{show(`${e.date}T00:00`)} {e.time}{e.platform && ` · ${e.platform}`}</span></button></li>)}</ul> : <p className="text-sm text-slate-300">Nothing planned.</p>}</Card>
          </div>
        );
      }}</Query>
      {editing && <Form key={editing.id ?? editing.date} event={editing} onClose={() => setEditing(null)} />}
    </Page>
  );
};
export default CalendarPage;
