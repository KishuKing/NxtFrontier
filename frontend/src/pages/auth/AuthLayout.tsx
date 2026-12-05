import type { ReactNode } from 'react';
import { motion } from 'framer-motion';
import { AlertCircle, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export function AuthLayout({ title, subtitle, children }: AuthLayoutProps) {
  const { isConfigured } = useAuth();

  return (
    <div className="min-h-screen bg-[#0B0C0F] text-[#F5F2EA] ambient-spotlight flex flex-col justify-center px-4 py-12">
      <div className="mx-auto w-full max-w-md">
        <Link to="/" className="mb-8 flex items-center justify-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#C9A45C] to-[#E5C985] text-[#0B0C0F] shadow-[0_0_24px_rgba(201,164,92,0.35)]">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <span className="font-display text-2xl font-semibold tracking-wide text-[#F5F2EA]">
              LearnSphere
            </span>
            <span className="ml-1.5 text-xs font-semibold uppercase tracking-widest text-[#C9A45C]">
              AI
            </span>
          </div>
        </Link>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="glass-card rounded-2xl p-6 sm:p-8"
        >
          <h1 className="font-display text-3xl font-semibold text-[#F5F2EA]">{title}</h1>
          <p className="mt-1.5 text-sm text-[#A5A6AD]">{subtitle}</p>

          {!isConfigured && (
            <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-[#E5AD55]/40 bg-[#E5AD55]/10 p-3 text-xs text-[#E5AD55]">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                Supabase frontend keys are not configured yet. Add{' '}
                <code className="font-mono">VITE_SUPABASE_URL</code> and{' '}
                <code className="font-mono">VITE_SUPABASE_ANON_KEY</code> to{' '}
                <code className="font-mono">frontend/.env</code> to enable live authentication.
              </span>
            </div>
          )}

          <div className="mt-6">{children}</div>
        </motion.div>
      </div>
    </div>
  );
}
