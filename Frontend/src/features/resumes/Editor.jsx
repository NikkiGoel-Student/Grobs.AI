import { useState } from 'react';
import { useFieldArray, useFormContext, useWatch } from 'react-hook-form';
import { ArrowDown, ArrowUp, ChevronsUpDown, Plus, Scissors, Trash2 } from 'lucide-react';
import { Badge, Button, Card, cx, Field } from '../../components/ui';
import { BLANK, LOW } from './schema';

const at = (o, path) => path.split('.').reduce((x, k) => x?.[k], o);

/** One input bound to the document. Low-confidence fields are highlighted until the user edits or confirms them. */
const F = ({ name, label, hint, area, className, ...rest }) => {
  const { register, formState: { errors }, control, setValue, getValues } = useFormContext();
  const confidence = useWatch({ control, name: 'confidence' }) ?? {};
  const unsure = confidence[name] !== undefined && confidence[name] < LOW;
  const settle = () => {
    if (!unsure) return;
    const left = { ...getValues('confidence') };
    delete left[name];
    setValue('confidence', left);
  };
  const props = { ...register(name, { onChange: settle }), ...rest, className: unsure ? 'border-amber-400 bg-amber-500/10' : undefined };
  return (
    <div className={className} data-unsure={unsure || undefined}>
      <Field label={label} hint={unsure ? undefined : hint} error={at(errors, name)?.message}>{area ? <textarea rows={area} {...props} /> : <input {...props} />}</Field>
      {unsure && <p className="mt-1 flex items-center gap-2 text-xs text-amber-200">Please check{!getValues(name) && ' (not found)'}<button type="button" className="underline" onClick={settle}>It is correct</button></p>}
    </div>
  );
};

const IconButton = ({ icon: Icon, label, ...rest }) => <button type="button" aria-label={label} title={label} className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white disabled:opacity-30" {...rest}><Icon size={16} /></button>;

const Bullets = ({ name, label = 'Bullets' }) => {
  const { control, setValue, register } = useFormContext();
  const list = useWatch({ control, name }) ?? [];
  const set = (next) => setValue(name, next, { shouldDirty: true });
  const move = (i, d) => { const n = [...list]; [n[i], n[i + d]] = [n[i + d], n[i]]; set(n); };
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm font-medium text-slate-200">{label}</legend>
      {list.map((_, i) => (
        <div key={i} className="flex items-start gap-1">
          <div className="flex-1"><Field label={`${label} ${i + 1}`} hideLabel><textarea rows={2} {...register(`${name}.${i}`)} /></Field></div>
          <div className="flex shrink-0 flex-col"><span className="flex"><IconButton icon={ArrowUp} label={`Move ${label} ${i + 1} up`} disabled={!i} onClick={() => move(i, -1)} /><IconButton icon={ArrowDown} label={`Move ${label} ${i + 1} down`} disabled={i === list.length - 1} onClick={() => move(i, 1)} /></span>
            <span className="flex">{i > 0 && <IconButton icon={ChevronsUpDown} label={`Join ${label} ${i + 1} with the one above`} onClick={() => set([...list.slice(0, i - 1), `${list[i - 1]} ${list[i]}`, ...list.slice(i + 1)])} />}<IconButton icon={Trash2} label={`Remove ${label} ${i + 1}`} onClick={() => set(list.filter((__, j) => j !== i))} /></span></div>
        </div>
      ))}
      <Button small variant="ghost" icon={Plus} onClick={() => set([...list, ''])}>Add line</Button>
    </fieldset>
  );
};

/** Keep confidence attached to the right entry when entries move. */
const shift = (confidence, section, map) => {
  const out = {};
  for (const [path, v] of Object.entries(confidence ?? {})) {
    const m = path.match(new RegExp(`^${section}\\.(\\d+)\\.(.+)$`));
    if (!m) out[path] = v;
    else if (map(Number(m[1])) !== null) out[`${section}.${map(Number(m[1]))}.${m[2]}`] = v;
  }
  return out;
};

// Where an entry can be moved when the parser put it into the wrong section
const toLines = (x) => [[x.position, x.company, x.degree, x.field, x.institution, x.name, x.description, x.title, x.technologies].filter(Boolean).join(', '), ...(x.bullets ?? x.lines ?? [])].filter(Boolean);
const CONVERT = {
  work: (x) => ({ ...BLANK.work, position: x.name || x.degree || x.title || '', company: x.institution || '', start: x.start || '', end: x.end || '', bullets: x.bullets ?? x.lines ?? [] }),
  projects: (x) => ({ ...BLANK.projects, name: x.name || x.title || [x.position, x.company].filter(Boolean).join(', ') || x.degree || 'Untitled', start: x.start || '', end: x.end || '', bullets: x.bullets ?? x.lines ?? [] }),
  education: (x) => ({ ...BLANK.education, institution: x.company || x.institution || x.name || x.title || '', degree: x.position || '', start: x.start || '', end: x.end || '', bullets: x.bullets ?? x.lines ?? [] }),
  certificates: (x) => ({ ...BLANK.certificates, name: toLines(x)[0] || 'Untitled' }),
  awards: (x) => ({ ...BLANK.awards, title: toLines(x)[0] || 'Untitled' }),
  extra: (x) => ({ title: 'Other', lines: toLines(x) }),
};
const NAMES = { work: 'Experience', education: 'Education', projects: 'Projects', certificates: 'Certifications', awards: 'Awards', extra: 'Other' };

const Section = ({ name, title, one, render, label, compact, splittable }) => {
  const { control, getValues, setValue } = useFormContext();
  const { fields, append, remove, move, insert } = useFieldArray({ control, name, keyName: '_key' });
  const set = (map) => setValue('confidence', shift(getValues('confidence'), name, map));
  const drop = (i) => { remove(i); set((n) => (n === i ? null : n > i ? n - 1 : n)); };
  const swap = (a, b) => { move(a, b); set((n) => (n === a ? b : n === b ? a : n)); };
  const merge = (i) => {
    const [a, b] = [getValues(`${name}.${i - 1}`), getValues(`${name}.${i}`)];
    const joined = { ...a };
    for (const [k, v] of Object.entries(b)) if (!Array.isArray(v) && !joined[k]) joined[k] = v;
    for (const k of ['bullets', 'lines']) if (a[k]) joined[k] = [...a[k], ...(b[k] ?? [])];
    setValue(`${name}.${i - 1}`, joined, { shouldDirty: true });
    drop(i);
  };
  const split = (i) => {
    const a = getValues(`${name}.${i}`);
    const half = Math.ceil(a.bullets.length / 2);
    setValue(`${name}.${i}`, { ...a, bullets: a.bullets.slice(0, half) }, { shouldDirty: true });
    set((n) => (n > i ? n + 1 : n));
    insert(i + 1, { ...structuredClone(BLANK[name]), bullets: a.bullets.slice(half) });
  };
  const send = (i, target) => {
    setValue(target, [...(getValues(target) ?? []), CONVERT[target](getValues(`${name}.${i}`))], { shouldDirty: true });
    drop(i);
  };
  return (
    <Card>
      <h2 className="mb-4 text-lg font-semibold text-white">{title}</h2>
      <div className={compact ? 'grid gap-3 sm:grid-cols-2' : 'space-y-4'}>
        {fields.map((f, i) => (
          <div key={f._key} className={cx('rounded-xl border border-white/10', compact ? 'flex items-end gap-2 p-3' : 'space-y-3 p-4')}>
            {!compact && (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-200">{one} {i + 1}</h3>
                <div className="flex flex-wrap items-center">
                  {CONVERT[name] && (
                    <select aria-label={`Move ${one} ${i + 1} to another section`} value="" onChange={(e) => send(i, e.target.value)} className="rounded-lg border border-white/10 bg-slate-900 px-2 py-1 text-xs text-slate-200">
                      <option value="" disabled>Move to…</option>{Object.entries(NAMES).filter(([k]) => k !== name).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    </select>
                  )}
                  {splittable && <IconButton icon={Scissors} label={`Split ${one} ${i + 1} in two`} onClick={() => split(i)} />}
                  {i > 0 && <IconButton icon={ChevronsUpDown} label={`Merge ${one} ${i + 1} with the one above`} onClick={() => merge(i)} />}
                  <IconButton icon={ArrowUp} label={`Move ${one} ${i + 1} up`} disabled={!i} onClick={() => swap(i, i - 1)} />
                  <IconButton icon={ArrowDown} label={`Move ${one} ${i + 1} down`} disabled={i === fields.length - 1} onClick={() => swap(i, i + 1)} />
                  <IconButton icon={Trash2} label={`Remove ${one} ${i + 1}`} onClick={() => drop(i)} />
                </div>
              </div>
            )}
            {render(`${name}.${i}`)}
            {compact && <IconButton icon={Trash2} label={`Remove ${one} ${i + 1}`} onClick={() => drop(i)} />}
          </div>
        ))}
      </div>
      <Button small variant="secondary" icon={Plus} className="mt-4" onClick={() => append(structuredClone(BLANK[name]))}>{label || `Add ${one.toLowerCase()}`}</Button>
    </Card>
  );
};

const Dates = ({ name, current }) => {
  const { register, control } = useFormContext();
  const on = useWatch({ control, name: `${name}.current` });
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <F name={`${name}.start`} label="Start" placeholder="YYYY-MM" /><F name={`${name}.end`} label="End" placeholder="YYYY-MM" disabled={Boolean(current && on)} />
      {current && <label className="flex items-center gap-2 text-sm text-slate-200 sm:pt-6"><input type="checkbox" className="h-4 w-4 accent-blue-500" {...register(`${name}.current`)} />I work here now</label>}
    </div>
  );
};

const Skills = () => {
  const { control, setValue, getValues } = useFormContext();
  const skills = useWatch({ control, name: 'skills' }) ?? [];
  const [text, setText] = useState('');
  const [group, setGroup] = useState('');
  const groups = [...new Set(skills.map((s) => s.category))];
  const add = () => {
    const have = new Set(getValues('skills').map((s) => s.name.toLowerCase()));
    const fresh = [...new Set(text.split(/[,\n;]/).map((s) => s.trim().slice(0, 120)).filter(Boolean))].filter((s) => !have.has(s.toLowerCase()));
    setValue('skills', [...getValues('skills'), ...fresh.map((name) => ({ name, category: group.trim().slice(0, 80) }))], { shouldDirty: true });
    setText('');
  };
  return (
    <Card>
      <h2 className="mb-4 text-lg font-semibold text-white">Skills</h2>
      <div className="space-y-3">
        {groups.map((g) => (
          <div key={g}>{g && <h3 className="mb-1 text-sm text-slate-300">{g}</h3>}
            <ul className="flex flex-wrap gap-2">
              {skills.map((s, i) => s.category === g && (
                <Badge as="li" key={`${s.name}-${i}`} className="py-1 text-sm">{s.name}<button type="button" aria-label={`Remove skill ${s.name}`} className="ml-1 rounded px-1 hover:bg-white/20" onClick={() => setValue('skills', skills.filter((_, j) => j !== i), { shouldDirty: true })}>×</button></Badge>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="mt-4 grid items-end gap-3 sm:grid-cols-[2fr_1fr_auto]">
        <Field label="Add skills" hint="Separate with commas"><input value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } }} /></Field>
        <Field label="Group (optional)" hint={' '}><input value={group} list="skill-groups" onChange={(e) => setGroup(e.target.value)} /></Field>
        <datalist id="skill-groups">{groups.filter(Boolean).map((g) => <option key={g} value={g} />)}</datalist>
        <Button variant="secondary" icon={Plus} className="mb-5" disabled={!text.trim()} onClick={add}>Add</Button>
      </div>
    </Card>
  );
};

const Editor = () => (
  <div className="space-y-5">
    <Card>
      <h2 className="mb-4 text-lg font-semibold text-white">Contact and summary</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        <F name="basics.name" label="Full name" autoComplete="name" /><F name="basics.headline" label="Headline" placeholder="e.g. Data analyst" />
        <F name="basics.email" label="Email" type="email" /><F name="basics.phone" label="Phone" /><F name="basics.location" label="Location" placeholder="City, Country" className="sm:col-span-2" />
        <F name="basics.summary" label="Summary" area={4} className="sm:col-span-2" hint="Two or three lines: who you are and what you are looking for." />
      </div>
    </Card>
    <Links />
    <Section name="work" title="Experience" one="Job" splittable render={(n) => <><div className="grid gap-3 sm:grid-cols-3"><F name={`${n}.position`} label="Position" /><F name={`${n}.company`} label="Company" /><F name={`${n}.location`} label="Location" /><F name={`${n}.url`} label="Link" className="sm:col-span-3" /></div><Dates name={n} current /><Bullets name={`${n}.bullets`} label="Achievement" /></>} />
    <Section name="education" title="Education" one="Degree" render={(n) => <><div className="grid gap-3 sm:grid-cols-2"><F name={`${n}.institution`} label="School" /><F name={`${n}.degree`} label="Degree" /><F name={`${n}.field`} label="Field" /><F name={`${n}.location`} label="Location" /><F name={`${n}.score`} label="Grade" /></div><Dates name={n} /><Bullets name={`${n}.bullets`} label="Detail" /></>} />
    <Section name="projects" title="Projects" one="Project" splittable render={(n) => <><div className="grid gap-3 sm:grid-cols-2"><F name={`${n}.name`} label="Name" /><F name={`${n}.description`} label="Description" placeholder="Web application" /><F name={`${n}.status`} label="Status" placeholder="Completed" /><F name={`${n}.technologies`} label="Technologies" /><F name={`${n}.url`} label="Link" /></div><Dates name={n} /><Bullets name={`${n}.bullets`} label="Detail" /></>} />
    <Skills />
    <Section name="certificates" title="Certifications" one="Certification" render={(n) => <div className="grid gap-3 sm:grid-cols-3"><F name={`${n}.name`} label="Name" /><F name={`${n}.issuer`} label="Issuer" /><F name={`${n}.date`} label="Date" placeholder="YYYY-MM" /></div>} />
    <Section name="awards" title="Awards" one="Award" render={(n) => <div className="grid gap-3 sm:grid-cols-2"><F name={`${n}.title`} label="Title" /><F name={`${n}.date`} label="Date" placeholder="YYYY-MM" /></div>} />
    <Section name="languages" title="Languages" one="Language" compact render={(n) => <><F name={`${n}.name`} label="Language" className="flex-1" /><F name={`${n}.level`} label="Level" className="flex-1" /></>} />
    <Section name="extra" title="Other sections" one="Section" render={(n) => <><F name={`${n}.title`} label="Title" /><Bullets name={`${n}.lines`} label="Line" /></>} />
  </div>
);

const Links = () => {
  const { control } = useFormContext();
  const { fields, append, remove } = useFieldArray({ control, name: 'basics.links', keyName: '_key' });
  return (
    <Card>
      <h2 className="mb-4 text-lg font-semibold text-white">Links</h2>
      <div className="space-y-3">
        {fields.map((f, i) => <div key={f._key} className="flex items-end gap-2"><F name={`basics.links.${i}.label`} label="Label" className="w-32" /><F name={`basics.links.${i}.url`} label="Address" className="flex-1" /><IconButton icon={Trash2} label={`Remove link ${i + 1}`} onClick={() => remove(i)} /></div>)}
      </div>
      <Button small variant="secondary" icon={Plus} className="mt-4" onClick={() => append({ label: '', url: '' })}>Add link</Button>
    </Card>
  );
};
export default Editor;
