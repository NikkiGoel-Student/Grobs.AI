import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { resumes } from '../../services/api';

export const RUNNING = ['queued', 'extracting', 'parsing', 'embedding', 'scoring'];
export const isRunning = (r) => RUNNING.includes(r?.stage);
// Live events drive the screen; this slow poll only covers a dropped connection.
const poll = (r) => (isRunning(r) ? 4000 : false);

export const useResumes = () => useQuery({ queryKey: ['resumes'], queryFn: resumes.list, refetchInterval: (q) => (q.state.data?.some(isRunning) ? 4000 : false) });
export const useResume = (id) => useQuery({ queryKey: ['resumes', Number(id)], queryFn: () => resumes.get(id), refetchInterval: (q) => poll(q.state.data) });

/** Mutation that refreshes everything derived from resumes. */
export const useResumeMutation = (mutationFn, onSuccess) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: (data, vars) => {
      if (data?.id && data.document) client.setQueryData(['resumes', data.id], data);
      ['resumes', 'dashboard', 'recommended', 'analytics', 'billing'].forEach((k) => client.invalidateQueries({ queryKey: [k] }));
      onSuccess?.(data, vars);
    },
  });
};
