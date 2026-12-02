import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { API_URL, refreshSession, session } from './api';

/** Read a server-sent event stream with the login header (EventSource cannot send one). */
export async function readStream(response, onEvent) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split('\n\n');
    buffer = blocks.pop();
    for (const block of blocks) {
      const name = block.match(/^event: (.*)$/m)?.[1] ?? 'message';
      const data = block.match(/^data: (.*)$/m)?.[1];
      if (data) onEvent(name, JSON.parse(data));
    }
  }
}

/** Live updates (D-010): resume progress and notifications update the query cache as they happen. */
export function useLiveEvents(enabled) {
  const client = useQueryClient();
  useEffect(() => {
    if (!enabled) return undefined;
    const controller = new AbortController();
    let delay = 1000;
    let timer;
    const connect = async () => {
      try {
        const res = await fetch(`${API_URL}/api/events`, { headers: { Authorization: `Bearer ${session.token}` }, signal: controller.signal });
        if (res.status === 401) await refreshSession();
        else if (res.ok) {
          delay = 1000;
          // anything that happened while disconnected is picked up here
          client.invalidateQueries({ queryKey: ['resumes'] });
          client.invalidateQueries({ queryKey: ['notifications'] });
          await readStream(res, (name, data) => {
            if (name === 'resume_stage') {
              const patch = (r) => (r ? { ...r, ...data } : r);
              client.setQueryData(['resumes', data.id], patch);
              client.setQueryData(['resumes'], (list) => list?.map((r) => (r.id === data.id ? patch(r) : r)));
              if (data.stage === 'completed' || data.stage === 'failed') client.invalidateQueries({ queryKey: ['resumes'] });
            } else if (name === 'notification') client.invalidateQueries({ queryKey: ['notifications'] });
          });
        }
      } catch {
        if (controller.signal.aborted) return;
      }
      delay = Math.min(delay * 2, 30000);
      if (!controller.signal.aborted) timer = setTimeout(connect, delay);
    };
    connect();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [enabled, client]);
}
