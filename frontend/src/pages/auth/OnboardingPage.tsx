import { type FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { useAuth } from '../../contexts/AuthContext';
import { supabase } from '../../lib/supabase';
import { AuthLayout } from './AuthLayout';

const EDUCATION_LEVELS = [
  'High School',
  'Undergraduate',
  'Postgraduate',
  'Competitive Exam Prep',
  'Self-Learner / Professional',
];

const INTEREST_OPTIONS = [
  'Computer Science',
  'Artificial Intelligence',
  'Mathematics',
  'Physics',
  'Biology & Medicine',
  'Economics & Finance',
  'History & Humanities',
];

export function OnboardingPage() {
  const { user, profile, refreshProfile, isConfigured } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState(profile?.full_name ?? '');
  const [educationLevel, setEducationLevel] = useState(
    profile?.education_level ?? 'Undergraduate',
  );
  const [interests, setInterests] = useState<string[]>(profile?.interests ?? ['Computer Science']);
  const [dailyGoal, setDailyGoal] = useState<number>(profile?.daily_goal_minutes ?? 30);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const toggleInterest = (item: string) => {
    setInterests((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item],
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase || !user) {
      setError('Please sign in first to save your onboarding preferences.');
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const { error: upsertErr } = await supabase.from('profiles').upsert({
        id: user.id,
        email: user.email,
        full_name: fullName.trim() || 'Learner',
        education_level: educationLevel,
        interests,
        daily_goal_minutes: dailyGoal,
        onboarding_completed: true,
      });
      if (upsertErr) throw upsertErr;
      await refreshProfile();
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save onboarding profile.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Personalize Your Learning"
      subtitle="Tell LearnSphere AI about your goals so it can tailor your study path."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="onb-name" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
            Full Name
          </label>
          <input
            id="onb-name"
            type="text"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Your full name"
            className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] focus:border-[#C9A45C]/60 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="onb-edu" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
            Education Level
          </label>
          <select
            id="onb-edu"
            value={educationLevel}
            onChange={(e) => setEducationLevel(e.target.value)}
            className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] focus:border-[#C9A45C]/60 focus:outline-none"
          >
            {EDUCATION_LEVELS.map((lvl) => (
              <option key={lvl} value={lvl}>
                {lvl}
              </option>
            ))}
          </select>
        </div>

        <div>
          <span className="block text-xs font-medium text-[#A5A6AD] mb-2">Learning Interests</span>
          <div className="flex flex-wrap gap-2">
            {INTEREST_OPTIONS.map((item) => {
              const selected = interests.includes(item);
              return (
                <button
                  key={item}
                  type="button"
                  onClick={() => toggleInterest(item)}
                  className={`rounded-full border px-3 py-1 text-xs transition-colors cursor-pointer ${
                    selected
                      ? 'border-[#C9A45C] bg-[#C9A45C]/15 text-[#E5C985]'
                      : 'border-white/10 bg-[#0B0C0F] text-[#A5A6AD] hover:text-[#F5F2EA]'
                  }`}
                >
                  {item}
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <label htmlFor="onb-goal" className="block text-xs font-medium text-[#A5A6AD] mb-1.5">
            Daily Learning Goal: <span className="text-[#E5C985] font-mono">{dailyGoal} min</span>
          </label>
          <input
            id="onb-goal"
            type="range"
            min={10}
            max={180}
            step={5}
            value={dailyGoal}
            onChange={(e) => setDailyGoal(Number(e.target.value))}
            className="w-full accent-[#C9A45C]"
          />
        </div>

        {error && (
          <p className="rounded-xl border border-[#E46D6D]/30 bg-[#E46D6D]/10 px-3 py-2 text-xs text-[#E46D6D]">
            {error}
          </p>
        )}

        <Button type="submit" className="w-full" isLoading={submitting} disabled={!isConfigured}>
          Save &amp; Enter Dashboard
        </Button>
      </form>
    </AuthLayout>
  );
}
