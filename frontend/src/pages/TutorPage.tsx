import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  Award,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  HelpCircle,
  Layers,
  MessageSquareText,
  PlayCircle,
  RefreshCw,
  RotateCcw,
  Send,
  Sparkles,
  Target,
  XCircle,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { KillAiButton } from '../components/ui/KillAiButton';
import { MarkdownText } from '../components/ui/MarkdownText';
import { ProgressBar } from '../components/ui/ProgressBar';
import { Skeleton } from '../components/ui/Skeleton';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import { staggerContainer, staggerItem } from '../lib/motion';

interface TutorTopicSummary {
  topic_id: string;
  topic_name: string;
  subject_name: string;
  description: string;
  difficulty: string;
  key_concepts: string[];
  latest_attempt_id: string | null;
  latest_quiz_score: number | null;
  active_session_id: string | null;
  tutor_status: string | null;
  current_concept: string | null;
  weak_concepts: string[];
}

interface ConceptProgressItem {
  concept: string;
  initial_accuracy: number;
  attempts: number;
  mastery_score: number;
  latest_score: number;
  consecutive_passes: number;
  status: string;
  last_misconception: string;
}

interface FailedQuestionItem {
  question: string;
  concept: string;
  student_answer: string;
  correct_answer: string;
}

interface TutorHistoryEntry {
  type: 'tutor_turn' | 'student_answer' | 'session_completed' | 'clarify_user' | 'clarify_tutor';
  concept?: string;
  tutor_message?: string;
  question?: string;
  student_answer?: string;
  evaluation?: {
    is_correct: boolean;
    understanding_score: number;
    misconception: string;
    feedback: string;
  };
  mastery_score?: number;
  concept_status?: string;
  content?: string;
  from_uploaded_material?: boolean;
}

interface TutorReport {
  session_id: string;
  topic: string;
  topic_name: string;
  average_initial_accuracy: number;
  average_mastery: number;
  average_improvement: number;
  total_concepts: number;
  mastered_count: number;
  total_attempts: number;
  completed: boolean;
  concepts: {
    concept: string;
    initial_accuracy: number;
    mastery_score: number;
    improvement: number;
    attempts: number;
    consecutive_passes: number;
    status: string;
  }[];
}

interface TopicSourceRef {
  document_id: string;
  document_name: string;
  source_page: number | null;
  source_slide: number | null;
}

interface TutorSessionData {
  session_id: string | null;
  status: 'no_quiz' | 'ready' | 'all_mastered' | 'active' | 'completed';
  topic_id: string;
  topic_name: string;
  attempt_id?: string | null;
  latest_quiz_score?: number | null;
  current_concept?: string;
  weak_concepts: string[];
  failed_questions: FailedQuestionItem[];
  key_concepts?: string[];
  concept_progress?: Record<string, ConceptProgressItem>;
  tutor_message?: string;
  question?: string;
  history?: TutorHistoryEntry[];
  report?: TutorReport | null;
  shared_document_count?: number;
  shared_context_characters?: number;
  topic_sources?: TopicSourceRef[];
  message?: string;
}

interface VideoResult {
  id: string;
  title: string;
  channelTitle: string;
  thumbnail: string;
}

export function TutorPage() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTopicId = searchParams.get('topicId') ?? '';
  const initialAttemptId = searchParams.get('attemptId') ?? '';

  const [topics, setTopics] = useState<TutorTopicSummary[]>([]);
  const [sharedDocs, setSharedDocs] = useState<{ id: string; file_name: string; subject: string }[]>([]);
  const [sharedDocCount, setSharedDocCount] = useState(0);
  const [selectedTopicId, setSelectedTopicId] = useState(initialTopicId);
  const [selectedAttemptId, setSelectedAttemptId] = useState(initialAttemptId);

  const [sessionData, setSessionData] = useState<TutorSessionData | null>(null);
  const [clarifyEntries, setClarifyEntries] = useState<TutorHistoryEntry[]>([]);
  const [loadingTopics, setLoadingTopics] = useState(false);
  const [loadingSession, setLoadingSession] = useState(false);
  const [starting, setStarting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [inputMode, setInputMode] = useState<'answer' | 'clarify'>('answer');
  const [input, setInput] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const chatContainerRef = useRef<HTMLDivElement | null>(null);
  const aiAbortRef = useRef<AbortController | null>(null);

  // YouTube
  const youtubeApiKey = import.meta.env.VITE_YOUTUBE_API_KEY as string | undefined;
  const [videos, setVideos] = useState<VideoResult[]>([]);
  const [activeVideoId, setActiveVideoId] = useState<string | null>(null);
  const [videoNotice, setVideoNotice] = useState<string | null>(null);
  const [loadingVideos, setLoadingVideos] = useState(false);

  const loadTopicsOverview = useCallback(async () => {
    if (!user) return;
    setLoadingTopics(true);
    try {
      const res = await api.getTutorTopics(user.id);
      setTopics(res.topics ?? []);
      setSharedDocs(res.shared_documents ?? []);
      setSharedDocCount(res.shared_document_count ?? 0);
      setSelectedTopicId((prev) => prev || (res.topics?.[0]?.topic_id ?? ''));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load tutor topics.');
    } finally {
      setLoadingTopics(false);
    }
  }, [user]);

  useEffect(() => {
    loadTopicsOverview();
  }, [loadTopicsOverview]);

  const getSessionCacheKey = useCallback(
    (topicId: string) => (user ? `learnsphere_tutor_session_${user.id}_${topicId}` : ''),
    [user],
  );
  const getDoubtCacheKey = useCallback(
    (topicId: string) => (user ? `learnsphere_tutor_doubts_${user.id}_${topicId}` : ''),
    [user],
  );

  const persistSessionCache = useCallback(
    (topicId: string, data: TutorSessionData) => {
      const key = getSessionCacheKey(topicId);
      if (!key) return;
      try {
        window.localStorage.setItem(key, JSON.stringify(data));
      } catch {
        // ignore storage quota errors
      }
    },
    [getSessionCacheKey],
  );

  const persistDoubtsCache = useCallback(
    (topicId: string, entries: TutorHistoryEntry[]) => {
      const key = getDoubtCacheKey(topicId);
      if (!key) return;
      try {
        window.localStorage.setItem(key, JSON.stringify(entries));
      } catch {
        // ignore storage quota errors
      }
    },
    [getDoubtCacheKey],
  );

  const loadTopicSession = useCallback(
    async (topicId: string, attemptId?: string) => {
      if (!user || !topicId) return;
      setLoadingSession(true);
      setErrorMsg(null);

      // Restore cached doubt chat for this topic immediately
      try {
        const savedDoubts = window.localStorage.getItem(getDoubtCacheKey(topicId));
        setClarifyEntries(savedDoubts ? (JSON.parse(savedDoubts) as TutorHistoryEntry[]) : []);
      } catch {
        setClarifyEntries([]);
      }

      let cachedSession: TutorSessionData | null = null;
      try {
        const savedSess = window.localStorage.getItem(getSessionCacheKey(topicId));
        if (savedSess) {
          cachedSession = JSON.parse(savedSess) as TutorSessionData;
        }
      } catch {
        cachedSession = null;
      }

      try {
        const res = (await api.getTutorSession(
          topicId,
          user.id,
          attemptId || null,
        )) as unknown as TutorSessionData;

        // If backend has an active/completed session, use it and update cache;
        // otherwise if we have a cached active/completed session for this same topic (e.g. after server reload), keep it!
        if (res.session_id) {
          setSessionData(res);
          persistSessionCache(topicId, res);
          setInputMode(res.status === 'active' ? 'answer' : 'clarify');
        } else if (cachedSession && cachedSession.session_id && (!attemptId || cachedSession.attempt_id === attemptId)) {
          setSessionData(cachedSession);
          setInputMode(cachedSession.status === 'active' ? 'answer' : 'clarify');
        } else {
          setSessionData(res);
          setInputMode(res.status === 'active' ? 'answer' : 'clarify');
        }
      } catch (err) {
        if (cachedSession) {
          setSessionData(cachedSession);
          setInputMode(cachedSession.status === 'active' ? 'answer' : 'clarify');
        } else {
          setErrorMsg(err instanceof Error ? err.message : 'Failed to load topic tutor session.');
        }
      } finally {
        setLoadingSession(false);
      }
    },
    [user, getDoubtCacheKey, getSessionCacheKey, persistSessionCache],
  );

  useEffect(() => {
    if (selectedTopicId) {
      loadTopicSession(selectedTopicId, selectedAttemptId || undefined);
    }
  }, [selectedTopicId, selectedAttemptId, loadTopicSession]);

  useEffect(() => {
    const el = chatContainerRef.current;
    if (!el) return;
    window.requestAnimationFrame(() => {
      el.scrollTop = el.scrollHeight;
    });
  }, [sessionData?.history?.length, clarifyEntries.length, submitting, sessionData?.status]);

  const handleTopicChange = (newTopicId: string) => {
    setSelectedTopicId(newTopicId);
    setSelectedAttemptId('');
    setVideos([]);
    setActiveVideoId(null);
    if (newTopicId) {
      setSearchParams({ topicId: newTopicId });
    } else {
      setSearchParams({});
    }
  };

  const handleKillAi = () => {
    aiAbortRef.current?.abort();
    aiAbortRef.current = null;
    setStarting(false);
    setSubmitting(false);
    setErrorMsg('AI request stopped manually by student.');
  };

  const handleStartTutor = async (options?: { forceNew?: boolean; practiceAll?: boolean }) => {
    if (!user || !selectedTopicId) return;

    // Avoid re-calling Gemini if we already have an active/completed cached session unless forceNew is requested
    if (!options?.forceNew && sessionData?.session_id && sessionData.status === 'active') {
      return;
    }

    if (options?.forceNew) {
      try {
        window.localStorage.removeItem(getSessionCacheKey(selectedTopicId));
      } catch {
        // ignore
      }
    }

    aiAbortRef.current?.abort();
    const controller = new AbortController();
    aiAbortRef.current = controller;
    setStarting(true);
    setErrorMsg(null);
    try {
      const res = (await api.startTutor(
        {
          user_id: user.id,
          topic_id: selectedTopicId,
          attempt_id: selectedAttemptId || null,
          force_new: options?.forceNew ?? false,
          practice_all_concepts: options?.practiceAll ?? false,
        },
        controller.signal,
      )) as unknown as TutorSessionData;
      setSessionData(res);
      if (res.session_id) {
        persistSessionCache(selectedTopicId, res);
      }
      setInputMode(res.status === 'active' ? 'answer' : 'clarify');
      await loadTopicsOverview();
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setErrorMsg('AI request stopped manually by student.');
      } else {
        setErrorMsg(err instanceof Error ? err.message : 'Could not start Agentic Tutor.');
      }
    } finally {
      setStarting(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || !user || !selectedTopicId) return;

    aiAbortRef.current?.abort();
    const controller = new AbortController();
    aiAbortRef.current = controller;
    setSubmitting(true);
    setErrorMsg(null);

    try {
      if (inputMode === 'answer' && sessionData?.session_id && sessionData.status === 'active') {
        const optimisticHistory: TutorHistoryEntry[] = [
          ...(sessionData.history ?? []),
          {
            type: 'student_answer',
            concept: sessionData.current_concept,
            question: sessionData.question,
            student_answer: trimmed,
          },
        ];
        setInput('');
        setSessionData((prev) => (prev ? { ...prev, history: optimisticHistory } : prev));

        const res = (await api.submitTutorAnswer(
          {
            user_id: user.id,
            session_id: sessionData.session_id,
            student_answer: trimmed,
          },
          controller.signal,
        )) as unknown as {
          session_id: string;
          status: 'active' | 'completed';
          current_concept: string;
          evaluated_concept?: string;
          is_correct?: boolean;
          understanding_score?: number;
          misconception?: string;
          evaluation_feedback?: string;
          mastery_score?: number;
          concept_status?: string;
          concept_progress: Record<string, ConceptProgressItem>;
          tutor_message: string;
          question?: string;
          next_question: string | null;
          history?: TutorHistoryEntry[];
          report: TutorReport | null;
        };

        const resolvedHistory: TutorHistoryEntry[] =
          res.history && res.history.length > 0
            ? res.history
            : [
              ...(sessionData.history ?? []),
              {
                type: 'student_answer',
                concept: res.evaluated_concept ?? sessionData.current_concept,
                question: sessionData.question,
                student_answer: trimmed,
                evaluation: {
                  is_correct: Boolean(res.is_correct),
                  understanding_score: Number(res.understanding_score ?? 0),
                  misconception: String(res.misconception ?? ''),
                  feedback: String(res.evaluation_feedback ?? ''),
                },
                mastery_score: res.mastery_score,
                concept_status: res.concept_status,
              },
              res.status === 'completed'
                ? {
                  type: 'session_completed',
                  tutor_message: res.tutor_message,
                }
                : {
                  type: 'tutor_turn',
                  concept: res.current_concept,
                  tutor_message: res.tutor_message,
                  question: res.next_question ?? res.question ?? '',
                },
            ];

        setSessionData((prev) => {
          const base = prev ?? sessionData;
          const updated: TutorSessionData = {
            ...base,
            status: res.status,
            current_concept: res.current_concept,
            concept_progress: res.concept_progress ?? base.concept_progress,
            tutor_message: res.tutor_message,
            question: res.next_question ?? res.question ?? '',
            history: resolvedHistory,
            report: res.report ?? base.report,
          };
          persistSessionCache(selectedTopicId, updated);
          return updated;
        });
        void loadTopicsOverview();
      } else {
        // Check if this exact doubt was already answered in this topic's doubt cache to save tokens
        const normalized = trimmed.toLowerCase();
        const existingIdx = clarifyEntries.findIndex(
          (m, idx) =>
            m.type === 'clarify_user' &&
            (m.content || '').trim().toLowerCase() === normalized &&
            clarifyEntries[idx + 1]?.type === 'clarify_tutor',
        );
        if (existingIdx !== -1) {
          const cachedReply = clarifyEntries[existingIdx + 1];
          const nextDoubts: TutorHistoryEntry[] = [
            ...clarifyEntries,
            { type: 'clarify_user', content: trimmed },
            { ...cachedReply },
          ];
          setClarifyEntries(nextDoubts);
          persistDoubtsCache(selectedTopicId, nextDoubts);
          setInput('');
          return;
        }

        const userEntry: TutorHistoryEntry = { type: 'clarify_user', content: trimmed };
        const withUser = [...clarifyEntries, userEntry];
        setClarifyEntries(withUser);
        persistDoubtsCache(selectedTopicId, withUser);
        setInput('');

        const res = await api.askTutorClarify(
          {
            user_id: user.id,
            topic_id: selectedTopicId,
            session_id: sessionData?.session_id ?? null,
            message: trimmed,
            history: clarifyEntries
              .filter((m) => m.content)
              .map((m) => ({
                role: m.type === 'clarify_user' ? 'user' : 'assistant',
                content: m.content || '',
              })),
          },
          controller.signal,
        );
        const withReply: TutorHistoryEntry[] = [
          ...withUser,
          {
            type: 'clarify_tutor',
            content: res.reply,
            from_uploaded_material: res.from_uploaded_material,
          },
        ];
        setClarifyEntries(withReply);
        persistDoubtsCache(selectedTopicId, withReply);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setErrorMsg('AI request stopped manually by student.');
      } else {
        const msg = err instanceof Error ? err.message : 'Failed to send message to Agentic Tutor.';
        if (msg.toLowerCase().includes('session not found')) {
          try {
            window.localStorage.removeItem(getSessionCacheKey(selectedTopicId));
          } catch {
            // ignore
          }
          setErrorMsg('Your tutor session expired. Please click "Restart Topic Tutor" to start a fresh session.');
        } else {
          setErrorMsg(msg);
        }
      }
    } finally {
      setSubmitting(false);
    }
  };

  const activeTopicTitle =
    sessionData?.topic_name ||
    topics.find((t) => t.topic_id === selectedTopicId)?.topic_name ||
    'Select a Topic';

  const handleSearchVideos = async () => {
    setVideoNotice(null);
    if (!youtubeApiKey) {
      setVideoNotice(
        'YouTube API is not configured. Add VITE_YOUTUBE_API_KEY to frontend/.env to load real educational videos.',
      );
      return;
    }
    setLoadingVideos(true);
    try {
      const q = encodeURIComponent(`${activeTopicTitle} tutorial explained`);
      const res = await fetch(
        `https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&maxResults=4&q=${q}&key=${encodeURIComponent(youtubeApiKey)}`,
      );
      if (!res.ok) throw new Error(`YouTube API returned ${res.status}`);
      const json = (await res.json()) as {
        items?: {
          id?: { videoId?: string };
          snippet?: {
            title?: string;
            channelTitle?: string;
            thumbnails?: { medium?: { url?: string } };
          };
        }[];
      };
      const parsed: VideoResult[] = (json.items ?? [])
        .filter((it) => it.id?.videoId)
        .map((it) => ({
          id: it.id!.videoId!,
          title: it.snippet?.title ?? 'Video',
          channelTitle: it.snippet?.channelTitle ?? '',
          thumbnail: it.snippet?.thumbnails?.medium?.url ?? '',
        }));
      setVideos(parsed);
      if (parsed.length > 0) setActiveVideoId(parsed[0].id);
    } catch (err) {
      setVideoNotice(err instanceof Error ? err.message : 'Failed to fetch YouTube videos.');
    } finally {
      setLoadingVideos(false);
    }
  };

  const conceptProgressList = sessionData?.concept_progress
    ? Object.values(sessionData.concept_progress)
    : [];

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      {/* Header */}
      <motion.div variants={staggerItem} className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="gold">Per-Topic Agentic Tutor</Badge>
            <Badge tone="success">
              <Layers className="h-3 w-3" />
              Shared Context: {sharedDocCount} Bulk Doc{sharedDocCount === 1 ? '' : 's'}
            </Badge>
          </div>
          <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
            Interactive Mastery Tutor
          </h1>
          <p className="mt-1 text-sm text-[#A5A6AD]">
            Each topic runs its own independent tutor targeting your quiz weak spots, while sharing
            knowledge across all your bulk-uploaded notes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={selectedTopicId}
            onChange={(e) => handleTopicChange(e.target.value)}
            aria-label="Select topic tutor"
            className="h-9 max-w-xs rounded-xl border border-white/10 bg-[#171A20] px-3 text-xs text-[#F5F2EA]"
          >
            {topics.length === 0 ? (
              <option value="">No segregated topics yet</option>
            ) : (
              topics.map((t) => (
                <option key={t.topic_id} value={t.topic_id}>
                  {t.subject_name} — {t.topic_name}
                  {t.tutor_status === 'completed'
                    ? ' (Mastered)'
                    : t.tutor_status === 'active'
                      ? ' (Active Session)'
                      : t.latest_quiz_score !== null
                        ? ` (Quiz: ${t.latest_quiz_score}%)`
                        : ''}
                </option>
              ))
            )}
          </select>

          {(starting || submitting) && <KillAiButton onKill={handleKillAi} label="Kill AI" />}

          {sessionData?.session_id && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => handleStartTutor({ forceNew: true })}
              isLoading={starting}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Restart Topic Tutor
            </Button>
          )}
        </div>
      </motion.div>

      {errorMsg && (
        <Card className="border-[#E46D6D]/40 bg-[#E46D6D]/10">
          <div className="flex items-start gap-2.5 text-xs text-[#E46D6D]">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{errorMsg}</span>
          </div>
        </Card>
      )}

      {/* No topics yet */}
      {!loadingTopics && topics.length === 0 ? (
        <Card goldGlow className="py-12 text-center space-y-3">
          <BookOpen className="mx-auto h-10 w-10 text-[#C9A45C]" />
          <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
            Upload &amp; Segregate Notes First
          </h2>
          <p className="mx-auto max-w-md text-xs text-[#A5A6AD]">
            Upload your study materials in bulk in My Library and run Gemini analysis so each topic
            gets its own summary, quiz, and independent Agentic Tutor.
          </p>
          <Link to="/library" className="inline-block pt-2">
            <Button size="sm">Go to My Library</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Main Interactive Agentic Tutor Panel */}
          <Card goldGlow className="lg:col-span-2 flex flex-col min-h-[560px]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3">
              <div className="flex items-center gap-2 text-xs">
                <BookOpen className="h-4 w-4 text-[#C9A45C]" />
                <span className="text-[#A5A6AD]">Topic Tutor:</span>
                <span className="font-semibold text-[#E5C985]">{activeTopicTitle}</span>
              </div>
              {sessionData?.status === 'active' && sessionData.current_concept && (
                <Badge tone="gold">
                  <Target className="h-3 w-3" />
                  Focusing on: {sessionData.current_concept}
                </Badge>
              )}
              {sessionData?.status === 'completed' && (
                <Badge tone="success">
                  <CheckCircle2 className="h-3 w-3" />
                  All Weak Concepts Mastered
                </Badge>
              )}
            </div>

            {/* Concept Mastery Tracker Strip */}
            {conceptProgressList.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2 border-b border-white/[0.06] pb-3">
                {conceptProgressList.map((cp) => {
                  const isCurrent =
                    sessionData?.status === 'active' && sessionData.current_concept === cp.concept;
                  return (
                    <div
                      key={cp.concept}
                      className={`rounded-xl border px-3 py-1.5 text-[11px] ${cp.status === 'mastered'
                        ? 'border-[#56B98A]/40 bg-[#56B98A]/10 text-[#56B98A]'
                        : isCurrent
                          ? 'border-[#C9A45C] bg-[#C9A45C]/15 text-[#E5C985]'
                          : 'border-white/10 bg-[#0B0C0F]/70 text-[#A5A6AD]'
                        }`}
                    >
                      <span className="font-semibold">{cp.concept}</span>
                      <span className="ml-1.5 opacity-80">
                        • {cp.mastery_score}% ({cp.consecutive_passes}/2)
                      </span>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Main Content Area */}
            <div ref={chatContainerRef} className="flex-1 space-y-4 overflow-y-auto py-4 max-h-[460px] pr-1">
              {loadingSession ? (
                <div className="space-y-3">
                  <Skeleton className="h-24 w-full" />
                  <Skeleton className="h-32 w-full" />
                </div>
              ) : !sessionData ? null : sessionData.status === 'no_quiz' ? (
                <div className="py-8 text-center space-y-4">
                  <ClipboardCheck className="mx-auto h-10 w-10 text-[#C9A45C]" />
                  <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
                    Take the Topic Quiz First
                  </h2>
                  <p className="mx-auto max-w-md text-xs leading-relaxed text-[#A5A6AD]">
                    {sessionData.message}
                  </p>
                  <div className="flex flex-wrap justify-center gap-3 pt-1">
                    <Link to={`/assessments?topicId=${encodeURIComponent(selectedTopicId)}`}>
                      <Button size="sm">
                        <ClipboardCheck className="h-4 w-4" />
                        Take Topic Quiz
                      </Button>
                    </Link>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => handleStartTutor({ practiceAll: true })}
                      isLoading={starting}
                    >
                      <Sparkles className="h-4 w-4 text-[#C9A45C]" />
                      Start Guided Concept Practice
                    </Button>
                  </div>
                </div>
              ) : sessionData.status === 'ready' || sessionData.status === 'all_mastered' ? (
                <div className="space-y-4">
                  <div className="rounded-2xl border border-[#C9A45C]/30 bg-[#C9A45C]/5 p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-xs font-semibold text-[#E5C985]">
                          Latest Quiz Analysis — {sessionData.topic_name}
                        </p>
                        <p className="mt-1 text-xs text-[#A5A6AD]">
                          Score:{' '}
                          <span className="font-semibold text-[#F5F2EA]">
                            {sessionData.latest_quiz_score ?? 0}%
                          </span>{' '}
                          • Weak concepts detected:{' '}
                          <span className="font-semibold text-[#E5AD55]">
                            {sessionData.weak_concepts.length}
                          </span>
                        </p>
                      </div>
                      {sessionData.status === 'ready' ? (
                        <Button
                          size="sm"
                          onClick={() => handleStartTutor()}
                          isLoading={starting}
                        >
                          <Sparkles className="h-4 w-4" />
                          Start Mastery Tutoring
                        </Button>
                      ) : (
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            onClick={() => handleStartTutor({ practiceAll: true })}
                            isLoading={starting}
                          >
                            Practice Concepts Anyway
                          </Button>
                          <Link to={`/assessments?topicId=${encodeURIComponent(selectedTopicId)}`}>
                            <Button variant="secondary" size="sm">
                              Retake Quiz
                            </Button>
                          </Link>
                        </div>
                      )}
                    </div>

                    {sessionData.weak_concepts.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {sessionData.weak_concepts.map((wc) => (
                          <Badge key={wc} tone="warning">
                            {wc}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>

                  {sessionData.failed_questions.length > 0 && (
                    <div className="space-y-2">
                      <p className="text-xs font-semibold text-[#A5A6AD]">
                        Failed Questions Your Tutor Will Teach:
                      </p>
                      {sessionData.failed_questions.map((fq, idx) => (
                        <div
                          key={idx}
                          className="rounded-xl border border-white/10 bg-[#0B0C0F]/70 p-3 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-[#F5F2EA]">{fq.question}</span>
                            <Badge tone="neutral">{fq.concept}</Badge>
                          </div>
                          <p className="text-[#E46D6D]">Your answer: {fq.student_answer}</p>
                          <p className="text-[#56B98A]">Correct: {fq.correct_answer}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <>
                  {/* Render LangGraph tutoring history */}
                  {(sessionData.history ?? []).map((entry, idx) => {
                    if (entry.type === 'tutor_turn') {
                      return (
                        <div key={`turn-${idx}`} className="space-y-2.5 mr-4">
                          <div className="rounded-2xl border border-white/10 bg-[#0B0C0F]/85 p-4 text-xs leading-relaxed text-[#F5F2EA]/95">
                            <div className="mb-2 flex items-center justify-between">
                              <span className="font-semibold text-[#E5C985]">
                                Agentic Tutor • {entry.concept}
                              </span>
                              <Badge tone="success">Grounded in Topic &amp; Bulk Notes</Badge>
                            </div>
                            <MarkdownText content={entry.tutor_message} />
                          </div>
                          {entry.question && (
                            <div className="rounded-2xl border border-[#C9A45C]/40 bg-[#C9A45C]/10 p-4 text-xs">
                              <p className="font-semibold text-[#E5C985] mb-1">
                                Verification Question ({entry.concept})
                              </p>
                              <MarkdownText content={entry.question} className="text-[#F5F2EA]" />
                            </div>
                          )}
                        </div>
                      );
                    }

                    if (entry.type === 'student_answer') {
                      const ev = entry.evaluation;
                      return (
                        <div key={`ans-${idx}`} className="space-y-2">
                          <div className="ml-8 rounded-2xl border border-[#C9A45C]/30 bg-[#C9A45C]/15 p-3.5 text-xs text-[#F5F2EA]">
                            <p className="mb-1 font-semibold text-[#E5C985]">Your Answer</p>
                            <p className="whitespace-pre-wrap">{entry.student_answer}</p>
                          </div>
                          {ev && (
                            <div className="mr-8 rounded-xl border border-white/10 bg-[#12141A] p-3 text-xs space-y-1">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="inline-flex items-center gap-1.5 font-semibold">
                                  {ev.is_correct ? (
                                    <CheckCircle2 className="h-3.5 w-3.5 text-[#56B98A]" />
                                  ) : (
                                    <XCircle className="h-3.5 w-3.5 text-[#E46D6D]" />
                                  )}
                                  Understanding Score: {ev.understanding_score}/100
                                </span>
                                <Badge
                                  tone={
                                    entry.concept_status === 'mastered'
                                      ? 'success'
                                      : entry.concept_status === 'practicing'
                                        ? 'gold'
                                        : 'warning'
                                  }
                                >
                                  {entry.concept}: {entry.mastery_score}% ({entry.concept_status})
                                </Badge>
                              </div>
                              {ev.misconception && (
                                <div className="text-[#E5AD55]">
                                  <span className="font-semibold">Misconception detected: </span>
                                  <MarkdownText content={ev.misconception} className="inline" />
                                </div>
                              )}
                              {ev.feedback && <MarkdownText content={ev.feedback} className="text-[#A5A6AD]" />}
                            </div>
                          )}
                        </div>
                      );
                    }

                    if (entry.type === 'session_completed') {
                      return (
                        <div
                          key={`done-${idx}`}
                          className="rounded-2xl border border-[#56B98A]/40 bg-[#56B98A]/10 p-4 text-xs text-[#F5F2EA]"
                        >
                          <div className="flex items-center gap-2 font-semibold text-[#56B98A]">
                            <Award className="h-4 w-4" />
                            Session Completed
                          </div>
                          <MarkdownText content={entry.tutor_message} className="mt-1" />
                        </div>
                      );
                    }

                    return null;
                  })}

                  {/* Interleaved Clarifying Q&A */}
                  {clarifyEntries.map((m, idx) => (
                    <div
                      key={`clarify-${idx}`}
                      className={`rounded-2xl p-3.5 text-xs leading-relaxed ${m.type === 'clarify_user'
                        ? 'ml-8 bg-[#C9A45C]/15 border border-[#C9A45C]/30 text-[#F5F2EA]'
                        : 'mr-8 bg-[#0B0C0F]/80 border border-white/10 text-[#F5F2EA]/90'
                        }`}
                    >
                      <div className="mb-1 flex items-center justify-between">
                        <span className="font-semibold text-[#E5C985]">
                          {m.type === 'clarify_user' ? 'Your Doubt' : 'Tutor Clarification'}
                        </span>
                        {m.type === 'clarify_tutor' && (
                          <Badge tone={m.from_uploaded_material ? 'success' : 'neutral'}>
                            {m.from_uploaded_material ? 'From Uploaded Material' : 'General AI'}
                          </Badge>
                        )}
                      </div>
                      <MarkdownText content={m.content} />
                    </div>
                  ))}

                  {/* Final Mastery Report */}
                  {sessionData.status === 'completed' && sessionData.report && (
                    <div className="rounded-2xl border border-[#C9A45C]/40 bg-[#0B0C0F]/90 p-5 space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-xs font-semibold text-[#E5C985]">
                            Mastery Improvement Report
                          </p>
                          <p className="text-xs text-[#A5A6AD]">
                            Initial Avg: {sessionData.report.average_initial_accuracy}% → Post-Tutor
                            Mastery: {sessionData.report.average_mastery}% (
                            {sessionData.report.average_improvement >= 0 ? '+' : ''}
                            {sessionData.report.average_improvement}%)
                          </p>
                        </div>
                        <Badge tone="success">
                          {sessionData.report.mastered_count}/{sessionData.report.total_concepts}{' '}
                          Mastered
                        </Badge>
                      </div>

                      <div className="space-y-2">
                        {sessionData.report.concepts.map((c) => (
                          <div
                            key={c.concept}
                            className="rounded-xl border border-white/10 bg-[#12141A] p-3 text-xs space-y-1.5"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-[#F5F2EA]">{c.concept}</span>
                              <span className="text-[#56B98A]">
                                {c.initial_accuracy}% → {c.mastery_score}% ({c.attempts} attempts)
                              </span>
                            </div>
                            <ProgressBar value={c.mastery_score} />
                          </div>
                        ))}
                      </div>

                      <div className="flex flex-wrap gap-2">
                        <Link to={`/assessments?topicId=${encodeURIComponent(selectedTopicId)}`}>
                          <Button size="sm">
                            <ClipboardCheck className="h-3.5 w-3.5" />
                            Retake Topic Quiz
                          </Button>
                        </Link>
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => handleStartTutor({ forceNew: true })}
                          isLoading={starting}
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Practice Again
                        </Button>
                      </div>
                    </div>
                  )}

                  {submitting && (
                    <div className="mr-8 flex items-center justify-between gap-2 rounded-2xl border border-[#C9A45C]/30 bg-[#0B0C0F]/80 p-3.5 text-xs text-[#E5C985]">
                      <div className="flex items-center gap-2">
                        <Sparkles className="h-4 w-4 animate-pulse" />
                        <span>
                          {inputMode === 'answer'
                            ? 'Evaluating your answer and preparing the next step...'
                            : 'Searching your topic and bulk notes...'}
                        </span>
                      </div>
                      <KillAiButton onKill={handleKillAi} label="Kill AI" />
                    </div>
                  )}
                </>
              )}
            </div>

            {/* Interactive Input Bar */}
            {selectedTopicId && (
              <div className="mt-auto border-t border-white/[0.06] pt-3 space-y-2">
                {sessionData?.status === 'active' && (
                  <div className="flex items-center gap-2 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setInputMode('answer')}
                      className={`rounded-lg px-2.5 py-1 font-medium cursor-pointer transition-colors ${inputMode === 'answer'
                        ? 'bg-[#C9A45C]/20 text-[#E5C985] border border-[#C9A45C]/40'
                        : 'text-[#A5A6AD] hover:text-[#F5F2EA]'
                        }`}
                    >
                      Answer Verification Question
                    </button>
                    <button
                      type="button"
                      onClick={() => setInputMode('clarify')}
                      className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 font-medium cursor-pointer transition-colors ${inputMode === 'clarify'
                        ? 'bg-[#C9A45C]/20 text-[#E5C985] border border-[#C9A45C]/40'
                        : 'text-[#A5A6AD] hover:text-[#F5F2EA]'
                        }`}
                    >
                      <HelpCircle className="h-3 w-3" />
                      Ask a Doubt (No Score Impact)
                    </button>
                    {clarifyEntries.length > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          setClarifyEntries([]);
                          persistDoubtsCache(selectedTopicId, []);
                        }}
                        className="ml-auto text-[#A5A6AD] hover:text-[#E46D6D] cursor-pointer"
                      >
                        Clear Doubts
                      </button>
                    )}
                  </div>
                )}

                <form onSubmit={handleSubmit} className="flex gap-2">
                  <input
                    type="text"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    placeholder={
                      inputMode === 'answer' && sessionData?.status === 'active'
                        ? 'Type your answer to the verification question...'
                        : `Ask anything about ${activeTopicTitle}...`
                    }
                    disabled={!user || submitting}
                    className="h-10 flex-1 rounded-xl border border-white/10 bg-[#0B0C0F] px-3.5 text-sm text-[#F5F2EA] focus:border-[#C9A45C]/60 focus:outline-none"
                  />
                  <Button type="submit" isLoading={submitting} disabled={!user || !input.trim()}>
                    <Send className="h-4 w-4" />
                  </Button>
                </form>
              </div>
            )}
          </Card>

          {/* Right Sidebar: Shared Context, Failed Questions & Video Lessons */}
          <div className="space-y-6">
            {/* Shared Bulk Context Panel */}
            <Card className="space-y-3">
              <div className="flex items-center gap-2">
                <MessageSquareText className="h-4 w-4 text-[#C9A45C]" />
                <h2 className="font-display text-xl font-semibold text-[#F5F2EA]">
                  Shared Bulk Context
                </h2>
              </div>
              <p className="text-xs text-[#A5A6AD]">
                Every topic tutor shares context across all{' '}
                <span className="text-[#E5C985] font-semibold">{sharedDocCount}</span> uploaded study
                documents while focusing on <span className="text-[#F5F2EA]">{activeTopicTitle}</span>.
              </p>

              {sessionData?.topic_sources && sessionData.topic_sources.length > 0 && (
                <div className="space-y-1.5">
                  <p className="text-[11px] font-semibold text-[#E5C985]">Topic Sources</p>
                  {sessionData.topic_sources.slice(0, 4).map((src, i) => (
                    <div
                      key={i}
                      className="flex items-center gap-2 rounded-lg border border-white/[0.06] bg-[#0B0C0F]/70 px-2.5 py-1.5 text-[11px] text-[#56B98A]"
                    >
                      <FileText className="h-3 w-3 shrink-0" />
                      <span className="truncate">{src.document_name}</span>
                      {src.source_page && <span className="shrink-0">p.{src.source_page}</span>}
                      {src.source_slide && <span className="shrink-0">s.{src.source_slide}</span>}
                    </div>
                  ))}
                </div>
              )}

              {sharedDocs.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  <p className="text-[11px] font-semibold text-[#A5A6AD]">
                    All Bulk Uploaded Notes
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {sharedDocs.slice(0, 6).map((d) => (
                      <Badge key={d.id} tone="neutral">
                        {d.file_name}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
            </Card>

            {/* YouTube Video Recommendations */}
            <Card className="space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <PlayCircle className="h-5 w-5 text-[#E46D6D]" />
                  <h2 className="font-display text-xl font-semibold text-[#F5F2EA]">
                    Video Lessons
                  </h2>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleSearchVideos}
                  isLoading={loadingVideos}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Find Videos
                </Button>
              </div>

              {activeVideoId && (
                <div className="aspect-video w-full overflow-hidden rounded-xl border border-white/10">
                  <iframe
                    title="YouTube video player"
                    src={`https://www.youtube.com/embed/${activeVideoId}`}
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                    allowFullScreen
                    className="h-full w-full"
                  />
                </div>
              )}

              {videoNotice && (
                <div className="flex items-start gap-2 rounded-xl border border-[#E5AD55]/30 bg-[#E5AD55]/10 p-3 text-xs text-[#E5AD55]">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{videoNotice}</span>
                </div>
              )}

              <div className="space-y-2.5">
                {videos.length === 0 ? (
                  <p className="text-xs text-[#A5A6AD]">
                    Click &ldquo;Find Videos&rdquo; to search YouTube for{' '}
                    <span className="text-[#E5C985]">{activeTopicTitle}</span>.
                  </p>
                ) : (
                  videos.map((v) => (
                    <button
                      key={v.id}
                      type="button"
                      onClick={() => setActiveVideoId(v.id)}
                      className={`flex w-full items-center gap-3 rounded-xl border p-2 text-left cursor-pointer transition-colors ${activeVideoId === v.id
                        ? 'border-[#C9A45C] bg-[#C9A45C]/10'
                        : 'border-white/10 bg-[#0B0C0F]/60 hover:border-white/25'
                        }`}
                    >
                      {v.thumbnail && (
                        <img
                          src={v.thumbnail}
                          alt={v.title}
                          className="h-12 w-20 shrink-0 rounded-lg object-cover"
                        />
                      )}
                      <div className="min-w-0">
                        <p className="line-clamp-2 text-xs font-medium text-[#F5F2EA]">{v.title}</p>
                        <p className="mt-0.5 truncate text-[11px] text-[#A5A6AD]">
                          {v.channelTitle}
                        </p>
                      </div>
                    </button>
                  ))
                )}
              </div>
            </Card>
          </div>
        </div>
      )}
    </motion.div>
  );
}