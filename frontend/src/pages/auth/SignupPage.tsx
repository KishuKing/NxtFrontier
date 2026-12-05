import { type FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { useAuth } from '../../contexts/AuthContext';
import { AuthLayout } from './AuthLayout';

export function SignupPage() {
  const { signUp, isConfigured } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [confirmationSent, setConfirmationSent] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setConfirmationSent(false);

    if (!fullName.trim()) {
      setError('Full name is required.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }

    setSubmitting(true);
    try {
      const result = await signUp(email.trim(), password, fullName.trim());
      if (result.needsEmailConfirmation) {
        setConfirmationSent(true);
      } else {
        navigate('/onboarding');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create account.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout title="Create Account" subtitle="Start turning your study material into mastery.">
      {confirmationSent ? (
        <div className="space-y-4">
          <p className="rounded-xl border border-[#56B98A]/30 bg-[#56B98A]/10 p-3.5 text-xs text-[#56B98A] leading-relaxed">
            Account created for <span className="font-semibold">{email}</span>. Please check your
            inbox and confirm your email address before signing in.
          </p>
          <Link to="/login" className="block">
            <Button className="w-full">Go to Sign In</Button>
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="signup-name" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
              Full Name
            </label>
            <input
              id="signup-name"
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Aarav Sharma"
              className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] placeholder:text-[#A5A6AD]/50 focus:border-[#C9A45C]/60 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="signup-email"
              className="block text-xs font-medium text-[#A5A6AD] mb-1.5"
            >
              Email Address
            </label>
            <input
              id="signup-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] placeholder:text-[#A5A6AD]/50 focus:border-[#C9A45C]/60 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="signup-password"
              className="block text-xs font-medium text-[#A5A6AD] mb-1.5"
            >
              Password
            </label>
            <input
              id="signup-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 6 characters"
              className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] placeholder:text-[#A5A6AD]/50 focus:border-[#C9A45C]/60 focus:outline-none"
            />
          </div>

          {error && (
            <p className="rounded-xl border border-[#E46D6D]/30 bg-[#E46D6D]/10 px-3 py-2 text-xs text-[#E46D6D]">
              {error}
            </p>
          )}

          <Button type="submit" className="w-full" isLoading={submitting} disabled={!isConfigured}>
            Create Account
          </Button>

          <p className="text-center text-xs text-[#A5A6AD]">
            Already registered?{' '}
            <Link to="/login" className="font-medium text-[#E5C985] hover:underline">
              Sign in
            </Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
