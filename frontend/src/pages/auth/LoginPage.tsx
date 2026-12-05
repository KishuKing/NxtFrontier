import { type FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { useAuth } from '../../contexts/AuthContext';
import { AuthLayout } from './AuthLayout';

export function LoginPage() {
  const { signIn, isConfigured } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await signIn(email.trim(), password);
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout title="Welcome Back" subtitle="Sign in to continue your adaptive learning path.">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="login-email" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
            Email Address
          </label>
          <input
            id="login-email"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] placeholder:text-[#A5A6AD]/50 focus:border-[#C9A45C]/60 focus:outline-none"
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label htmlFor="login-password" className="block text-xs font-medium text-[#A5A6AD]">
              Password
            </label>
            <Link to="/forgot-password" className="text-xs text-[#C9A45C] hover:text-[#E5C985]">
              Forgot password?
            </Link>
          </div>
          <input
            id="login-password"
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] placeholder:text-[#A5A6AD]/50 focus:border-[#C9A45C]/60 focus:outline-none"
          />
        </div>

        {error && (
          <p className="rounded-xl border border-[#E46D6D]/30 bg-[#E46D6D]/10 px-3 py-2 text-xs text-[#E46D6D]">
            {error}
          </p>
        )}

        <Button type="submit" className="w-full" isLoading={submitting} disabled={!isConfigured}>
          Sign In
        </Button>

        <p className="text-center text-xs text-[#A5A6AD]">
          Don&apos;t have an account?{' '}
          <Link to="/signup" className="font-medium text-[#E5C985] hover:underline">
            Create one
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
