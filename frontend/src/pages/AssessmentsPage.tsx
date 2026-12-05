import { useCallback, useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  Award,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  RotateCcw,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { KillAiButton } from '../components/ui/KillAiButton';
import { MarkdownText } from '../components/ui/MarkdownText';
import { Modal } from '../components/ui/Modal';
import { ProgressBar } from '../components/ui/ProgressBar';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import { staggerContainer, staggerItem } from '../lib/motion';
import { supabase } from '../lib/supabase';

interface SubjectOption {
  id: string;
  name: string;
}

interface ModuleOption {
  id: string;
  subject_id: string;
  title: string;
}

interface TopicOption {
  id: string;
  subject_id: string;
  module_id: string | null;
  title: string;
}

interface SanitizedQuestion {
  id: string;
  question_index: number;
  type: string;
  question: string;
  options: string[];
  concept_tag: string;
}

interface GradedQuestionResult {
  question_id: string;
  question_text: string;
  question_type: string;
  user_answer: string;
  correct_answer: string;
  is_correct: boolean;
  explanation: string;
  concept_tag: string;
}

interface AssessmentResultData {
  attempt_id: string;
  session_id?: string;
  topic_id?: string | null;
  subject_name: string;
  topic_title: string;
  score_percent: number;
  correct_count: number;
  total_questions: number;
  xp_earned: number;
  mastery_score?: number;
  mastery_status?: string;
  recommended_difficulty?: string;
  strong_concepts: string[];
  weak_concepts: string[];
  concept_breakdown: {
    concept: string;
    correct: number;
    total: number;
    accuracy: number;
    status: string;
  }[];
  ai_insights?: {
    weak_prerequisites?: string[];
    recurring_mistake_pattern?: string;
    recommended_difficulty?: string;
    recommendations?: { action_type: string; title: string; reason: string }[];
  };
  questions: GradedQuestionResult[];
}

interface QuizAttemptRow {
  id: string;
  topic: string;
  score: number | null;
  total_questions: number | null;
  difficulty: string | null;
  created_at: string;
}

export function AssessmentsPage() {
  const { user, refreshProfile } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTopicId = searchParams.get('topicId') ?? '';
  const initialAttemptId = searchParams.get('attemptId') ?? '';

  const [mode, setMode] = useState<'topic' | 'module'>('topic');
  const [difficulty, setDifficulty] = useState<'easy' | 'medium' | 'hard'>('medium');
  const [subjects, setSubjects] = useState<SubjectOption[]>([]);
  const [modules, setModules] = useState<ModuleOption[]>([]);
  const [topics, setTopics] = useState<TopicOption[]>([]);
  const [attempts, setAttempts] = useState<QuizAttemptRow[]>([]);

  const [selectedSubjectId, setSelectedSubjectId] = useState('');
  const [selectedModuleId, setSelectedModuleId] = useState('');
  const [selectedTopicId, setSelectedTopicId] = useState(initialTopicId);

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [questions, setQuestions] = useState<SanitizedQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [currentIdx, setCurrentIdx] = useState(0);
  const [secondsElapsed, setSecondsElapsed] = useState(0);
  const [quizActive, setQuizActive] = useState(false);
  const [confirmSubmitOpen, setConfirmSubmitOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submittedResult, setSubmittedResult] = useState<AssessmentResultData | null>(null);

  const [generating, setGenerating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const autoStartedRef = useRef(false);
  const aiAbortRef = useRef<AbortController | null>(null);

  const handleKillAi = () => {
    aiAbortRef.current?.abort();
    aiAbortRef.current = null;
    setGenerating(false);
    setSubmitting(false);
    setErrorMsg('AI request stopped manually by student.');
  };

  const startAssessment = useCallback(
    async (
      runMode: 'topic' | 'module',
      subjId: string,
      modId: string,
      topId: string,
      diff: string,
    ) => {
      if (!user) return;
      aiAbortRef.current?.abort();
      const controller = new AbortController();
      aiAbortRef.current = controller;
      setErrorMsg(null);
      setSubmittedResult(null);
      setGenerating(true);
      try {
        const res = await api.generateAssessment(
          {
            user_id: user.id,
            mode: runMode,
            subject_id: subjId || null,
            module_id: modId || null,
            topic_id: runMode === 'topic' ? topId || null : null,
            difficulty: diff,
            count: 5,
          },
          controller.signal,
        );
        setSessionId(res.session_id);
        setQuestions(res.questions ?? []);
        setAnswers({});
        setCurrentIdx(0);
        setSecondsElapsed(0);
        setQuizActive(true);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          setErrorMsg('AI assessment generation stopped manually by student.');
        } else {
          setErrorMsg(err instanceof Error ? err.message : 'Failed to generate assessment.');
        }
      } finally {
        setGenerating(false);
      }
    },
    [user],
  );

  // Load saved result if ?attemptId= is in URL
  useEffect(() => {
    if (!user || !initialAttemptId) return;
    api
      .getAssessmentResult(initialAttemptId, user.id)
      .then((res) => {
        setSubmittedResult(res as unknown as AssessmentResultData);
      })
      .catch((err) => {
        setErrorMsg(err instanceof Error ? err.message : 'Could not load saved result.');
      });
  }, [user, initialAttemptId]);

  // Load subjects, modules, topics, recent attempts & auto-start when ?topicId= is passed
  useEffect(() => {
    if (!supabase || !user) return;
    Promise.all([
      supabase.from('subjects').select('id, name').eq('user_id', user.id).order('sort_order'),
      supabase
        .from('modules')
        .select('id, subject_id, title')
        .eq('user_id', user.id)
        .order('sort_order'),
      supabase
        .from('topics')
        .select('id, subject_id, module_id, title')
        .eq('user_id', user.id)
        .order('sort_order'),
      supabase
        .from('quiz_attempts')
        .select('id, topic, score, total_questions, difficulty, created_at')
        .eq('user_id', user.id)
        .order('created_at', { ascending: false })
        .limit(8),
    ]).then(([sRes, mRes, tRes, aRes]) => {
      const sList = (sRes.data ?? []) as SubjectOption[];
      const mList = (mRes.data ?? []) as ModuleOption[];
      const tList = (tRes.data ?? []) as TopicOption[];
      setSubjects(sList);
      setModules(mList);
      setTopics(tList);
      setAttempts((aRes.data ?? []) as QuizAttemptRow[]);

      if (initialTopicId) {
        const found = tList.find((t) => t.id === initialTopicId);
        if (found) {
          setMode('topic');
          setSelectedSubjectId(found.subject_id);
          setSelectedModuleId(found.module_id ?? '');
          setSelectedTopicId(found.id);
          if (!autoStartedRef.current && !initialAttemptId) {
            autoStartedRef.current = true;
            startAssessment('topic', found.subject_id, found.module_id ?? '', found.id, difficulty);
          }
        }
      } else if (sList.length > 0) {
        setSelectedSubjectId(sList[0].id);
      }
    });
  }, [user, initialTopicId, initialAttemptId, difficulty, startAssessment]);

  useEffect(() => {
    if (!quizActive) return;
    const timer = window.setInterval(() => setSecondsElapsed((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, [quizActive]);

  const filteredModules = modules.filter(
    (m) => !selectedSubjectId || m.subject_id === selectedSubjectId,
  );
  const filteredTopics = topics.filter(
    (t) =>
      (!selectedSubjectId || t.subject_id === selectedSubjectId) &&
      (!selectedModuleId || t.module_id === selectedModuleId),
  );

  const handleConfirmSubmit = async () => {
    if (!user || !sessionId) return;
    setConfirmSubmitOpen(false);
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const payloadAnswers = questions.map((q) => ({
        question_id: q.id,
        selected_answer: answers[q.id] ?? '',
      }));
      const res = (await api.submitAssessment({
        user_id: user.id,
        session_id: sessionId,
        time_spent_seconds: secondsElapsed,
        answers: payloadAnswers,
      })) as unknown as AssessmentResultData;

      setQuizActive(false);
      setSubmittedResult(res);
      setSearchParams({ attemptId: res.attempt_id });
      await refreshProfile();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to submit assessment.');
    } finally {
      setSubmitting(false);
    }
  };

  const currentQuestion = questions[currentIdx];

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      <motion.div variants={staggerItem} className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Badge tone="gold">Adaptive Testing</Badge>
          <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
            Assessment Centre
          </h1>
          <p className="mt-1 text-sm text-[#A5A6AD]">
            Server-graded topic-wise tests and full module exams powered by your uploaded notes.
          </p>
        </div>
      </motion.div>

      {generating && !quizActive && (
        <Card goldGlow className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Sparkles className="h-5 w-5 animate-pulse text-[#C9A45C]" />
            <div>
              <p className="text-sm font-semibold text-[#F5F2EA]">
                Generating Topic-Specific Assessment...
              </p>
              <p className="text-xs text-[#A5A6AD]">
                Creating questions directly from your topic&apos;s source chunks.
              </p>
            </div>
          </div>
          <KillAiButton onKill={handleKillAi} label="Kill AI" />
        </Card>
      )}

      {!quizActive && !submittedResult && (
        <motion.div variants={staggerItem} className="grid gap-6 lg:grid-cols-3">
          <Card goldGlow className="lg:col-span-2 space-y-5">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setMode('topic')}
                className={`rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer border transition-colors ${mode === 'topic'
                  ? 'border-[#C9A45C] bg-[#C9A45C]/15 text-[#E5C985]'
                  : 'border-white/10 bg-[#0B0C0F] text-[#A5A6AD]'
                  }`}
              >
                Topic-Wise Test
              </button>
              <button
                type="button"
                onClick={() => setMode('module')}
                className={`rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer border transition-colors ${mode === 'module'
                  ? 'border-[#C9A45C] bg-[#C9A45C]/15 text-[#E5C985]'
                  : 'border-white/10 bg-[#0B0C0F] text-[#A5A6AD]'
                  }`}
              >
                Full Module Exam
              </button>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs text-[#A5A6AD] mb-1.5">Subject</label>
                <select
                  value={selectedSubjectId}
                  onChange={(e) => {
                    setSelectedSubjectId(e.target.value);
                    setSelectedModuleId('');
                    setSelectedTopicId('');
                  }}
                  className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3 text-sm text-[#F5F2EA]"
                >
                  <option value="">Select subject...</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs text-[#A5A6AD] mb-1.5">Module</label>
                <select
                  value={selectedModuleId}
                  onChange={(e) => {
                    setSelectedModuleId(e.target.value);
                    setSelectedTopicId('');
                  }}
                  className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3 text-sm text-[#F5F2EA]"
                >
                  <option value="">All / Select module...</option>
                  {filteredModules.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.title}
                    </option>
                  ))}
                </select>
              </div>

              {mode === 'topic' && (
                <div>
                  <label className="block text-xs text-[#A5A6AD] mb-1.5">Topic</label>
                  <select
                    value={selectedTopicId}
                    onChange={(e) => setSelectedTopicId(e.target.value)}
                    className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3 text-sm text-[#F5F2EA]"
                  >
                    <option value="">Select topic...</option>
                    {filteredTopics.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.title}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label className="block text-xs text-[#A5A6AD] mb-1.5">Difficulty</label>
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value as 'easy' | 'medium' | 'hard')}
                  className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3 text-sm text-[#F5F2EA]"
                >
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard / Mixed</option>
                </select>
              </div>
            </div>

            {errorMsg && (
              <div className="flex items-start gap-2.5 rounded-xl border border-[#E46D6D]/40 bg-[#E46D6D]/10 p-3 text-xs text-[#E46D6D]">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{errorMsg}</span>
              </div>
            )}

            <Button
              onClick={() =>
                startAssessment(mode, selectedSubjectId, selectedModuleId, selectedTopicId, difficulty)
              }
              isLoading={generating}
              disabled={!user || (mode === 'topic' ? !selectedTopicId : !selectedModuleId)}
            >
              <Sparkles className="h-4 w-4" />
              Generate {mode === 'topic' ? 'Topic Test' : 'Module Exam'}
            </Button>
          </Card>

          {/* Recent Attempts */}
          <Card>
            <h2 className="font-display text-xl font-semibold text-[#F5F2EA]">Recent Attempts</h2>
            <div className="mt-4 space-y-2.5">
              {attempts.length === 0 ? (
                <p className="text-xs text-[#A5A6AD]">No assessment attempts recorded yet.</p>
              ) : (
                attempts.map((a) => (
                  <button
                    key={a.id}
                    type="button"
                    onClick={() => setSearchParams({ attemptId: a.id })}
                    className="flex w-full items-center justify-between rounded-xl border border-white/[0.06] bg-[#0B0C0F]/60 px-3 py-2 text-xs hover:border-[#C9A45C]/40 cursor-pointer"
                  >
                    <span className="truncate text-left text-[#F5F2EA] mr-2">{a.topic}</span>
                    <Badge tone={(a.score ?? 0) >= 70 ? 'success' : 'warning'}>
                      {a.score ?? 0}%
                    </Badge>
                  </button>
                ))
              )}
            </div>
          </Card>
        </motion.div>
      )}

      {/* Active Quiz Runner */}
      {quizActive && currentQuestion && (
        <Card goldGlow className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Badge tone="gold">
                Question {currentIdx + 1} of {questions.length}
              </Badge>
              <Badge tone="neutral">{currentQuestion.concept_tag}</Badge>
            </div>
            <div className="flex items-center gap-2 font-mono text-xs text-[#E5C985]">
              <Clock className="h-4 w-4" />
              {Math.floor(secondsElapsed / 60)}:{String(secondsElapsed % 60).padStart(2, '0')}
            </div>
          </div>

          <ProgressBar value={((currentIdx + 1) / questions.length) * 100} />

          <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
            {currentQuestion.question}
          </h2>

          <div className="space-y-2.5">
            {currentQuestion.options.map((opt) => {
              const selected = answers[currentQuestion.id] === opt;
              return (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setAnswers((prev) => ({ ...prev, [currentQuestion.id]: opt }))}
                  className={`w-full rounded-xl border p-3.5 text-left text-sm cursor-pointer transition-colors ${selected
                    ? 'border-[#C9A45C] bg-[#C9A45C]/15 text-[#E5C985]'
                    : 'border-white/10 bg-[#0B0C0F] text-[#F5F2EA] hover:border-white/25'
                    }`}
                >
                  {opt}
                </button>
              );
            })}
          </div>

          <div className="flex items-center justify-between pt-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={currentIdx === 0}
              onClick={() => setCurrentIdx((i) => i - 1)}
            >
              Previous
            </Button>

            {currentIdx < questions.length - 1 ? (
              <Button size="sm" onClick={() => setCurrentIdx((i) => i + 1)}>
                Next
              </Button>
            ) : (
              <Button
                size="sm"
                isLoading={submitting}
                onClick={() => setConfirmSubmitOpen(true)}
              >
                <ClipboardCheck className="h-4 w-4" />
                Submit Assessment
              </Button>
            )}
          </div>
        </Card>
      )}

      {/* Server-Graded Results & Adaptive Insights */}
      {submittedResult && (
        <div className="space-y-5">
          <Card goldGlow className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <Badge tone="gold">{submittedResult.subject_name}</Badge>
                <h2 className="mt-2 font-display text-3xl font-semibold text-[#F5F2EA]">
                  {submittedResult.topic_title} — {submittedResult.score_percent}%
                </h2>
                <p className="mt-1 text-xs text-[#A5A6AD]">
                  {submittedResult.correct_count} of {submittedResult.total_questions} correct •{' '}
                  <span className="text-[#E5C985]">+{submittedResult.xp_earned} XP</span>
                  {submittedResult.recommended_difficulty && (
                    <> • Next recommended difficulty: {submittedResult.recommended_difficulty}</>
                  )}
                </p>
              </div>
              <Award className="h-9 w-9 text-[#C9A45C]" />
            </div>

            {/* Concept-wise Strong & Weak */}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-xl border border-[#56B98A]/30 bg-[#56B98A]/5 p-3.5">
                <p className="text-xs font-semibold text-[#56B98A]">Strong Concepts</p>
                <p className="mt-1 text-xs text-[#F5F2EA]">
                  {submittedResult.strong_concepts.length > 0
                    ? submittedResult.strong_concepts.join(', ')
                    : 'Keep practicing to build strong concepts.'}
                </p>
              </div>
              <div className="rounded-xl border border-[#E5AD55]/30 bg-[#E5AD55]/5 p-3.5">
                <p className="text-xs font-semibold text-[#E5AD55]">Weak Concepts</p>
                <p className="mt-1 text-xs text-[#F5F2EA]">
                  {submittedResult.weak_concepts.length > 0
                    ? submittedResult.weak_concepts.join(', ')
                    : 'No weak concepts detected in this quiz.'}
                </p>
              </div>
            </div>

            {submittedResult.ai_insights?.recommendations &&
              submittedResult.ai_insights.recommendations.length > 0 && (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-[#E5C985]">
                    Adaptive Next Learning Actions
                  </p>
                  {submittedResult.ai_insights.recommendations.map((rec, i) => (
                    <div
                      key={i}
                      className="rounded-xl border border-white/10 bg-[#0B0C0F]/70 p-3 text-xs"
                    >
                      <span className="font-semibold text-[#F5F2EA]">{rec.title}:</span>{' '}
                      <span className="text-[#A5A6AD]">{rec.reason}</span>
                    </div>
                  ))}
                </div>
              )}

            <div className="flex flex-wrap gap-3 pt-1">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setSubmittedResult(null);
                  setQuestions([]);
                  setSearchParams({});
                }}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Retest / New Assessment
              </Button>
              <Link
                to={
                  submittedResult.topic_id
                    ? `/tutor?topicId=${encodeURIComponent(submittedResult.topic_id)}&attemptId=${encodeURIComponent(submittedResult.attempt_id)}`
                    : '/tutor'
                }
              >
                <Button size="sm">
                  {submittedResult.weak_concepts.length > 0
                    ? 'Learn Weak Concepts with Agentic Tutor'
                    : 'Open Topic AI Tutor'}
                </Button>
              </Link>
            </div>
          </Card>

          {/* Question-by-Question Explanations */}
          <Card className="space-y-3">
            <h3 className="font-display text-2xl font-semibold text-[#E5C985]">
              Detailed Answer Review
            </h3>
            {submittedResult.questions.map((q, idx) => (
              <div
                key={q.question_id}
                className="rounded-xl border border-white/[0.07] bg-[#0B0C0F]/70 p-4 text-xs space-y-1.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold text-[#F5F2EA]">
                    {idx + 1}. {q.question_text}
                  </p>
                  {q.is_correct ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-[#56B98A]" />
                  ) : (
                    <XCircle className="h-4 w-4 shrink-0 text-[#E46D6D]" />
                  )}
                </div>
                <p className="text-[#A5A6AD]">
                  Your answer: <span className="text-[#F5F2EA]">{q.user_answer}</span> • Correct:{' '}
                  <span className="text-[#56B98A]">{q.correct_answer}</span>
                </p>
                {q.explanation && <MarkdownText content={q.explanation} className="text-[#A5A6AD]/90" />}
              </div>
            ))}
          </Card>
        </div>
      )}

      <Modal
        open={confirmSubmitOpen}
        onClose={() => setConfirmSubmitOpen(false)}
        title="Submit Assessment?"
      >
        <p className="text-sm text-[#A5A6AD]">
          You answered {Object.keys(answers).length} of {questions.length} questions. Ready to
          submit for server-side grading?
        </p>
        <div className="mt-5 flex justify-end gap-2.5">
          <Button variant="secondary" size="sm" onClick={() => setConfirmSubmitOpen(false)}>
            Continue Reviewing
          </Button>
          <Button size="sm" onClick={handleConfirmSubmit} isLoading={submitting}>
            Confirm Submit
          </Button>
        </div>
      </Modal>
    </motion.div>
  );
}