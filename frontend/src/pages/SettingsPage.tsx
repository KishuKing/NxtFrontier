import { type FormEvent, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { CheckCircle2, LogOut, Save } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { useAuth } from '../contexts/AuthContext';
import { staggerContainer, staggerItem } from '../lib/motion';
import { supabase } from '../lib/supabase';

export function SettingsPage() {
  const { user, profile, refreshProfile, signOut } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState(profile?.full_name ?? '');
  const [educationLevel, setEducationLevel] = useState(profile?.education_level ?? 'Undergraduate');
  const [dailyGoal, setDailyGoal] = useState<number>(profile?.daily_goal_minutes ?? 30);
  const [emailReminders, setEmailReminders] = useState(true);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (profile) {
      setFullName(profile.full_name ?? '');
      setEducationLevel(profile.education_level ?? 'Undergraduate');
      setDailyGoal(profile.daily_goal_minutes ?? 30);
    }
  }, [profile]);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase || !user) return;
    setSaving(true);
    setSavedMsg(null);
    try {
      const { error } = await supabase
        .from('profiles')
        .update({
          full_name: fullName.trim() || 'Learner',
          education_level: educationLevel,
          daily_goal_minutes: dailyGoal,
        })
        .eq('id', user.id);
      if (error) throw error;
      await refreshProfile();
      setSavedMsg('Profile preferences saved.');
    } catch (err) {
      setSavedMsg(err instanceof Error ? err.message : 'Unable to save settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleSignOut = async () => {
    await signOut();
    navigate('/login');
  };

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="mx-auto max-w-3xl space-y-6">
      <motion.div variants={staggerItem}>
        <Badge tone="gold">Preferences</Badge>
        <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
          Settings
        </h1>
        <p className="mt-1 text-sm text-[#A5A6AD]">
          Manage your learner profile, daily goals, notifications, and account.
        </p>
      </motion.div>

      <motion.div variants={staggerItem}>
        <Card goldGlow>
          <form onSubmit={handleSave} className="space-y-4">
            <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
              Profile &amp; Learning Goal
            </h2>

            <div>
              <label className="block text-xs text-[#A5A6AD] mb-1.5">Full Name</label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA]"
              />
            </div>

            <div>
              <label className="block text-xs text-[#A5A6AD] mb-1.5">Education Level</label>
              <select
                value={educationLevel}
                onChange={(e) => setEducationLevel(e.target.value)}
                className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA]"
              >
                <option value="High School">High School</option>
                <option value="Undergraduate">Undergraduate</option>
                <option value="Postgraduate">Postgraduate</option>
                <option value="Competitive Exam Prep">Competitive Exam Prep</option>
                <option value="Self-Learner / Professional">Self-Learner / Professional</option>
              </select>
            </div>

            <div>
              <label className="block text-xs text-[#A5A6AD] mb-1.5">
                Daily Learning Goal: <span className="font-mono text-[#E5C985]">{dailyGoal} min</span>
              </label>
              <input
                type="range"
                min={10}
                max={180}
                step={5}
                value={dailyGoal}
                onChange={(e) => setDailyGoal(Number(e.target.value))}
                className="w-full accent-[#C9A45C]"
              />
            </div>

            <label className="flex items-center gap-2.5 text-xs text-[#F5F2EA] cursor-pointer">
              <input
                type="checkbox"
                checked={emailReminders}
                onChange={(e) => setEmailReminders(e.target.checked)}
                className="accent-[#C9A45C]"
              />
              Enable study streak &amp; spaced repetition reminders
            </label>

            {savedMsg && (
              <p className="flex items-center gap-1.5 text-xs text-[#56B98A]">
                <CheckCircle2 className="h-4 w-4" />
                {savedMsg}
              </p>
            )}

            <Button type="submit" isLoading={saving} disabled={!user}>
              <Save className="h-4 w-4" />
              Save Preferences
            </Button>
          </form>
        </Card>
      </motion.div>

      <motion.div variants={staggerItem}>
        <Card className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="font-display text-xl font-semibold text-[#F5F2EA]">Account Session</h2>
            <p className="mt-0.5 text-xs text-[#A5A6AD]">
              {user ? `Signed in as ${user.email}` : 'Not currently signed in.'}
            </p>
          </div>
          {user && (
            <Button variant="danger" size="sm" onClick={handleSignOut}>
              <LogOut className="h-4 w-4" />
              Sign Out
            </Button>
          )}
        </Card>
      </motion.div>
    </motion.div>
  );
}
