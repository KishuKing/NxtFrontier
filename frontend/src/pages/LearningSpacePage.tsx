import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  FileText,
  Layers,
  Search,
} from 'lucide-react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { ProgressBar } from '../components/ui/ProgressBar';
import { Skeleton } from '../components/ui/Skeleton';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import { staggerContainer, staggerItem } from '../lib/motion';
import { supabase } from '../lib/supabase';

interface SubjectCardData {
  id: string;
  name: string;
  description: string | null;
  module_count: number;
  topic_count: number;
  topic_ids: string[];
  created_at?: string;
}

interface ModuleCardData {
  id: string;
  title: string;
  description: string | null;
  topic_count: number;
  topic_ids: string[];
  created_at?: string;
}

interface TopicCardData {
  id: string;
  title: string;
  description: string | null;
  difficulty: string | null;
  source_count?: number;
  prerequisites?: string[];
  created_at?: string;
}

export function LearningSpacePage() {
  const { subjectId, moduleId } = useParams<{ subjectId?: string; moduleId?: string }>();
  const [searchParams] = useSearchParams();
  const documentId = searchParams.get('documentId') ?? '';
  const { user } = useAuth();
  const [selectedDocMeta, setSelectedDocMeta] = useState<{
    id: string;
    file_name: string;
    subject: string;
  } | null>(null);

  const [subjects, setSubjects] = useState<SubjectCardData[]>([]);
  const [activeSubject, setActiveSubject] = useState<{
    id: string;
    name: string;
    description: string | null;
  } | null>(null);
  const [modules, setModules] = useState<ModuleCardData[]>([]);
  const [activeModule, setActiveModule] = useState<{
    id: string;
    title: string;
    description: string | null;
  } | null>(null);
  const [topics, setTopics] = useState<TopicCardData[]>([]);
  const [masteryMap, setMasteryMap] = useState<
    Record<string, { status: string; mastery_score: number }>
  >({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Search, Filters & Sort
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'not_started' | 'in_progress' | 'completed'>('all');
  const [sortBy, setSortBy] = useState<'order' | 'title' | 'recent'>('order');

  const viewMode: 'subjects' | 'modules' | 'topics' | 'document' = documentId
    ? 'document'
    : moduleId
      ? 'topics'
      : subjectId
        ? 'modules'
        : 'subjects';

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    setError(null);

    const masteryPromise = supabase
      ? supabase
          .from('topic_mastery')
          .select('topic_id, status, mastery_score')
          .eq('user_id', user.id)
      : Promise.resolve({ data: [] });

    const dataPromise =
      viewMode === 'document' && documentId
        ? api.getDocumentLearning(documentId, user.id)
        : viewMode === 'topics' && moduleId
          ? api.getModuleTopics(moduleId, user.id)
          : viewMode === 'modules' && subjectId
            ? api.getSubjectModules(subjectId, user.id)
            : api.getLearningSpace(user.id);

    Promise.all([dataPromise, masteryPromise])
      .then(([res, masteryRes]) => {
        const mMap: Record<string, { status: string; mastery_score: number }> = {};
        (masteryRes.data ?? []).forEach(
          (row: { topic_id: string; status: string; mastery_score: number }) => {
            mMap[row.topic_id] = { status: row.status, mastery_score: row.mastery_score };
          },
        );
        setMasteryMap(mMap);

        if (viewMode === 'document') {
          const r = res as unknown as {
            document: { id: string; file_name: string; subject: string };
            topics: TopicCardData[];
          };
          setSelectedDocMeta(r.document);
          setActiveSubject(null);
          setActiveModule(null);
          setTopics(r.topics ?? []);
        } else if (viewMode === 'topics') {
          setSelectedDocMeta(null);
          const r = res as unknown as {
            subject: { id: string; name: string; description: string | null } | null;
            module: { id: string; title: string; description: string | null };
            topics: TopicCardData[];
          };
          setActiveSubject(r.subject);
          setActiveModule(r.module);
          setTopics(r.topics ?? []);
        } else if (viewMode === 'modules') {
          const r = res as unknown as {
            subject: { id: string; name: string; description: string | null };
            modules: ModuleCardData[];
            direct_topics?: TopicCardData[];
          };
          setActiveSubject(r.subject);
          setActiveModule(null);
          setModules(r.modules ?? []);
          setTopics(r.direct_topics ?? []);
        } else {
          const r = res as unknown as { subjects: SubjectCardData[] };
          setActiveSubject(null);
          setActiveModule(null);
          setSubjects(r.subjects ?? []);
        }
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to load My Learning.');
      })
      .finally(() => setLoading(false));
  }, [user, viewMode, subjectId, moduleId, documentId]);

  const computeCompletion = (topicIds: string[]) => {
    if (!topicIds.length) return 0;
    const totalScore = topicIds.reduce((sum, id) => {
      const entry = masteryMap[id];
      if (!entry) return sum;
      if (entry.status === 'completed' || entry.status === 'mastered') {
        return sum + 100;
      }
      return sum + Math.max(0, Math.min(100, Number(entry.mastery_score ?? 0)));
    }, 0);
    return Math.round(totalScore / topicIds.length);
  };

  const getTopicStatus = (topicId: string): 'not_started' | 'in_progress' | 'completed' => {
    const st = masteryMap[topicId]?.status;
    if (st === 'completed' || st === 'mastered') return 'completed';
    if (st === 'in_progress' || st === 'learning') return 'in_progress';
    return 'not_started';
  };

  const filteredSubjects = useMemo(() => {
    const q = searchQuery.toLowerCase();
    const list = subjects.filter(
      (s) =>
        s.name.toLowerCase().includes(q) || (s.description ?? '').toLowerCase().includes(q),
    );
    if (sortBy === 'title') return [...list].sort((a, b) => a.name.localeCompare(b.name));
    if (sortBy === 'recent')
      return [...list].sort((a, b) => (b.created_at ?? '').localeCompare(a.created_at ?? ''));
    return list;
  }, [subjects, searchQuery, sortBy]);

  const filteredModules = useMemo(() => {
    const q = searchQuery.toLowerCase();
    const list = modules.filter(
      (m) =>
        m.title.toLowerCase().includes(q) || (m.description ?? '').toLowerCase().includes(q),
    );
    if (sortBy === 'title') return [...list].sort((a, b) => a.title.localeCompare(b.title));
    if (sortBy === 'recent')
      return [...list].sort((a, b) => (b.created_at ?? '').localeCompare(a.created_at ?? ''));
    return list;
  }, [modules, searchQuery, sortBy]);

  const filteredTopics = useMemo(() => {
    const q = searchQuery.toLowerCase();
    const list = topics.filter((t) => {
      const matchesQ =
        t.title.toLowerCase().includes(q) || (t.description ?? '').toLowerCase().includes(q);
      const st = getTopicStatus(t.id);
      const matchesStatus = statusFilter === 'all' || st === statusFilter;
      return matchesQ && matchesStatus;
    });
    if (sortBy === 'title') return [...list].sort((a, b) => a.title.localeCompare(b.title));
    if (sortBy === 'recent')
      return [...list].sort((a, b) => (b.created_at ?? '').localeCompare(a.created_at ?? ''));
    return list;
  }, [topics, searchQuery, statusFilter, sortBy, masteryMap]);

  const showDirectTopics = viewMode === 'modules' && modules.length === 0 && topics.length > 0;

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      {/* Breadcrumb & Header */}
      <motion.div variants={staggerItem} className="space-y-2">
        <div className="flex flex-wrap items-center gap-2 text-xs text-[#A5A6AD]">
          <Link to="/learning-space" className="hover:text-[#E5C985]">
            My Learning
          </Link>
          {activeSubject && (
            <>
              <ChevronRight className="h-3.5 w-3.5" />
              <Link
                to={`/learning-space/subjects/${activeSubject.id}`}
                className="hover:text-[#E5C985]"
              >
                {activeSubject.name}
              </Link>
            </>
          )}
          {activeModule && (
            <>
              <ChevronRight className="h-3.5 w-3.5" />
              <span className="text-[#E5C985]">{activeModule.title}</span>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <Badge tone="gold">
              {viewMode === 'document'
                ? 'Per-File Learning'
                : viewMode === 'subjects'
                  ? 'Subject Cards'
                  : showDirectTopics || viewMode === 'topics'
                    ? 'Topic Cards'
                    : 'Module Cards'}
            </Badge>
            <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
              {viewMode === 'document'
                ? selectedDocMeta?.file_name ?? 'File Learning'
                : viewMode === 'topics'
                  ? activeModule?.title ?? 'Module Topics'
                  : viewMode === 'modules'
                    ? activeSubject?.name ?? 'Subject Modules'
                    : 'My Learning'}
            </h1>
            <p className="mt-1 text-sm text-[#A5A6AD]">
              {viewMode === 'document'
                ? 'Topics extracted specifically from this uploaded file.'
                : viewMode === 'topics' || showDirectTopics
                  ? 'Click any topic card to open its AI-generated learning page.'
                  : viewMode === 'modules'
                    ? activeSubject?.description || 'Select a module to explore its topics.'
                    : 'AI-organized subjects synthesized from your uploaded study material.'}
            </p>
          </div>

          <div className="flex gap-2.5">
            {viewMode === 'document' && (
              <Link to="/learning-space">
                <Button variant="secondary" size="sm">
                  <ArrowLeft className="h-3.5 w-3.5" />
                  All Subjects
                </Button>
              </Link>
            )}
            {viewMode === 'topics' && activeSubject && (
              <Link to={`/learning-space/subjects/${activeSubject.id}`}>
                <Button variant="secondary" size="sm">
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Back to Modules
                </Button>
              </Link>
            )}
            {viewMode === 'modules' && (
              <Link to="/learning-space">
                <Button variant="secondary" size="sm">
                  <ArrowLeft className="h-3.5 w-3.5" />
                  All Subjects
                </Button>
              </Link>
            )}
            <Link to="/library">
              <Button variant="secondary" size="sm">
                My Library
              </Button>
            </Link>
          </div>
        </div>
      </motion.div>

      {/* Search, Filters & Sort */}
      <motion.div variants={staggerItem} className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#A5A6AD]" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search subjects, modules, or topics..."
            className="h-9 w-full rounded-xl border border-white/10 bg-[#121419] pl-9 pr-3 text-xs text-[#F5F2EA] focus:border-[#C9A45C]/50 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(viewMode === 'topics' || showDirectTopics) && (
            <select
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as 'all' | 'not_started' | 'in_progress' | 'completed')
              }
              aria-label="Filter by completion status"
              className="h-9 rounded-xl border border-white/10 bg-[#121419] px-3 text-xs text-[#F5F2EA]"
            >
              <option value="all">All Statuses</option>
              <option value="not_started">Not Started</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
            </select>
          )}

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as 'order' | 'title' | 'recent')}
            aria-label="Sort items"
            className="h-9 rounded-xl border border-white/10 bg-[#121419] px-3 text-xs text-[#F5F2EA]"
          >
            <option value="order">Default Order</option>
            <option value="title">Alphabetical</option>
            <option value="recent">Recently Added</option>
          </select>
        </div>
      </motion.div>

      {error && (
        <Card>
          <p className="text-xs text-[#E46D6D]">{error}</p>
        </Card>
      )}

      {loading ? (
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
        </div>
      ) : viewMode === 'subjects' ? (
        filteredSubjects.length === 0 ? (
          <Card goldGlow className="py-12 text-center">
            <BookOpen className="mx-auto h-10 w-10 text-[#C9A45C]" />
            <h2 className="mt-4 font-display text-2xl font-semibold text-[#F5F2EA]">
              No Subjects Found
            </h2>
            <p className="mx-auto mt-1.5 max-w-md text-xs text-[#A5A6AD]">
              Upload your documents in My Library and click &ldquo;Analyze Uploaded Notes&rdquo; to
              automatically generate Subject, Module, and Topic cards.
            </p>
            <Link to="/library" className="mt-5 inline-block">
              <Button size="sm">
                Go to My Library
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </Card>
        ) : (
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {filteredSubjects.map((subj) => (
              <Link key={subj.id} to={`/learning-space/subjects/${subj.id}`}>
                <Card hoverable goldGlow className="h-full flex flex-col justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge tone="gold">{subj.module_count} Modules</Badge>
                      <Badge tone="neutral">{subj.topic_count} Topics</Badge>
                    </div>
                    <h2 className="mt-3 font-display text-2xl font-semibold text-[#F5F2EA]">
                      {subj.name}
                    </h2>
                    {subj.description && (
                      <p className="mt-1.5 line-clamp-2 text-xs text-[#A5A6AD]">
                        {subj.description}
                      </p>
                    )}
                  </div>
                  <div className="mt-5 space-y-2">
                    <ProgressBar value={computeCompletion(subj.topic_ids)} label="Completion" />
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-[#E5C985]">
                      Open Modules <ArrowRight className="h-3.5 w-3.5" />
                    </span>
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )
      ) : viewMode === 'modules' && !showDirectTopics ? (
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {filteredModules.map((mod) => (
            <Link key={mod.id} to={`/learning-space/modules/${mod.id}`}>
              <Card hoverable className="h-full flex flex-col justify-between">
                <div>
                  <div className="flex items-center gap-2 text-xs text-[#C9A45C]">
                    <Layers className="h-4 w-4" />
                    <span>{mod.topic_count} Topics</span>
                  </div>
                  <h2 className="mt-2.5 font-display text-2xl font-semibold text-[#F5F2EA]">
                    {mod.title}
                  </h2>
                  {mod.description && (
                    <p className="mt-1.5 line-clamp-2 text-xs text-[#A5A6AD]">{mod.description}</p>
                  )}
                </div>
                <div className="mt-5 space-y-2">
                  <ProgressBar value={computeCompletion(mod.topic_ids)} label="Module Progress" />
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-[#E5C985]">
                    Explore Topics <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {filteredTopics.map((topic) => {
            const st = getTopicStatus(topic.id);
            return (
              <Link key={topic.id} to={`/learning-space/topics/${topic.id}`}>
                <Card hoverable className="h-full flex flex-col justify-between">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h2 className="font-display text-2xl font-semibold text-[#F5F2EA]">
                        {topic.title}
                      </h2>
                      {st === 'completed' ? (
                        <CheckCircle2 className="h-5 w-5 shrink-0 text-[#56B98A]" />
                      ) : (
                        <Badge tone="neutral">{topic.difficulty ?? 'medium'}</Badge>
                      )}
                    </div>
                    {topic.description && (
                      <p className="mt-1.5 text-xs text-[#A5A6AD] leading-relaxed">
                        {topic.description}
                      </p>
                    )}
                    {topic.prerequisites && topic.prerequisites.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {topic.prerequisites.slice(0, 4).map((sub, i) => (
                          <Badge key={i} tone="neutral">
                            {sub}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3 text-xs">
                    <span className="inline-flex items-center gap-1.5 text-[#A5A6AD]">
                      <FileText className="h-3.5 w-3.5 text-[#C9A45C]" />
                      {topic.source_count ?? 0} source ref(s)
                      {masteryMap[topic.id] && (
                        <span className="text-[#56B98A]">
                          • {Math.round(masteryMap[topic.id].mastery_score ?? 0)}%
                        </span>
                      )}
                    </span>
                    <span className="font-medium text-[#E5C985]">Open Topic Page →</span>
                  </div>
                </Card>
              </Link>
            );
          })}
        </div>
      )}
    </motion.div>
  );
}
