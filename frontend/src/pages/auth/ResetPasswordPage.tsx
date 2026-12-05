import { type FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { useAuth } from '../../contexts/AuthContext';
import { supabase } from '../../lib/supabase';
import { AuthLayout } from './AuthLayout';

export function ResetPasswordPage() {
  const { isConfigured } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase) return;
    setError(null);
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      const { error: updErr } = await supabase.auth.updateUser({ password });
      if (updErr) throw updErr;
      navigate('/login');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update password.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout title="Reset Password" subtitle="Choose a new password for your account.">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="new-pw" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
            New Password
          </label>
          <input
            id="new-pw"
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] focus:border-[#C9A45C]/60 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="confirm-pw" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
            Confirm Password
          </label>
          <input
            id="confirm-pw"
            type="password"
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] focus:border-[#C9A45C]/60 focus:outline-none"
          />
        </div>

        {error && (
          <p className="rounded-xl border border-[#E46D6D]/30 bg-[#E46D6D]/10 px-3 py-2 text-xs text-[#E46D6D]">
            {error}
          </p>
        )}

        <Button type="submit" className="w-full" isLoading={submitting} disabled={!isConfigured}>
          Update Password
        </Button>
      </form>
    </AuthLayout>
  );
}
