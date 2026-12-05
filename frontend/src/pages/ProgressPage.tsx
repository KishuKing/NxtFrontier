import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Award, Flame, Sparkles, TrendingUp } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Badge } from '../components/ui/Badge';
import { Card } from '../components/ui/Card';
import { CircularProgress, ProgressBar } from '../components/ui/ProgressBar';
import { useAuth } from '../contexts/AuthContext';
import { staggerContainer, staggerItem } from '../lib/motion';
import { supabase } from '../lib/supabase';

export function ProgressPage() {
  const { user, profile } = useAuth();
  const [subjects, setSubjects] = useState<{ id: string; name: string }[]>([]);
  const [topics, setTopics] = useState<{ id: string; subject_id: string; title: string }[]>([]);
  const [mastery, setMastery] = useState<{ topic_id: string; mastery_score: number; status: string }[]>([]);
  const [quizzes, setQuizzes] = useState<{ id: string; score: number | null; created_at: string }[]>([]);
  const [achievements, setAchievements] = useState<{ id: string; title: string; description: string | null }[]>([]);

  useEffect(() => {
    if (!supabase || !user) return;
    Promise.all([
      supabase.from('subjects').select('id, name').eq('user_id', user.id),
      supabase.from('topics').select('id, subject_id, title').eq('user_id', user.id),
      supabase.from('topic_mastery').select('topic_id, mastery_score, status').eq('user_id', user.id),
      supabase
        .from('quiz_attempts')
        .select('id, score, created_at')
        .eq('user_id', user.id)
        .order('created_at', { ascending: true }),
      supabase.from('achievements').select('id, title, description').eq('user_id', user.id),
    ]).then(([s, t, m, q, a]) => {
      setSubjects(s.data ?? []);
      setTopics(t.data ?? []);
      setMastery(m.data ?? []);
      setQuizzes(q.data ?? []);
      setAchievements(a.data ?? []);
    });
  }, [user]);

  const masteryByTopic = new Map(mastery.map((m) => [m.topic_id, m]));
  const overallMastery = mastery.length
    ? Math.round(mastery.reduce((acc, m) => acc + (m.mastery_score ?? 0), 0) / mastery.length)
    : 0;
  const completedTopics = mastery.filter(
    (m) => m.status === 'completed' || m.status === 'mastered',
  ).length;

  const subjectChart = subjects.map((subj) => {
    const subjTopics = topics.filter((t) => t.subject_id === subj.id);
    const avg = subjTopics.length
      ? Math.round(
          subjTopics.reduce(
            (sum, t) => sum + (masteryByTopic.get(t.id)?.mastery_score ?? 0),
            0,
          ) / subjTopics.length,
        )
      : 0;
    return { name: subj.name.slice(0, 18), mastery: avg };
  });

  const accuracyTrend = quizzes.map((q, i) => ({
    attempt: `#${i + 1}`,
    score: q.score ?? 0,
  }));

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      <motion.div variants={staggerItem}>
        <Badge tone="gold">Learning Analytics</Badge>
        <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
          Learning Progress
        </h1>
        <p className="mt-1 text-sm text-[#A5A6AD]">
          Track subject mastery, quiz accuracy trends, study streaks, and earned achievements.
        </p>
      </motion.div>

      <motion.div variants={staggerItem} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card goldGlow className="flex items-center justify-between">
          <div>
            <p className="text-xs text-[#A5A6AD]">Overall Mastery</p>
            <p className="mt-1 font-display text-3xl font-semibold text-[#F5F2EA]">
              {overallMastery}%
            </p>
          </div>
          <CircularProgress value={overallMastery} />
        </Card>

        <Card>
          <div className="flex items-center justify-between text-xs text-[#A5A6AD]">
            <span>Topic Completion</span>
            <Sparkles className="h-4 w-4 text-[#C9A45C]" />
          </div>
          <p className="mt-2 font-display text-3xl font-semibold text-[#F5F2EA]">
            {completedTopics}/{topics.length}
          </p>
          <ProgressBar
            value={topics.length ? (completedTopics / topics.length) * 100 : 0}
            showValue={false}
            className="mt-3"
          />
        </Card>

        <Card>
          <div className="flex items-center justify-between text-xs text-[#A5A6AD]">
            <span>Learning Streak</span>
            <Flame className="h-4 w-4 text-[#E5AD55]" />
          </div>
          <p className="mt-2 font-display text-3xl font-semibold text-[#F5F2EA]">
            {profile?.streak_days ?? 0} days
          </p>
        </Card>

        <Card>
          <div className="flex items-center justify-between text-xs text-[#A5A6AD]">
            <span>Experience</span>
            <TrendingUp className="h-4 w-4 text-[#56B98A]" />
          </div>
          <p className="mt-2 font-display text-3xl font-semibold text-[#F5F2EA]">
            Lvl {profile?.level ?? 1} • {profile?.xp ?? 0} XP
          </p>
        </Card>
      </motion.div>

      <motion.div variants={staggerItem} className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
            Subject-Wise Mastery
          </h2>
          <div className="mt-4 h-64">
            {subjectChart.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[#A5A6AD]">
                No subjects created yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={subjectChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="name" stroke="#A5A6AD" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="#A5A6AD" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#171A20',
                      borderColor: 'rgba(201,164,92,0.35)',
                      borderRadius: '12px',
                    }}
                  />
                  <Bar dataKey="mastery" fill="#C9A45C" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
            Quiz Accuracy Trend
          </h2>
          <div className="mt-4 h-64">
            {accuracyTrend.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[#A5A6AD]">
                Complete assessments to view your accuracy trend.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={accuracyTrend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="attempt" stroke="#A5A6AD" fontSize={12} />
                  <YAxis domain={[0, 100]} stroke="#A5A6AD" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#171A20',
                      borderColor: 'rgba(201,164,92,0.35)',
                      borderRadius: '12px',
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="score"
                    stroke="#56B98A"
                    fill="rgba(86,185,138,0.2)"
                    strokeWidth={2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>
      </motion.div>

      <motion.div variants={staggerItem}>
        <Card>
          <div className="flex items-center gap-2">
            <Award className="h-5 w-5 text-[#C9A45C]" />
            <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">Achievements</h2>
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {achievements.length === 0 ? (
              <p className="text-xs text-[#A5A6AD]">
                Earn achievements as you complete topics and maintain your study streak.
              </p>
            ) : (
              achievements.map((ach) => (
                <div
                  key={ach.id}
                  className="rounded-xl border border-[#C9A45C]/30 bg-[#C9A45C]/5 p-3.5"
                >
                  <p className="text-sm font-semibold text-[#E5C985]">{ach.title}</p>
                  {ach.description && (
                    <p className="mt-1 text-xs text-[#A5A6AD]">{ach.description}</p>
                  )}
                </div>
              ))
            )}
          </div>
        </Card>
      </motion.div>
    </motion.div>
  );
}
