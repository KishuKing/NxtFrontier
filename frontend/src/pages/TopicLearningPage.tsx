import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  FileText,
  Lightbulb,
  MessageSquareText,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { KillAiButton } from '../components/ui/KillAiButton';
import { MarkdownText } from '../components/ui/MarkdownText';
import { ProgressBar } from '../components/ui/ProgressBar';
import { Skeleton } from '../components/ui/Skeleton';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';

interface TopicLearningContent {
  topic_overview?: string;
  simple_explanation?: string;
  formal_definition?: string;
  types_and_classifications?: string[];
  working_mechanism?: string;
  step_by_step_explanation?: string[];
  examples?: string[];
  real_world_applications?: string[];
  advantages?: string[];
  limitations?: string[];
  important_points?: string[];
  important_exam_points?: string[];
  key_terminology?: string[];
  diagram_description?: string | null;
  general_ai_notes?: string | null;
}

interface SourceRef {
  id: string;
  document_id: string;
  document_name?: string;
  source_page: number | null;
  source_slide: number | null;
  excerpt: string | null;
}

export function TopicLearningPage() {
  const { topicId } = useParams<{ topicId: string }>();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [subject, setSubject] = useState<{ id: string; name: string } | null>(null);
  const [module, setModule] = useState<{ id: string; title: string } | null>(null);
  const [topic, setTopic] = useState<{
    id: string;
    title: string;
    description: string | null;
    difficulty: string | null;
    prerequisites?: string[];
    key_concepts?: string[];
  } | null>(null);
  const [subtopics, setSubtopics] = useState<string[]>([]);
  const [completedSubtopics, setCompletedSubtopics] = useState<string[]>([]);
  const abortControllerRef = useRef<AbortController | null>(null);
  const manualAbortRef = useRef(false);
  const [content, setContent] = useState<TopicLearningContent>({});
  const [modelUsed, setModelUsed] = useState<string | null>(null);
  const [sources, setSources] = useState<SourceRef[]>([]);
  const [prevId, setPrevId] = useState<string | null>(null);
  const [nextId, setNextId] = useState<string | null>(null);
  const [completed, setCompleted] = useState(false);
  const [scrollProgress, setScrollProgress] = useState(0);
  const [loading, setLoading] = useState(true);
  const [retrying, setRetrying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onScroll = () => {
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      setScrollProgress(docHeight > 0 ? Math.min(100, (window.scrollY / docHeight) * 100) : 0);
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const applyResponse = useCallback(
    (res: Awaited<ReturnType<typeof api.getTopicLearningPage>>) => {
      setSubject(res.subject as { id: string; name: string } | null);
      setModule(res.module as { id: string; title: string } | null);
      setTopic(
        res.topic as {
          id: string;
          title: string;
          description: string | null;
          difficulty: string | null;
          prerequisites?: string[];
          key_concepts?: string[];
        },
      );
      const tObj = res.topic as { prerequisites?: string[]; key_concepts?: string[] };
      const stList = (tObj?.prerequisites?.length ? tObj.prerequisites : tObj?.key_concepts) ?? [];
      setSubtopics(stList);
      const summary = res.summary as {
        summary_text?: string;
        content?: TopicLearningContent;
        generation_model?: string;
      } | null;
      setContent({
        simple_explanation: summary?.content?.simple_explanation || summary?.summary_text || '',
        ...(summary?.content ?? {}),
      });
      setModelUsed(summary?.generation_model ?? null);
      setSources((res.sources ?? []) as unknown as SourceRef[]);
      setPrevId(res.prev_topic_id);
      setNextId(res.next_topic_id);
      if (typeof res.completed === 'boolean') {
        setCompleted(res.completed);
      }
    },
    [],
  );

  const handleKillAi = () => {
    manualAbortRef.current = true;
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setLoading(false);
    setRetrying(false);
    setError('AI generation stopped manually by student. Click Retry Generation to try again.');
  };

  const loadTopic = useCallback(async () => {
    if (!user || !topicId) return;
    manualAbortRef.current = false;
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getTopicLearningPage(topicId, user.id, controller.signal);
      if (abortControllerRef.current !== controller) return;
      applyResponse(res);
      try {
        const prog = await api.getSubtopicProgress(topicId, user.id);
        setCompletedSubtopics(prog.completed_subtopics ?? []);
      } catch {
        const saved = window.localStorage.getItem(`learnsphere_subtopics_${user.id}_${topicId}`);
        if (saved) setCompletedSubtopics(JSON.parse(saved) as string[]);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        if (manualAbortRef.current) {
          setError('AI generation stopped manually by student.');
        }
        return;
      }
      setError(err instanceof Error ? err.message : 'Failed to load learning content.');
    } finally {
      if (abortControllerRef.current === controller) {
        setLoading(false);
      }
    }
  }, [topicId, user, applyResponse]);

  useEffect(() => {
    loadTopic();
    return () => {
      manualAbortRef.current = false;
      abortControllerRef.current?.abort();
    };
  }, [loadTopic]);

  const handleToggleSubtopic = async (subtopicTitle: string) => {
    if (!user || !topicId) return;
    const next = completedSubtopics.includes(subtopicTitle)
      ? completedSubtopics.filter((s) => s !== subtopicTitle)
      : [...completedSubtopics, subtopicTitle];
    setCompletedSubtopics(next);
    if (subtopics.length > 0 && next.length === subtopics.length) {
      setCompleted(true);
    }
    window.localStorage.setItem(`learnsphere_subtopics_${user.id}_${topicId}`, JSON.stringify(next));
    try {
      await api.updateSubtopicProgress(topicId, user.id, next);
    } catch {
      // Keep local state even if sync fails transiently
    }
  };

  const handleRetryGeneration = async () => {
    if (!user || !topicId) return;
    manualAbortRef.current = false;
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    setRetrying(true);
    setError(null);
    try {
      const res = await api.regenerateTopicContent(topicId, user.id, controller.signal);
      if (abortControllerRef.current !== controller) return;
      applyResponse(res);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        if (manualAbortRef.current) {
          setError('AI generation stopped manually by student.');
        }
        return;
      }
      setError(err instanceof Error ? err.message : 'Failed to generate learning content.');
    } finally {
      if (abortControllerRef.current === controller) {
        setRetrying(false);
      }
    }
  };

  const handleMarkCompleted = async () => {
    if (!user || !topicId) return;
    await api.markTopicComplete(topicId, user.id);
    setCompleted(true);
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <Card goldGlow className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Sparkles className="h-5 w-5 animate-pulse text-[#C9A45C]" />
            <div>
              <p className="text-sm font-semibold text-[#F5F2EA]">
                Preparing Your Complete Topic Learning Page...
              </p>
              <p className="text-xs text-[#A5A6AD]">
                Loading cached theory or generating structured explanations from your uploaded notes.
              </p>
            </div>
          </div>
          <KillAiButton onKill={handleKillAi} label="Kill AI" />
        </Card>
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (error || !topic) {
    return (
      <Card className="mx-auto max-w-3xl space-y-4">
        <p className="text-sm text-[#E46D6D]">{error ?? 'Topic not found.'}</p>
        <div className="flex gap-2.5">
          <Button size="sm" onClick={handleRetryGeneration} isLoading={retrying}>
            <RefreshCw className="h-3.5 w-3.5" />
            Retry Generation
          </Button>
          <Link to="/learning-space">
            <Button variant="secondary" size="sm">
              Back to My Learning
            </Button>
          </Link>
        </div>
      </Card>
    );
  }

  const keyPoints = content.important_points ?? content.important_exam_points ?? [];

  return (
    <div className="mx-auto max-w-4xl space-y-6 pb-16">
      <div className="fixed top-16 left-0 right-0 z-10 h-0.5 bg-white/5">
        <div
          className="h-full bg-gradient-to-r from-[#C9A45C] to-[#E5C985] transition-all duration-150"
          style={{ width: `${scrollProgress}%` }}
        />
      </div>

      {/* Hierarchy Breadcrumb */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-[#A5A6AD]">
          <Link to="/learning-space" className="hover:text-[#E5C985]">
            My Learning
          </Link>
          {subject && (
            <>
              <ChevronRight className="h-3.5 w-3.5" />
              <Link to={`/learning-space/subjects/${subject.id}`} className="hover:text-[#E5C985]">
                {subject.name}
              </Link>
            </>
          )}
          {module && (
            <>
              <ChevronRight className="h-3.5 w-3.5" />
              <Link to={`/learning-space/modules/${module.id}`} className="hover:text-[#E5C985]">
                {module.title}
              </Link>
            </>
          )}
        </div>
      </div>

      {/* Header & Topic Overview */}
      <Card goldGlow>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="gold">
            <BookOpen className="h-3 w-3" />
            Topic Learning Page
          </Badge>
          <Badge tone="neutral">{topic.difficulty ?? 'medium'}</Badge>
          {modelUsed && <Badge tone="neutral">{modelUsed}</Badge>}
        </div>
        <h1 className="mt-3 font-display text-3xl sm:text-5xl font-semibold text-[#F5F2EA]">
          {topic.title}
        </h1>
        {(content.topic_overview || topic.description) && (
          <p className="mt-2.5 text-sm leading-relaxed text-[#A5A6AD]">
            {content.topic_overview || topic.description}
          </p>
        )}
      </Card>

      {/* Per Sub-Topic Progress Tracker */}
      {subtopics.length > 0 && (
        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-xl font-semibold text-[#E5C985]">
                Sub-Topic Progress Tracker
              </h2>
              <p className="text-xs text-[#A5A6AD]">
                Check off each sub-topic as you master it ({completedSubtopics.length}/{subtopics.length}{' '}
                completed)
              </p>
            </div>
            <Badge tone={completedSubtopics.length === subtopics.length ? 'success' : 'gold'}>
              {Math.round((completedSubtopics.length / subtopics.length) * 100)}%
            </Badge>
          </div>
          <ProgressBar value={(completedSubtopics.length / subtopics.length) * 100} />
          <div className="grid gap-2 sm:grid-cols-2">
            {subtopics.map((st) => {
              const checked = completedSubtopics.includes(st);
              return (
                <button
                  key={st}
                  type="button"
                  onClick={() => handleToggleSubtopic(st)}
                  className={`flex items-center gap-2.5 rounded-xl border px-3 py-2 text-left text-xs cursor-pointer transition-colors ${checked
                      ? 'border-[#56B98A]/40 bg-[#56B98A]/10 text-[#56B98A]'
                      : 'border-white/10 bg-[#0B0C0F]/70 text-[#F5F2EA] hover:border-[#C9A45C]/40'
                    }`}
                >
                  <CheckCircle2
                    className={`h-4 w-4 shrink-0 ${checked ? 'text-[#56B98A]' : 'text-[#A5A6AD]/40'}`}
                  />
                  <span className={checked ? 'line-through opacity-90' : ''}>{st}</span>
                </button>
              );
            })}
          </div>
        </Card>
      )}

      {content.simple_explanation && (
        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
            Simple Explanation
          </h2>
          <MarkdownText
            content={content.simple_explanation}
            className="mt-3 text-sm leading-7 text-[#F5F2EA]/90"
          />
        </Card>
      )}

      {content.formal_definition && (
        <Card className="border-l-2 border-l-[#C9A45C]">
          <h2 className="font-display text-2xl font-semibold text-[#E5C985]">Formal Definition</h2>
          <MarkdownText
            content={content.formal_definition}
            className="mt-2.5 text-sm leading-relaxed text-[#F5F2EA]"
          />
        </Card>
      )}

      {content.types_and_classifications && content.types_and_classifications.length > 0 && (
        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
            Types &amp; Classifications
          </h2>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2">
            {content.types_and_classifications.map((item, i) => (
              <li
                key={i}
                className="rounded-xl border border-white/[0.07] bg-[#0B0C0F]/70 px-3.5 py-2.5 text-xs text-[#F5F2EA]"
              >
                {item}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {(content.working_mechanism ||
        (content.step_by_step_explanation && content.step_by_step_explanation.length > 0)) && (
          <Card>
            {content.working_mechanism && (
              <div>
                <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
                  Working &amp; Mechanism
                </h2>
                <MarkdownText
                  content={content.working_mechanism}
                  className="mt-2.5 text-sm leading-7 text-[#F5F2EA]/90"
                />
              </div>
            )}

            {content.step_by_step_explanation && content.step_by_step_explanation.length > 0 && (
              <div className={content.working_mechanism ? 'mt-6 pt-5 border-t border-white/[0.06]' : ''}>
                <h3 className="font-display text-xl font-semibold text-[#E5C985]">
                  Step-by-Step Explanation
                </h3>
                <ol className="mt-3 space-y-2.5">
                  {content.step_by_step_explanation.map((step, i) => (
                    <li
                      key={i}
                      className="flex gap-3 rounded-xl border border-white/[0.07] bg-[#0B0C0F]/70 p-3 text-xs text-[#F5F2EA]"
                    >
                      <span className="font-mono font-semibold text-[#C9A45C]">
                        {String(i + 1).padStart(2, '0')}
                      </span>
                      <span className="leading-relaxed">{step}</span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </Card>
        )}

      {((content.examples && content.examples.length > 0) ||
        (content.real_world_applications && content.real_world_applications.length > 0)) && (
          <div className="grid gap-5 md:grid-cols-2">
            {content.examples && content.examples.length > 0 && (
              <Card>
                <h2 className="font-display text-2xl font-semibold text-[#E5C985]">Examples</h2>
                <ul className="mt-3 space-y-2">
                  {content.examples.map((ex, i) => (
                    <li
                      key={i}
                      className="rounded-xl border border-white/[0.07] bg-[#0B0C0F]/70 p-3 text-xs text-[#A5A6AD]"
                    >
                      {ex}
                    </li>
                  ))}
                </ul>
              </Card>
            )}

            {content.real_world_applications && content.real_world_applications.length > 0 && (
              <Card>
                <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
                  Real-World Applications
                </h2>
                <ul className="mt-3 space-y-2">
                  {content.real_world_applications.map((app, i) => (
                    <li
                      key={i}
                      className="rounded-xl border border-white/[0.07] bg-[#0B0C0F]/70 p-3 text-xs text-[#A5A6AD]"
                    >
                      {app}
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        )}

      {((content.advantages && content.advantages.length > 0) ||
        (content.limitations && content.limitations.length > 0)) && (
          <div className="grid gap-5 md:grid-cols-2">
            <Card>
              <h2 className="font-display text-2xl font-semibold text-[#56B98A]">Advantages</h2>
              <ul className="mt-3 space-y-2">
                {(content.advantages ?? []).map((adv, i) => (
                  <li key={i} className="text-xs text-[#F5F2EA]/90">
                    • {adv}
                  </li>
                ))}
              </ul>
            </Card>

            <Card>
              <h2 className="font-display text-2xl font-semibold text-[#E5AD55]">Limitations</h2>
              <ul className="mt-3 space-y-2">
                {(content.limitations ?? []).map((lim, i) => (
                  <li key={i} className="text-xs text-[#F5F2EA]/90">
                    • {lim}
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        )}

      {keyPoints.length > 0 && (
        <Card goldGlow>
          <div className="flex items-center gap-2">
            <Lightbulb className="h-5 w-5 text-[#E5C985]" />
            <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
              Important Points
            </h2>
          </div>
          <ul className="mt-3 space-y-2">
            {keyPoints.map((pt, i) => (
              <li
                key={i}
                className="rounded-xl border border-[#C9A45C]/25 bg-[#C9A45C]/5 px-3.5 py-2.5 text-xs text-[#F5F2EA]"
              >
                {pt}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {content.key_terminology && content.key_terminology.length > 0 && (
        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#E5C985]">Key Terminology</h2>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2">
            {content.key_terminology.map((term, i) => (
              <li
                key={i}
                className="rounded-xl border border-white/[0.07] bg-[#0B0C0F]/70 px-3.5 py-2.5 text-xs text-[#F5F2EA]"
              >
                {term}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {content.diagram_description && (
        <Card>
          <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
            Relevant Diagrams from Notes
          </h2>
          <p className="mt-2.5 text-xs leading-relaxed text-[#A5A6AD]">
            {content.diagram_description}
          </p>
        </Card>
      )}

      {content.general_ai_notes && (
        <Card>
          <Badge tone="neutral">Additional General AI Context</Badge>
          <p className="mt-2.5 text-xs leading-relaxed text-[#A5A6AD]">
            {content.general_ai_notes}
          </p>
        </Card>
      )}

      {/* Original Source References */}
      <Card>
        <h2 className="font-display text-2xl font-semibold text-[#E5C985]">
          Source References
        </h2>
        <div className="mt-3 space-y-2.5">
          {sources.length === 0 ? (
            <p className="text-xs text-[#A5A6AD]">No source citations recorded for this topic.</p>
          ) : (
            sources.map((src) => (
              <div
                key={src.id}
                className="rounded-xl border border-white/[0.07] bg-[#0B0C0F]/80 p-3 text-xs"
              >
                <div className="flex flex-wrap items-center gap-2 font-mono text-[#56B98A]">
                  <FileText className="h-3.5 w-3.5" />
                  <span>{src.document_name ?? src.document_id}</span>
                  {src.source_page && <span>• Page {src.source_page}</span>}
                  {src.source_slide && <span>• Slide {src.source_slide}</span>}
                </div>
                {src.excerpt && <p className="mt-1.5 text-[#A5A6AD] line-clamp-3">{src.excerpt}</p>}
              </div>
            ))
          )}
        </div>
      </Card>

      {/* Bottom Navigation: Previous, Next, Mark as Completed, Take Topic Test */}
      <Card className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {prevId && (
            <Link to={`/learning-space/topics/${prevId}`}>
              <Button variant="secondary" size="sm">
                <ArrowLeft className="h-3.5 w-3.5" />
                Previous Topic
              </Button>
            </Link>
          )}
          {nextId && (
            <Link to={`/learning-space/topics/${nextId}`}>
              <Button variant="secondary" size="sm">
                Next Topic
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={completed ? 'secondary' : 'primary'}
            size="sm"
            onClick={handleMarkCompleted}
          >
            <CheckCircle2 className={`h-3.5 w-3.5 ${completed ? 'text-[#56B98A]' : ''}`} />
            {completed ? 'Completed' : 'Mark as Completed'}
          </Button>
          <Button
            size="sm"
            onClick={() => navigate(`/assessments?topicId=${topic.id}`)}
          >
            <ClipboardCheck className="h-3.5 w-3.5" />
            Take Topic Test
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => navigate(`/tutor?topicId=${topic.id}`)}
          >
            <MessageSquareText className="h-3.5 w-3.5 text-[#C9A45C]" />
            Open Topic Tutor
          </Button>
        </div>
      </Card>
    </div>
  );
}