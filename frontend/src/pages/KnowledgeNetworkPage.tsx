import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  Compass,
  FileText,
  GitBranch,
  LayoutGrid,
  Link2,
  List,
  Lock,
  Network,
  RotateCcw,
  Search,
  Sparkles,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import {
  api,
  type KnowledgeEdge,
  type KnowledgeNetworkResponse,
  type KnowledgeNode,
} from '../lib/api';

const SUBJECT_COLORS = [
  '#6366f1', // indigo
  '#0ea5e9', // sky
  '#10b981', // emerald
  '#f59e0b', // amber
  '#ec4899', // pink
  '#8b5cf6', // violet
];

const STATUS_STYLES: Record<
  KnowledgeNode['status'],
  { label: string; badgeClass: string; ring: string; fill: string; selectedFill: string }
> = {
  mastered: {
    label: 'Mastered',
    badgeClass: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
    ring: '#10b981',
    fill: '#064e3b',
    selectedFill: '#065f46',
  },
  learning: {
    label: 'Learning',
    badgeClass: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
    ring: '#f59e0b',
    fill: '#0f172a',
    selectedFill: '#1e1b4b',
  },
  weak: {
    label: 'Weak Area',
    badgeClass: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
    ring: '#f43f5e',
    fill: '#1f1018',
    selectedFill: '#3b0f21',
  },
  locked: {
    label: 'Locked',
    badgeClass: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
    ring: '#475569',
    fill: '#0b1120',
    selectedFill: '#1e293b',
  },
  available: {
    label: 'Ready to Start',
    badgeClass: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
    ring: '#6366f1',
    fill: '#0f172a',
    selectedFill: '#1e1b4b',
  },
};

export function KnowledgeNetworkPage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [data, setData] = useState<KnowledgeNetworkResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [viewMode, setViewMode] = useState<'graph' | 'list'>('graph');
  const [selectedSubject, setSelectedSubject] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [showPrerequisites, setShowPrerequisites] = useState(true);
  const [showRelated, setShowRelated] = useState(true);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  // Zoom & drag-to-pan state
  const [zoom, setZoom] = useState(1);
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const dragStateRef = useRef<{
    isDragging: boolean;
    startX: number;
    startY: number;
    scrollLeft: number;
    scrollTop: number;
  }>({ isDragging: false, startX: 0, startY: 0, scrollLeft: 0, scrollTop: 0 });

  useEffect(() => {
    let active = true;
    const fetchNetwork = (showLoading: boolean) => {
      if (showLoading) setLoading(true);
      setError(null);

      api
        .getKnowledgeNetwork(user?.id)
        .then((res) => {
          if (!active) return;
          setData(res);
          if (res.nodes.length > 0 && !selectedNodeId) {
            const firstRec = res.recommendations[0]?.topic_id;
            setSelectedNodeId(firstRec || res.nodes[0].id);
          }
        })
        .catch((err: unknown) => {
          if (!active) return;
          setError(err instanceof Error ? err.message : 'Failed to load knowledge network');
        })
        .finally(() => {
          if (active && showLoading) setLoading(false);
        });
    };

    fetchNetwork(true);

    const onFocusOrVisible = () => {
      if (document.visibilityState === 'visible') {
        fetchNetwork(false);
      }
    };
    window.addEventListener('focus', onFocusOrVisible);
    document.addEventListener('visibilitychange', onFocusOrVisible);

    return () => {
      active = false;
      window.removeEventListener('focus', onFocusOrVisible);
      document.removeEventListener('visibilitychange', onFocusOrVisible);
    };
  }, [user?.id]);

  const subjectColorMap = useMemo(() => {
    const map: Record<string, string> = {};
    (data?.subjects || []).forEach((s, idx) => {
      map[s.id] = SUBJECT_COLORS[idx % SUBJECT_COLORS.length];
    });
    return map;
  }, [data?.subjects]);

  const filteredNodes = useMemo(() => {
    if (!data) return [];
    const q = searchQuery.trim().toLowerCase();
    return data.nodes.filter((n) => {
      if (selectedSubject !== 'all' && n.subject_id !== selectedSubject) return false;
      if (!q) return true;
      return (
        n.title.toLowerCase().includes(q) ||
        n.subject_title.toLowerCase().includes(q) ||
        n.module_title.toLowerCase().includes(q) ||
        n.source_documents.some((d) => d.name.toLowerCase().includes(q))
      );
    });
  }, [data, selectedSubject, searchQuery]);

  const filteredNodeIds = useMemo(
    () => new Set(filteredNodes.map((n) => n.id)),
    [filteredNodes],
  );

  const filteredEdges = useMemo(() => {
    if (!data) return [];
    return data.edges.filter((e) => {
      if (!filteredNodeIds.has(e.source) || !filteredNodeIds.has(e.target)) return false;
      if (e.type === 'prerequisite' && !showPrerequisites) return false;
      if (e.type === 'related' && !showRelated) return false;
      return true;
    });
  }, [data, filteredNodeIds, showPrerequisites, showRelated]);

  // Compute centered, full-size graph layout grouped by subject
  const layout = useMemo(() => {
    const bySubject: Record<string, KnowledgeNode[]> = {};
    filteredNodes.forEach((n) => {
      const key = n.subject_id || 'general';
      if (!bySubject[key]) bySubject[key] = [];
      bySubject[key].push(n);
    });

    const positions: Record<string, { x: number; y: number }> = {};
    const subjectKeys = Object.keys(bySubject);
    const colWidth = 220;
    const rowHeight = 130;
    const paddingX = 140;
    const paddingY = 90;

    const maxCols = Math.max(1, ...subjectKeys.map((k) => bySubject[k].length));
    const width = Math.max(820, paddingX * 2 + (maxCols - 1) * colWidth);
    const height = Math.max(440, paddingY * 2 + Math.max(0, subjectKeys.length - 1) * rowHeight);

    const totalRowsHeight = Math.max(0, subjectKeys.length - 1) * rowHeight;
    const startY = (height - totalRowsHeight) / 2;

    subjectKeys.forEach((sKey, rowIdx) => {
      const group = bySubject[sKey].sort((a, b) => a.sort_order - b.sort_order);
      const rowSpan = Math.max(0, group.length - 1) * colWidth;
      const startX = (width - rowSpan) / 2;
      group.forEach((node, colIdx) => {
        positions[node.id] = {
          x: startX + colIdx * colWidth,
          y: startY + rowIdx * rowHeight,
        };
      });
    });

    return { positions, width, height };
  }, [filteredNodes]);

  const selectedNode = useMemo(
    () => filteredNodes.find((n) => n.id === selectedNodeId) || filteredNodes[0] || null,
    [filteredNodes, selectedNodeId],
  );

  const selectedConnections = useMemo(() => {
    if (!selectedNode || !data) {
      return {
        prereqs: [] as KnowledgeNode[],
        unlocks: [] as KnowledgeNode[],
        related: [] as { node: KnowledgeNode; reason: string }[],
      };
    }
    const nodeById = new Map(data.nodes.map((n) => [n.id, n]));
    const prereqs: KnowledgeNode[] = [];
    const unlocks: KnowledgeNode[] = [];
    const related: { node: KnowledgeNode; reason: string }[] = [];

    data.edges.forEach((e: KnowledgeEdge) => {
      if (e.type === 'prerequisite') {
        if (e.target === selectedNode.id) {
          const src = nodeById.get(e.source);
          if (src) prereqs.push(src);
        } else if (e.source === selectedNode.id) {
          const tgt = nodeById.get(e.target);
          if (tgt) unlocks.push(tgt);
        }
      } else if (e.type === 'related') {
        if (e.source === selectedNode.id) {
          const tgt = nodeById.get(e.target);
          if (tgt) related.push({ node: tgt, reason: e.reason });
        } else if (e.target === selectedNode.id) {
          const src = nodeById.get(e.source);
          if (src) related.push({ node: src, reason: e.reason });
        }
      }
    });

    return { prereqs, unlocks, related };
  }, [selectedNode, data]);

  const groupedBySubject = useMemo(() => {
    const groups: Record<string, { subjectTitle: string; nodes: KnowledgeNode[] }> = {};
    filteredNodes.forEach((n) => {
      const key = n.subject_id || 'general';
      if (!groups[key]) groups[key] = { subjectTitle: n.subject_title, nodes: [] };
      groups[key].nodes.push(n);
    });
    return Object.values(groups);
  }, [filteredNodes]);

  if (loading) {
    return (
      <div className="space-y-6 p-6">
        <div className="h-8 w-64 animate-pulse rounded-lg bg-white/10" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-white/5" />
          ))}
        </div>
        <div className="h-[460px] animate-pulse rounded-2xl bg-white/5" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <div className="rounded-2xl border border-red-500/30 bg-red-500/10 p-6 text-red-300">
          <h2 className="text-lg font-semibold">Unable to load Knowledge Network</h2>
          <p className="mt-1 text-sm opacity-90">{error}</p>
        </div>
      </div>
    );
  }

  if (!data || data.nodes.length === 0) {
    return (
      <div className="p-6">
        <div className="flex flex-col items-center justify-center rounded-2xl border border-white/10 bg-white/5 p-12 text-center">
          <Network className="mb-4 h-12 w-12 text-indigo-400" />
          <h2 className="text-xl font-semibold text-white">Your Knowledge Network is Empty</h2>
          <p className="mt-2 max-w-md text-sm text-slate-400">
            Upload study materials in My Library to automatically transform your disconnected notes
            into an interconnected learning network.
          </p>
          <button
            onClick={() => navigate('/library')}
            className="mt-6 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500"
          >
            Go to My Library
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 p-6">
      {/* Header */}
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="flex items-center gap-2.5 text-2xl font-bold text-white">
            <Network className="h-6 w-6 text-indigo-400" />
            Connected Knowledge Network
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Your entire study material unified into one interconnected learning environment.
          </p>
        </div>

        <div className="inline-flex items-center rounded-xl border border-white/10 bg-white/5 p-1">
          <button
            onClick={() => setViewMode('graph')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              viewMode === 'graph'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            Graph View
          </button>
          <button
            onClick={() => setViewMode('list')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              viewMode === 'list'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <List className="h-3.5 w-3.5" />
            List View
          </button>
        </div>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Topics Mapped</p>
          <p className="mt-1 text-2xl font-bold text-white">{data.stats.total_topics}</p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Connections</p>
          <p className="mt-1 text-2xl font-bold text-indigo-400">{data.stats.total_connections}</p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Mastered</p>
          <p className="mt-1 text-2xl font-bold text-emerald-400">{data.stats.mastered_count}</p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Materials Linked</p>
          <p className="mt-1 text-2xl font-bold text-sky-400">{data.stats.documents_connected}</p>
        </div>
      </div>

      {/* Explainable Recommendations */}
      {data.recommendations.length > 0 && (
        <div className="rounded-2xl border border-indigo-500/20 bg-indigo-500/5 p-5">
          <div className="mb-3 flex items-center gap-2">
            <Compass className="h-5 w-5 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">What You Should Learn Next</h2>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {data.recommendations.slice(0, 3).map((rec) => (
              <div
                key={rec.topic_id}
                onClick={() => setSelectedNodeId(rec.topic_id)}
                className="cursor-pointer rounded-xl border border-white/10 bg-slate-900/70 p-4 transition hover:border-indigo-400/50"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-medium text-indigo-300">{rec.subject_title}</span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                      rec.ready
                        ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300'
                        : 'border-amber-500/30 bg-amber-500/15 text-amber-300'
                    }`}
                  >
                    {rec.ready ? 'Ready' : 'Prerequisites Pending'}
                  </span>
                </div>
                <h3 className="mt-1.5 font-semibold text-white">{rec.title}</h3>
                <p className="mt-1 text-xs text-slate-300">{rec.why || rec.reason}</p>
                {rec.how_it_connects && (
                  <p className="mt-1 text-[11px] text-indigo-300/80">{rec.how_it_connects}</p>
                )}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    navigate(`/learning-space/topics/${rec.topic_id}`);
                  }}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600/20 px-2.5 py-1 text-xs font-medium text-indigo-300 hover:bg-indigo-600/30"
                >
                  Start Learning <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Knowledge Gap Detection */}
      {data.knowledge_gaps && data.knowledge_gaps.length > 0 && (
        <div className="rounded-2xl border border-rose-500/20 bg-rose-500/5 p-4">
          <div className="mb-2.5 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-400" />
            <h2 className="text-sm font-semibold text-white">
              Knowledge Gaps Detected ({data.knowledge_gaps.length})
            </h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {data.knowledge_gaps.slice(0, 5).map((gap) => (
              <button
                key={`${gap.topic_id}-${gap.gap_type}`}
                onClick={() => setSelectedNodeId(gap.topic_id)}
                className="rounded-lg border border-rose-500/25 bg-slate-900/70 px-3 py-1.5 text-left text-xs transition hover:border-rose-400/60"
              >
                <span className="font-medium text-rose-200">{gap.title}</span>
                <span className="ml-2 text-slate-400">— {gap.message}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Controls */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-white/10 bg-white/5 p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search concepts, subjects, or source files..."
            className="w-full rounded-lg border border-white/10 bg-slate-900/80 py-2 pl-9 pr-3 text-sm text-white placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <select
          value={selectedSubject}
          onChange={(e) => setSelectedSubject(e.target.value)}
          className="rounded-lg border border-white/10 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
        >
          <option value="all">All Subjects</option>
          {data.subjects.map((s) => (
            <option key={s.id} value={s.id}>
              {s.title}
            </option>
          ))}
        </select>

        <button
          onClick={() => setShowPrerequisites((v) => !v)}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
            showPrerequisites
              ? 'border-indigo-500/40 bg-indigo-500/20 text-indigo-200'
              : 'border-white/10 bg-slate-900/60 text-slate-400'
          }`}
        >
          <GitBranch className="h-3.5 w-3.5" />
          Dependencies
        </button>

        <button
          onClick={() => setShowRelated((v) => !v)}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
            showRelated
              ? 'border-sky-500/40 bg-sky-500/20 text-sky-200'
              : 'border-white/10 bg-slate-900/60 text-slate-400'
          }`}
        >
          <Link2 className="h-3.5 w-3.5" />
          Cross-Material Links
        </button>
      </div>

      {/* Main Content: Graph or List + Inspector */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {viewMode === 'graph' ? (
          <div className="flex h-[560px] flex-col rounded-2xl border border-white/10 bg-gradient-to-br from-slate-950 via-slate-900/95 to-indigo-950/30 p-4 lg:col-span-2">
            {/* Legend + Zoom Controls */}
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-slate-400">
              <div className="flex flex-wrap items-center gap-3">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 shadow-[0_0_8px_#10b981]" />
                  Mastered
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-amber-500" />
                  Learning
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-rose-500" />
                  Weak
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-slate-500" />
                  Locked
                </span>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.15).toFixed(2)))}
                  title="Zoom Out"
                  className="rounded-md border border-white/10 bg-white/5 p-1 text-slate-300 hover:bg-white/10"
                >
                  <ZoomOut className="h-3.5 w-3.5" />
                </button>
                <span className="min-w-[40px] text-center text-slate-300">
                  {Math.round(zoom * 100)}%
                </span>
                <button
                  onClick={() => setZoom((z) => Math.min(1.6, +(z + 0.15).toFixed(2)))}
                  title="Zoom In"
                  className="rounded-md border border-white/10 bg-white/5 p-1 text-slate-300 hover:bg-white/10"
                >
                  <ZoomIn className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => setZoom(1)}
                  title="Reset Zoom"
                  className="rounded-md border border-white/10 bg-white/5 p-1 text-slate-300 hover:bg-white/10"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div
              ref={scrollContainerRef}
              onMouseDown={(e) => {
                if (!scrollContainerRef.current) return;
                dragStateRef.current = {
                  isDragging: true,
                  startX: e.pageX - scrollContainerRef.current.offsetLeft,
                  startY: e.pageY - scrollContainerRef.current.offsetTop,
                  scrollLeft: scrollContainerRef.current.scrollLeft,
                  scrollTop: scrollContainerRef.current.scrollTop,
                };
              }}
              onMouseLeave={() => {
                dragStateRef.current.isDragging = false;
              }}
              onMouseUp={() => {
                dragStateRef.current.isDragging = false;
              }}
              onMouseMove={(e) => {
                if (!dragStateRef.current.isDragging || !scrollContainerRef.current) return;
                e.preventDefault();
                const x = e.pageX - scrollContainerRef.current.offsetLeft;
                const y = e.pageY - scrollContainerRef.current.offsetTop;
                scrollContainerRef.current.scrollLeft =
                  dragStateRef.current.scrollLeft - (x - dragStateRef.current.startX);
                scrollContainerRef.current.scrollTop =
                  dragStateRef.current.scrollTop - (y - dragStateRef.current.startY);
              }}
              className="glass-scrollbar flex-1 cursor-grab overflow-auto rounded-xl border border-white/5 bg-slate-950/40 p-2 active:cursor-grabbing"
            >
              <style>{`
                .glass-scrollbar::-webkit-scrollbar {
                  width: 8px;
                  height: 8px;
                }
                .glass-scrollbar::-webkit-scrollbar-track {
                  background: rgba(255, 255, 255, 0.04);
                  border-radius: 9999px;
                  backdrop-filter: blur(8px);
                }
                .glass-scrollbar::-webkit-scrollbar-thumb {
                  background: rgba(148, 163, 184, 0.25);
                  border-radius: 9999px;
                  border: 1px solid rgba(255, 255, 255, 0.12);
                }
                .glass-scrollbar::-webkit-scrollbar-thumb:hover {
                  background: rgba(129, 140, 248, 0.45);
                }
                .glass-scrollbar::-webkit-scrollbar-corner {
                  background: transparent;
                }
              `}</style>
              <svg
                width={layout.width * zoom}
                height={layout.height * zoom}
                viewBox={`0 0 ${layout.width} ${layout.height}`}
                className="mx-auto block select-none"
              >
                <defs>
                  <marker
                    id="arrow-prereq"
                    viewBox="0 0 10 10"
                    refX="9"
                    refY="5"
                    markerWidth="6"
                    markerHeight="6"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1 L 10 5 L 0 9 z" fill="#818cf8" />
                  </marker>
                  <filter id="glow-green" x="-20%" y="-20%" width="140%" height="140%">
                    <feGaussianBlur stdDeviation="3" result="blur" />
                    <feComposite in="SourceGraphic" in2="blur" operator="over" />
                  </filter>
                </defs>

                {/* Edges */}
                {filteredEdges.map((edge) => {
                  const from = layout.positions[edge.source];
                  const to = layout.positions[edge.target];
                  if (!from || !to) return null;

                  const isHighlighted =
                    selectedNode &&
                    (edge.source === selectedNode.id || edge.target === selectedNode.id);

                  if (edge.type === 'prerequisite') {
                    const x1 = from.x + 76;
                    const y1 = from.y;
                    const x2 = to.x - 80;
                    const y2 = to.y;
                    const dx = Math.abs(x2 - x1) * 0.45;
                    return (
                      <path
                        key={edge.id}
                        d={`M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`}
                        fill="none"
                        stroke={isHighlighted ? '#a5b4fc' : '#6366f1'}
                        strokeWidth={isHighlighted ? 2.5 : 1.6}
                        strokeOpacity={isHighlighted ? 0.95 : 0.45}
                        markerEnd="url(#arrow-prereq)"
                      />
                    );
                  }

                  const midX = (from.x + to.x) / 2;
                  const midY = (from.y + to.y) / 2 - 42;
                  return (
                    <path
                      key={edge.id}
                      d={`M ${from.x} ${from.y} Q ${midX} ${midY} ${to.x} ${to.y}`}
                      fill="none"
                      stroke={isHighlighted ? '#38bdf8' : '#0ea5e9'}
                      strokeWidth={isHighlighted ? 2.2 : 1.3}
                      strokeDasharray="5 4"
                      strokeOpacity={isHighlighted ? 0.9 : 0.35}
                    />
                  );
                })}

                {/* Nodes */}
                {filteredNodes.map((node) => {
                  const pos = layout.positions[node.id];
                  if (!pos) return null;
                  const isSelected = selectedNode?.id === node.id;
                  const isCompleted = node.status === 'mastered';
                  const style = STATUS_STYLES[node.status];
                  const subjColor = subjectColorMap[node.subject_id || ''] || '#6366f1';

                  return (
                    <g
                      key={node.id}
                      transform={`translate(${pos.x}, ${pos.y})`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedNodeId(node.id);
                      }}
                      className="cursor-pointer"
                    >
                      <rect
                        x={-76}
                        y={-30}
                        width={152}
                        height={60}
                        rx={14}
                        fill={isSelected ? style.selectedFill : style.fill}
                        stroke={isSelected && !isCompleted ? '#a5b4fc' : style.ring}
                        strokeWidth={isSelected ? 2.5 : isCompleted ? 2 : 1.4}
                        strokeDasharray={node.status === 'locked' ? '4 3' : undefined}
                        filter={isCompleted ? 'url(#glow-green)' : undefined}
                      />
                      <circle cx={-58} cy={-13} r={4} fill={isCompleted ? '#34d399' : subjColor} />
                      <text
                        x={-48}
                        y={-9}
                        fill={isCompleted ? '#a7f3d0' : '#94a3b8'}
                        fontSize={10}
                        fontWeight={500}
                      >
                        {node.subject_title.slice(0, 16)}
                      </text>
                      <text
                        x={-62}
                        y={10}
                        fill={isCompleted ? '#ecfdf5' : '#f8fafc'}
                        fontSize={12}
                        fontWeight={600}
                      >
                        {node.title.length > 18 ? `${node.title.slice(0, 17)}…` : node.title}
                      </text>
                      {isCompleted && (
                        <text x={56} y={-9} fill="#34d399" fontSize={11} fontWeight={700}>
                          ✓
                        </text>
                      )}
                    </g>
                  );
                })}
              </svg>
            </div>
          </div>
        ) : (
          /* List View */
          <div className="space-y-4 lg:col-span-2">
            {groupedBySubject.map((group) => (
              <div
                key={group.subjectTitle}
                className="rounded-2xl border border-white/10 bg-white/5 p-4"
              >
                <h3 className="mb-3 text-sm font-semibold text-indigo-300">{group.subjectTitle}</h3>
                <div className="space-y-2">
                  {group.nodes.map((node) => {
                    const style = STATUS_STYLES[node.status];
                    return (
                      <div
                        key={node.id}
                        onClick={() => setSelectedNodeId(node.id)}
                        className={`flex cursor-pointer items-center justify-between rounded-xl border p-3 transition ${
                          selectedNode?.id === node.id
                            ? 'border-indigo-400/60 bg-indigo-500/10'
                            : 'border-white/10 bg-slate-900/60 hover:border-white/20'
                        }`}
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            {node.status === 'locked' && <Lock className="h-3.5 w-3.5 text-slate-400" />}
                            <span className="text-sm font-medium text-white">{node.title}</span>
                          </div>
                          <p className="mt-0.5 text-xs text-slate-400">
                            {node.module_title} · Mastery {node.mastery_score}%
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${style.badgeClass}`}
                          >
                            {style.label}
                          </span>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              navigate(`/learning-space/topics/${node.id}`);
                            }}
                            className="rounded-lg bg-indigo-600/20 px-2.5 py-1 text-xs font-medium text-indigo-300 hover:bg-indigo-600/30"
                          >
                            Start
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Selected Node Inspector */}
        <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
          {selectedNode ? (
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-xs font-medium text-indigo-300">
                    {selectedNode.subject_title} · {selectedNode.module_title}
                  </span>
                  <h3 className="mt-1 text-lg font-bold text-white">{selectedNode.title}</h3>
                </div>
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                    STATUS_STYLES[selectedNode.status].badgeClass
                  }`}
                >
                  {STATUS_STYLES[selectedNode.status].label}
                </span>
              </div>

              {selectedNode.description && (
                <p className="text-sm text-slate-300">{selectedNode.description}</p>
              )}

              <div className="flex items-center justify-between rounded-xl border border-white/10 bg-slate-900/60 px-3.5 py-2.5 text-xs">
                <span className="text-slate-400">Mastery: {selectedNode.mastery_score}%</span>
                <span className="capitalize text-slate-300">{selectedNode.difficulty}</span>
              </div>

              {selectedNode.source_documents.length > 0 && (
                <div>
                  <h4 className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    <FileText className="h-3.5 w-3.5" />
                    Source Study Materials
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedNode.source_documents.map((doc) => (
                      <span
                        key={doc.id}
                        className="rounded-md border border-white/10 bg-slate-900/80 px-2 py-1 text-xs text-slate-300"
                      >
                        {doc.name}
                        {doc.page ? ` (p. ${doc.page})` : doc.slide ? ` (Slide ${doc.slide})` : ''}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {selectedConnections.prereqs.length > 0 && (
                <div>
                  <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Depends On
                  </h4>
                  <div className="space-y-1">
                    {selectedConnections.prereqs.map((p) => (
                      <button
                        key={p.id}
                        onClick={() => setSelectedNodeId(p.id)}
                        className="block w-full rounded-lg border border-white/10 bg-slate-900/60 px-3 py-1.5 text-left text-xs text-slate-200 hover:border-indigo-400/50"
                      >
                        {p.title}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {selectedConnections.unlocks.length > 0 && (
                <div>
                  <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Unlocks Next
                  </h4>
                  <div className="space-y-1">
                    {selectedConnections.unlocks.map((u) => (
                      <button
                        key={u.id}
                        onClick={() => setSelectedNodeId(u.id)}
                        className="block w-full rounded-lg border border-white/10 bg-slate-900/60 px-3 py-1.5 text-left text-xs text-indigo-300 hover:border-indigo-400/50"
                      >
                        {u.title}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {selectedConnections.related.length > 0 && (
                <div>
                  <h4 className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    <Sparkles className="h-3.5 w-3.5 text-sky-400" />
                    Cross-Document Connections
                  </h4>
                  <div className="space-y-1.5">
                    {selectedConnections.related.map(({ node: rel, reason }) => (
                      <button
                        key={rel.id}
                        onClick={() => setSelectedNodeId(rel.id)}
                        className="block w-full rounded-lg border border-sky-500/20 bg-sky-500/5 px-3 py-1.5 text-left hover:border-sky-400/50"
                      >
                        <div className="text-xs font-medium text-sky-200">{rel.title}</div>
                        <div className="text-[11px] text-slate-400">{reason}</div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <button
                onClick={() => navigate(`/learning-space/topics/${selectedNode.id}`)}
                className="mt-2 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500"
              >
                <BookOpen className="h-4 w-4" />
                Start Learning
              </button>
            </div>
          ) : (
            <p className="text-sm text-slate-400">Select a topic node to inspect its connections.</p>
          )}
        </div>
      </div>
    </div>
  );
}
