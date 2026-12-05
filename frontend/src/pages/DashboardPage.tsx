import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowRight,
  Award,
  BookOpen,
  Clock,
  FileText,
  Flame,
  Sparkles,
  Target,
  TrendingUp,
} from 'lucide-react';
import { Link } from 'react-router-dom';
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
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { ProgressBar } from '../components/ui/ProgressBar';
import { Skeleton } from '../components/ui/Skeleton';
import { useAuth } from '../contexts/AuthContext';
import { staggerContainer, staggerItem } from '../lib/motion';
import { supabase } from '../lib/supabase';

interface DashboardData {
  subjects: { id: string; name: string; description: string | null; status: string }[];
  documents: { id: string; file_name: string; file_type: string; status: string; created_at: string }[];
  masteryRows: { topic_id: string; mastery_score: number; status: string; updated_at: string }[];
  recommendations: { id: string; title: string; reason: string | null; priority: string | null }[];
  quizAttempts: { id: string; score: number | null; created_at: string }[];
}

const EMPTY_DATA: DashboardData = {
  subjects: [],
  documents: [],
  masteryRows: [],
  recommendations: [],
  quizAttempts: [],
};

export function DashboardPage() {
  const { user, profile, isConfigured } = useAuth();
  const [data, setData] = useState<DashboardData>(EMPTY_DATA);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!supabase || !user) {
      setData(EMPTY_DATA);
      return;
    }

    let cancelled = false;
    setLoading(true);

    Promise.all([
      supabase
        .from('subjects')
        .select('id, name, description, status')
        .eq('user_id', user.id)
        .order('created_at', { ascending: false })
        .limit(6),
      supabase
        .from('documents')
        .select('id, file_name, file_type, status, created_at')
        .eq('user_id', user.id)
        .order('created_at', { ascending: false })
        .limit(5),
      supabase
        .from('topic_mastery')
        .select('topic_id, mastery_score, status, updated_at')
        .eq('user_id', user.id),
      supabase
        .from('learning_recommendations')
        .select('id, title, reason, priority')
        .eq('user_id', user.id)
        .limit(4),
      supabase
        .from('quiz_attempts')
        .select('id, score, created_at')
        .eq('user_id', user.id)
        .order('created_at', { ascending: true })
        .limit(14),
    ])
      .then(([subjRes, docRes, masteryRes, recRes, quizRes]) => {
        if (cancelled) return;
        setData({
          subjects: subjRes.data ?? [],
          documents: docRes.data ?? [],
          masteryRows: masteryRes.data ?? [],
          recommendations: recRes.data ?? [],
          quizAttempts: quizRes.data ?? [],
        });
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [user]);

  const greetingName = profile?.full_name?.split(' ')[0] || 'Learner';
  const streakDays = profile?.streak_days ?? 0;
  const dailyGoal = profile?.daily_goal_minutes ?? 30;
  const todayMinutes = profile?.today_minutes ?? 0;
  const dailyPct = dailyGoal > 0 ? Math.min(100, (todayMinutes / dailyGoal) * 100) : 0;

  const topicsCompleted = data.masteryRows.filter((m) => m.status === 'mastered').length;
  const weakTopics = data.masteryRows.filter((m) => (m.mastery_score ?? 0) < 60);
  const overallMastery = data.masteryRows.length
    ? Math.round(
        data.masteryRows.reduce((acc, m) => acc + (m.mastery_score ?? 0), 0) /
          data.masteryRows.length,
      )
    : 0;

  const weeklyChartData = data.quizAttempts.map((q, idx) => ({
    label: `Quiz ${idx + 1}`,
    score: q.score ?? 0,
  }));

  const activityChartData = [
    { label: 'Today', minutes: todayMinutes, goal: dailyGoal },
  ];

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      {/* Auth Notice if not signed in */}
      {!user && (
        <motion.div variants={staggerItem}>
          <Card goldGlow className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <Badge tone="gold">Guest Preview</Badge>
              <h2 className="mt-2 font-display text-2xl font-semibold text-[#F5F2EA]">
                Sign in to load your personalized learning data
              </h2>
              <p className="mt-1 text-xs text-[#A5A6AD]">
                {isConfigured
                  ? 'Connect your account to track real subjects, documents, quizzes, and mastery.'
                  : 'Configure VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env to enable sign-in.'}
              </p>
            </div>
            <div className="flex gap-2.5">
              <Link to="/login">
                <Button variant="secondary" size="sm">
                  Sign In
                </Button>
              </Link>
              <Link to="/signup">
                <Button size="sm">Create Account</Button>
              </Link>
            </div>
          </Card>
        </motion.div>
      )}

      {/* Welcome Section */}
      <motion.div variants={staggerItem}>
        <Card className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Badge tone="gold">
                <Flame className="h-3.5 w-3.5" />
                {streakDays} day streak
              </Badge>
              <Badge tone="neutral">
                <Target className="h-3.5 w-3.5 text-[#56B98A]" />
                Daily Goal: {todayMinutes}/{dailyGoal} min
              </Badge>
            </div>
            <h1 className="mt-3 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
              Welcome back, {greetingName}
            </h1>
            <p className="mt-1 text-sm text-[#A5A6AD]">
              Pick up where you left off or upload new study material to expand My Learning Space.
            </p>
          </div>

          <div className="flex flex-col gap-3 sm:min-w-[260px]">
            <ProgressBar value={dailyPct} label="Today's Study Goal" />
            <div className="flex gap-2.5">
              <Link to="/learning-space" className="flex-1">
                <Button className="w-full" size="sm">
                  Continue Learning
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </Link>
              <Link to="/library">
                <Button variant="secondary" size="sm">
                  Upload Docs
                </Button>
              </Link>
            </div>
          </div>
        </Card>
      </motion.div>

      {/* Statistics Row */}
      <motion.div variants={staggerItem} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: 'Total Subjects', value: data.subjects.length, icon: BookOpen },
          { label: 'Topics Mastered', value: topicsCompleted, icon: Sparkles },
          { label: 'Overall Mastery', value: `${overallMastery}%`, icon: TrendingUp },
          { label: 'Study Time Today', value: `${todayMinutes}m`, icon: Clock },
          {
            label: `Level ${profile?.level ?? 1}`,
            value: `${profile?.xp ?? 0} XP`,
            icon: Award,
          },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <Card key={stat.label} hoverable>
              <div className="flex items-center justify-between text-[#A5A6AD]">
                <span className="text-xs">{stat.label}</span>
                <Icon className="h-4 w-4 text-[#C9A45C]" />
              </div>
              <p className="mt-2 font-display text-3xl font-semibold text-[#F5F2EA]">
                {loading ? '—' : stat.value}
              </p>
            </Card>
          );
        })}
      </motion.div>

      {/* Charts Row */}
      <motion.div variants={staggerItem} className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
            Daily Learning Activity
          </h2>
          <p className="mt-0.5 text-xs text-[#A5A6AD]">Minutes studied vs. your daily target</p>
          <div className="mt-4 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={activityChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                <XAxis dataKey="label" stroke="#A5A6AD" fontSize={12} />
                <YAxis stroke="#A5A6AD" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#171A20',
                    borderColor: 'rgba(201,164,92,0.35)',
                    borderRadius: '12px',
                    color: '#F5F2EA',
                  }}
                />
                <Bar dataKey="minutes" name="Studied (min)" fill="#C9A45C" radius={[8, 8, 0, 0]} />
                <Bar dataKey="goal" name="Goal (min)" fill="rgba(255,255,255,0.12)" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
            Weekly Quiz Progress
          </h2>
          <p className="mt-0.5 text-xs text-[#A5A6AD]">Accuracy trend across recent attempts</p>
          <div className="mt-4 h-56">
            {weeklyChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-white/10 text-xs text-[#A5A6AD]">
                No quiz attempts recorded yet. Take a topic test in Assessments to track trends.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={weeklyChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="label" stroke="#A5A6AD" fontSize={12} />
                  <YAxis domain={[0, 100]} stroke="#A5A6AD" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#171A20',
                      borderColor: 'rgba(201,164,92,0.35)',
                      borderRadius: '12px',
                      color: '#F5F2EA',
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="score"
                    stroke="#C9A45C"
                    fill="rgba(201,164,92,0.22)"
                    strokeWidth={2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>
      </motion.div>

      {/* Bottom Grid: Recent Documents, Subjects, Weak Topics & Recommendations */}
      <motion.div variants={staggerItem} className="grid gap-6 lg:grid-cols-3">
        <Card>
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold text-[#F5F2EA]">
              Recent Documents
            </h2>
            <Link to="/library" className="text-xs text-[#C9A45C] hover:underline">
              View all
            </Link>
          </div>
          <div className="mt-4 space-y-2.5">
            {loading ? (
              <Skeleton className="h-12 w-full" />
            ) : data.documents.length === 0 ? (
              <p className="text-xs text-[#A5A6AD]">No documents uploaded yet.</p>
            ) : (
              data.documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-[#0B0C0F]/60 px-3 py-2.5"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileText className="h-4 w-4 shrink-0 text-[#C9A45C]" />
                    <span className="truncate text-xs font-medium text-[#F5F2EA]">
                      {doc.file_name}
                    </span>
                  </div>
                  <Badge tone={doc.status === 'ready' ? 'success' : 'neutral'}>{doc.status}</Badge>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card>
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold text-[#F5F2EA]">Recent Subjects</h2>
            <Link to="/learning-space" className="text-xs text-[#C9A45C] hover:underline">
              Learning Space
            </Link>
          </div>
          <div className="mt-4 space-y-2.5">
            {loading ? (
              <Skeleton className="h-12 w-full" />
            ) : data.subjects.length === 0 ? (
              <p className="text-xs text-[#A5A6AD]">
                Upload and process documents to generate your first Subject.
              </p>
            ) : (
              data.subjects.map((subj) => (
                <div
                  key={subj.id}
                  className="rounded-xl border border-white/[0.06] bg-[#0B0C0F]/60 px-3 py-2.5"
                >
                  <p className="text-xs font-semibold text-[#E5C985]">{subj.name}</p>
                  {subj.description && (
                    <p className="mt-0.5 line-clamp-1 text-[11px] text-[#A5A6AD]">
                      {subj.description}
                    </p>
                  )}
                </div>
              ))
            )}
          </div>
        </Card>

        <Card>
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold text-[#F5F2EA]">
              Weak Topics &amp; Path
            </h2>
            <AlertTriangle className="h-4 w-4 text-[#E5AD55]" />
          </div>
          <div className="mt-4 space-y-2.5">
            {weakTopics.length === 0 && data.recommendations.length === 0 ? (
              <p className="text-xs text-[#A5A6AD]">
                No weak topics flagged yet. Recommendations appear after assessments.
              </p>
            ) : (
              <>
                {weakTopics.slice(0, 3).map((wt) => (
                  <div
                    key={wt.topic_id}
                    className="flex items-center justify-between rounded-xl border border-[#E5AD55]/25 bg-[#E5AD55]/5 px-3 py-2 text-xs"
                  >
                    <span className="text-[#F5F2EA]">Topic {wt.topic_id.slice(0, 8)}</span>
                    <span className="font-mono text-[#E5AD55]">{wt.mastery_score}%</span>
                  </div>
                ))}
                {data.recommendations.map((rec) => (
                  <div
                    key={rec.id}
                    className="rounded-xl border border-white/[0.06] bg-[#0B0C0F]/60 px-3 py-2 text-xs"
                  >
                    <p className="font-medium text-[#E5C985]">{rec.title}</p>
                    {rec.reason && <p className="mt-0.5 text-[11px] text-[#A5A6AD]">{rec.reason}</p>}
                  </div>
                ))}
              </>
            )}
          </div>
        </Card>
      </motion.div>
    </motion.div>
  );
}
