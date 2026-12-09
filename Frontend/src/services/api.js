import axios from 'axios';

// Empty string = same origin (production build behind the nginx /api proxy). Unset = local backend.
// 127.0.0.1, not localhost: on Windows localhost tries IPv6 first and adds seconds per connection.
export const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000';

const api = axios.create({ baseURL: API_URL });

export const session = {
  get token() { return localStorage.getItem('token'); },
  save({ access_token, refresh_token }) {
    localStorage.setItem('token', access_token);
    if (refresh_token) localStorage.setItem('refresh_token', refresh_token);
  },
  clear() { ['token', 'refresh_token', 'user'].forEach((k) => localStorage.removeItem(k)); },
};

api.interceptors.request.use((config) => {
  if (session.token) config.headers.Authorization = `Bearer ${session.token}`;
  return config;
});

// One refresh shared by all requests that hit a 401 together: refresh tokens are single-use.
let refreshing = null;
export const refreshSession = () => {
  const refresh_token = localStorage.getItem('refresh_token');
  if (!refresh_token) return Promise.reject(new Error('no session'));
  refreshing ??= axios.post(`${API_URL}/api/auth/refresh`, { refresh_token })
    .then((r) => session.save(r.data)).finally(() => { refreshing = null; });
  return refreshing;
};

api.interceptors.response.use((r) => r, async (error) => {
  const { config, response } = error;
  if (response?.status === 401 && config && !config._retry && !config.url.startsWith('/api/auth/token') && session.token) {
    config._retry = true;
    try {
      await refreshSession();
    } catch {
      session.clear();
      window.dispatchEvent(new Event('session-ended'));
      throw error;
    }
    return api(config);
  }
  throw error;
});

/** A message the user can act on, from any API or network error. */
export const errorText = (error, fallback = 'Something went wrong. Please try again.') => {
  if (!error) return '';
  const data = error.response?.data;
  if (!error.response) return error.request ? 'The server cannot be reached. Check your connection and try again.' : (error.message || fallback);
  const detail = data?.detail ?? data?.reason ?? data?.message;
  if (Array.isArray(detail)) return detail.map((d) => `${(d.loc || []).slice(1).join(' › ')}: ${d.msg}`.replace(/^: /, '').replace('Value error, ', '')).join('. ');
  if (detail && typeof detail === 'object') return detail.message || fallback;
  return detail || fallback;
};

const get = (url, params) => api.get(url, { params }).then((r) => r.data);
const post = (url, body) => api.post(url, body).then((r) => r.data);
const put = (url, body) => api.put(url, body).then((r) => r.data);
const del = (url) => api.delete(url).then((r) => r.data);

export const auth = {
  login: (email, password) => api.post('/api/auth/token', new URLSearchParams({ username: email, password })).then((r) => r.data),
  register: (body) => post('/api/auth/register', body),
  me: () => get('/api/auth/me'),
  logout: () => { const t = localStorage.getItem('refresh_token'); return t ? post('/api/auth/logout', { refresh_token: t }).catch(() => {}) : Promise.resolve(); },
  forgot: (email) => post('/api/auth/password-reset', { email }),
  reset: (token, new_password) => post('/api/auth/password-reset/confirm', { token, new_password }),
  verify: (token) => post('/api/auth/verify-email', { token }),
  resend: () => post('/api/auth/verify-email/resend'),
  changePassword: (old_password, new_password) => put('/api/auth/password', { old_password, new_password }),
  deleteAccount: (password) => post('/api/auth/delete-account', { password }),
};

export const users = {
  profile: () => get('/api/users/me'),
  saveProfile: (b) => put('/api/users/me', b),
  dashboard: () => get('/api/users/me/dashboard'),
  settings: () => get('/api/users/me/settings'),
  saveSettings: (b) => put('/api/users/me/settings', b),
  analytics: (time_range) => get('/api/analytics/user', { time_range }),
};

export const resumes = {
  list: () => get('/api/resumes'),
  get: (id) => get(`/api/resumes/${id}`),
  templates: () => get('/api/resumes/templates'),
  create: (b) => post('/api/resumes', b),
  update: (id, b) => put(`/api/resumes/${id}`, b),
  confirm: (id, b) => post(`/api/resumes/${id}/confirm`, b),
  remove: (id) => del(`/api/resumes/${id}`),
  bulkRemove: (ids) => post('/api/resumes/bulk-delete', { ids }),
  retry: (id) => post(`/api/resumes/${id}/retry`),
  upload: (file, target_role, onProgress) => {
    const form = new FormData();
    form.append('file', file);
    if (target_role) form.append('target_role', target_role);
    return api.post('/api/resumes/upload', form, { onUploadProgress: (e) => onProgress?.(e.total ? e.loaded / e.total : 0) }).then((r) => r.data);
  },
  html: (id, template) => api.get(`/api/resumes/${id}/render`, { params: { template }, responseType: 'text' }).then((r) => r.data),
  pdf: (id, template) => api.get(`/api/resumes/${id}/download.pdf`, { params: { template }, responseType: 'blob' })
    .catch(async (e) => { if (e.response?.data instanceof Blob) e.response.data = JSON.parse(await e.response.data.text()); throw e; }),
  file: (id) => api.get(`/api/resumes/${id}/file`, { responseType: 'blob' }).then((r) => r.data),
  versions: (id) => get(`/api/resumes/${id}/versions`),
  restore: (id, v) => post(`/api/resumes/${id}/versions/${v}/restore`),
  score: (id) => get(`/api/resumes/${id}/score`),
  suggestions: (id) => get(`/api/resumes/${id}/suggestions`),
  match: (id, b) => post(`/api/resumes/${id}/match`, b),
  tailor: (id, b) => post(`/api/resumes/${id}/tailor`, b),
  rewrite: (id, bullets) => post(`/api/resumes/${id}/rewrite`, { bullets }),
};

export const jobs = {
  search: (p) => get('/api/jobs/search', p),
  get: (id) => get(`/api/jobs/${id}`),
  recommended: (resume_id) => get('/api/jobs/recommendations', { resume_id, limit: 30 }),
  countries: () => get('/api/jobs/countries'),
  saved: () => get('/api/jobs/saved'),
  save: (id) => post(`/api/jobs/${id}/save`),
  unsave: (id) => del(`/api/jobs/${id}/save`),
};

export const applications = {
  list: () => get('/api/applications'),
  create: (b) => post('/api/applications', b),
  update: (id, b) => put(`/api/applications/${id}`, b),
  remove: (id) => del(`/api/applications/${id}`),
};

export const interview = {
  questions: (p) => get('/api/interview/questions', p),
  sessions: () => get('/api/interview/sessions'),
  create: (b) => post('/api/interview/sessions', b),
  get: (id) => get(`/api/interview/sessions/${id}`),
  answer: (id, q, b) => post(`/api/interview/sessions/${id}/questions/${q}/answers`, b),
  review: (id, a, b) => put(`/api/interview/sessions/${id}/answers/${a}/review`, b),
  aiFeedback: (id, a) => post(`/api/interview/sessions/${id}/answers/${a}/ai-feedback`),
  complete: (id) => post(`/api/interview/sessions/${id}/complete`),
  reopen: (id) => post(`/api/interview/sessions/${id}/reopen`),
  remove: (id) => del(`/api/interview/sessions/${id}`),
};

export const billing = {
  plans: () => get('/api/subscriptions/plans'),
  mine: () => get('/api/subscriptions/my'),
  checkout: (plan) => post('/api/subscriptions/checkout', { plan }),
  portal: () => post('/api/subscriptions/portal'),
};

export const notifications = {
  list: () => get('/api/notifications'),
  read: (id) => put(`/api/notifications/${id}/read`),
  readAll: () => put('/api/notifications/read-all'),
  remove: (id) => del(`/api/notifications/${id}`),
};

export const calendar = {
  list: () => get('/api/calendar/events'),
  create: (b) => post('/api/calendar/events', b),
  update: (id, b) => put(`/api/calendar/events/${id}`, b),
  remove: (id) => del(`/api/calendar/events/${id}`),
};

export const admin = {
  overview: () => get('/api/admin/overview'),
  health: () => get('/api/admin/health'),
  users: (p) => get('/api/admin/users', p),
  setActive: (id, action) => post(`/api/admin/users/${id}/${action}`),
  resumes: (p) => get('/api/admin/resumes', p),
  sources: () => get('/api/admin/job-sources'),
  ingest: () => post('/api/admin/job-sources/ingest'),
};

export const ai = { status: () => get('/api/ai/status') };
