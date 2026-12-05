import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from 'react';
import type { AuthError, Session, User } from '@supabase/supabase-js';
import { isSupabaseConfigured, supabase } from '../lib/supabase';

export interface UserProfile {
  id: string;
  email: string | null;
  full_name: string;
  role: string;
  education_level: string | null;
  subjects: string[] | null;
  interests: string[] | null;
  xp: number;
  level: number;
  streak_days: number;
  daily_goal_minutes: number;
  today_minutes: number;
  onboarding_completed: boolean;
  avatar_url: string | null;
}

export interface SignUpResult {
  needsEmailConfirmation: boolean;
}

interface AuthContextValue {
  user: User | null;
  session: Session | null;
  profile: UserProfile | null;
  loading: boolean;
  isConfigured: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, fullName: string) => Promise<SignUpResult>;
  signOut: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function formatAuthError(err: AuthError | Error): string {
  const msg = err.message || 'Authentication failed.';
  const lower = msg.toLowerCase();
  const code = 'code' in err ? String((err as AuthError).code ?? '').toLowerCase() : '';

  if (lower.includes('email not confirmed') || code === 'email_not_confirmed') {
    return 'Your email address is not confirmed yet. Please check your inbox or disable Confirm Email in Supabase Auth settings for local development.';
  }
  if (
    lower.includes('rate limit') ||
    code === 'over_email_send_rate_limit' ||
    ('status' in err && (err as AuthError).status === 429)
  ) {
    return 'Supabase email rate limit exceeded. Please wait before trying again, or disable Confirm Email in Supabase Auth → Providers → Email for development.';
  }
  if (lower.includes('invalid login credentials') || code === 'invalid_credentials') {
    return 'Invalid email or password. Please check your credentials and try again.';
  }
  if (lower.includes('already registered') || lower.includes('already exists') || code === 'user_already_exists') {
    return 'An account with this email already exists. Please sign in instead.';
  }
  return msg;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(isSupabaseConfigured);

  const ensureProfile = useCallback(async (authUser: User, explicitFullName?: string) => {
    if (!supabase) return null;

    const { data: existing, error: readErr } = await supabase
      .from('profiles')
      .select('*')
      .eq('id', authUser.id)
      .maybeSingle();

    if (readErr) {
      throw new Error(`Could not read profile: ${readErr.message}`);
    }
    if (existing) {
      return existing as UserProfile;
    }

    const fallbackName =
      explicitFullName?.trim() ||
      (authUser.user_metadata?.full_name as string | undefined)?.trim() ||
      authUser.email?.split('@')[0] ||
      'Learner';

    const { data: created, error: insertErr } = await supabase
      .from('profiles')
      .upsert(
        {
          id: authUser.id,
          email: authUser.email ?? null,
          full_name: fallbackName,
          role: 'student',
          onboarding_completed: false,
        },
        { onConflict: 'id' },
      )
      .select('*')
      .single();

    if (insertErr) {
      throw new Error(`Could not create user profile: ${insertErr.message}`);
    }
    return created as UserProfile;
  }, []);

  const loadProfile = useCallback(
    async (authUser: User) => {
      try {
        const prof = await ensureProfile(authUser);
        setProfile(prof);
      } catch {
        setProfile(null);
      }
    },
    [ensureProfile],
  );

  const refreshProfile = useCallback(async () => {
    if (user) {
      await loadProfile(user);
    }
  }, [user, loadProfile]);

  useEffect(() => {
    if (!supabase) {
      setLoading(false);
      return;
    }

    let mounted = true;
    supabase.auth.getSession().then(({ data }) => {
      if (!mounted) return;
      setSession(data.session);
      setUser(data.session?.user ?? null);
      if (data.session?.user) {
        loadProfile(data.session.user).finally(() => {
          if (mounted) setLoading(false);
        });
      } else {
        setLoading(false);
      }
    });

    const { data: sub } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      setUser(nextSession?.user ?? null);
      if (nextSession?.user) {
        loadProfile(nextSession.user);
      } else {
        setProfile(null);
      }
    });

    return () => {
      mounted = false;
      sub.subscription.unsubscribe();
    };
  }, [loadProfile]);

  const signIn = async (email: string, password: string) => {
    if (!supabase) throw new Error('Supabase is not configured in frontend/.env');

    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) {
      throw new Error(formatAuthError(error));
    }
    if (!data.session || !data.user) {
      throw new Error('Authentication succeeded without an active session.');
    }

    setSession(data.session);
    setUser(data.user);
    const prof = await ensureProfile(data.user);
    setProfile(prof);
  };

  const signUp = async (
    email: string,
    password: string,
    fullName: string,
  ): Promise<SignUpResult> => {
    if (!supabase) throw new Error('Supabase is not configured in frontend/.env');

    const cleanName = fullName.trim();
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: { data: { full_name: cleanName } },
    });

    if (error) {
      throw new Error(formatAuthError(error));
    }
    if (!data.user) {
      throw new Error('Registration was not confirmed by Supabase.');
    }

    // Supabase returns an empty identities array when an email is already registered (with Confirm Email on)
    if (Array.isArray(data.user.identities) && data.user.identities.length === 0) {
      throw new Error('An account with this email already exists. Please sign in instead.');
    }

    // If Confirm Email is disabled, Supabase returns an active session immediately
    if (data.session) {
      setSession(data.session);
      setUser(data.user);
      const prof = await ensureProfile(data.user, cleanName);
      setProfile(prof);
      return { needsEmailConfirmation: false };
    }

    // Confirm Email is enabled: user must confirm email before session & RLS profile writes succeed
    return { needsEmailConfirmation: true };
  };

  const signOut = async () => {
    if (!supabase) return;
    const { error } = await supabase.auth.signOut();
    if (error) {
      throw new Error(formatAuthError(error));
    }
    setSession(null);
    setUser(null);
    setProfile(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        session,
        profile,
        loading,
        isConfigured: isSupabaseConfigured,
        signIn,
        signUp,
        signOut,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
