import { type FormEvent, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { useAuth } from '../../contexts/AuthContext';
import { supabase } from '../../lib/supabase';
import { AuthLayout } from './AuthLayout';

export function ForgotPasswordPage() {
  const { isConfigured } = useAuth();
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase) return;
    setError(null);
    setSubmitting(true);
    try {
      const { error: resetErr } = await supabase.auth.resetPasswordForEmail(email.trim(), {
        redirectTo: `${window.location.origin}/reset-password`,
      });
      if (resetErr) throw resetErr;
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to send reset link.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Forgot Password"
      subtitle="Enter your email to receive a password reset link."
    >
      {sent ? (
        <div className="space-y-4">
          <p className="rounded-xl border border-[#56B98A]/30 bg-[#56B98A]/10 p-3 text-xs text-[#56B98A]">
            Reset instructions sent to <span className="font-semibold">{email}</span>. Check your
            inbox.
          </p>
          <Link to="/login" className="block text-center text-xs text-[#E5C985] hover:underline">
            Back to Sign In
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="forgot-email" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
              Email Address
            </label>
            <input
              id="forgot-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] focus:border-[#C9A45C]/60 focus:outline-none"
            />
          </div>

          {error && (
            <p className="rounded-xl border border-[#E46D6D]/30 bg-[#E46D6D]/10 px-3 py-2 text-xs text-[#E46D6D]">
              {error}
            </p>
          )}

          <Button type="submit" className="w-full" isLoading={submitting} disabled={!isConfigured}>
            Send Reset Link
          </Button>
          <Link to="/login" className="block text-center text-xs text-[#A5A6AD] hover:text-[#F5F2EA]">
            Back to Sign In
          </Link>
        </form>
      )}
    </AuthLayout>
  );
}
