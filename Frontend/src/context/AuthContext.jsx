/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { auth, session } from '../services/api';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const client = useQueryClient();
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(session.token));
  const [offline, setOffline] = useState(false);

  const end = useCallback(() => {
    session.clear();
    client.clear();          // nothing of this user may be shown to the next one
    setUser(null);
  }, [client]);

  const load = useCallback(() => auth.me().then((u) => { setUser(u); setOffline(false); return u; }), []);

  useEffect(() => {
    window.addEventListener('session-ended', end);
    if (session.token) {
      load().catch((e) => {
        if (e.response?.status === 401) end();
        else setOffline(true);       // an unreachable server is not a reason to log anyone out
      }).finally(() => setLoading(false));
    }
    return () => window.removeEventListener('session-ended', end);
  }, [end, load]);

  const value = useMemo(() => ({
    user, loading, offline,
    signIn: (tokens) => { client.clear(); session.save(tokens); return load(); },
    signOut: async () => { await auth.logout(); end(); },
    end,
    reload: load,
  }), [user, loading, offline, client, load, end]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => useContext(AuthContext);
