import { z } from 'zod';

// Same shape and limits as Backend/app/modules/resumes/schema.py (D-003).
const text = (n = 300) => z.string().trim().max(n, `At most ${n} characters`);
const date = z.string().trim().regex(/^(\d{4}(-(0[1-9]|1[0-2]))?)?$/, 'Use YYYY-MM or YYYY');
const url = text(500).refine((v) => !/^[^/]*:/.test(v) || /^https?:\/\//i.test(v), 'Use a web address');
const bullets = z.array(z.string().max(2000, 'At most 2000 characters'));
const order = (v) => !(v.start && v.end) || v.end >= v.start.slice(0, v.end.length);
const dated = (shape) => z.object({ start: date, end: date, ...shape }).refine(order, { path: ['end'], message: 'The end is before the start' });

export const schema = z.object({
  basics: z.object({
    name: text().min(1, 'Enter your name'), headline: text(), email: z.union([z.literal(''), z.email('Enter a valid email address')]), phone: text(60), location: text(),
    summary: text(5000), links: z.array(z.object({ label: text(), url })),
  }),
  work: z.array(dated({ position: text(), company: text(), location: text(), current: z.boolean(), url, bullets }).refine((v) => v.position || v.company, { path: ['position'], message: 'Enter a position or a company' })),
  education: z.array(dated({ institution: text(), degree: text(), field: text(), location: text(), score: text(100), bullets }).refine((v) => v.institution || v.degree, { path: ['institution'], message: 'Enter a school or a degree' })),
  projects: z.array(dated({ name: text().min(1, 'Enter a name'), description: text(), status: text(40), technologies: text(500), url, bullets })),
  skills: z.array(z.object({ name: text(120).min(1, 'Enter a skill'), category: text(80) })),
  certificates: z.array(z.object({ name: text().min(1, 'Enter a name'), issuer: text(), date })),
  awards: z.array(z.object({ title: text().min(1, 'Enter a title'), date })),
  languages: z.array(z.object({ name: text(80).min(1, 'Enter a language'), level: text(80) })),
  extra: z.array(z.object({ title: text(), lines: z.array(z.string().max(2000)) })),
  confidence: z.record(z.string(), z.number()).optional(),
});

export const EMPTY = {
  basics: { name: '', headline: '', email: '', phone: '', location: '', summary: '', links: [] },
  work: [], education: [], projects: [], skills: [], certificates: [], awards: [], languages: [], extra: [], confidence: {},
};
export const BLANK = {
  work: { position: '', company: '', location: '', start: '', end: '', current: false, url: '', bullets: [''] },
  education: { institution: '', degree: '', field: '', location: '', start: '', end: '', score: '', bullets: [] },
  projects: { name: '', description: '', status: '', technologies: '', url: '', start: '', end: '', bullets: [''] },
  skills: { name: '', category: '' }, certificates: { name: '', issuer: '', date: '' }, awards: { title: '', date: '' }, languages: { name: '', level: '' },
  extra: { title: '', lines: [''] },
};

/** Remove rows and bullets the user left blank. */
export const clean = (doc) => {
  const lines = (a) => a.map((x) => x.trim()).filter(Boolean);
  return {
    ...doc,
    basics: { ...doc.basics, links: doc.basics.links.filter((l) => l.url) },
    work: doc.work.map((x) => ({ ...x, end: x.current ? '' : x.end, bullets: lines(x.bullets) })),
    education: doc.education.map((x) => ({ ...x, bullets: lines(x.bullets) })),
    projects: doc.projects.map((x) => ({ ...x, bullets: lines(x.bullets) })),
    extra: doc.extra.map((x) => ({ ...x, lines: lines(x.lines) })).filter((x) => x.lines.length),
  };
};
export const LOW = 0.6;
