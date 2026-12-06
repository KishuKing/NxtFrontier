import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  Loader2,
  PenTool,
  RotateCcw,
  Sparkles,
  Trophy,
} from 'lucide-react';
import {
  SmartDiagramCanvas,
  type SmartDiagramCanvasHandle,
} from '../components/diagram/SmartDiagramCanvas';
import { useAuth } from '../contexts/AuthContext';
import {
  api,
  type DiagramEvaluationResult,
  type DiagramSubjectHierarchy,
  type TopicDiagram,
} from '../lib/api';

type Stage = 'browse' | 'practice' | 'results';

export function DiagramPracticePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canvasRef = useRef<SmartDiagramCanvasHandle | null>(null);

  const [hierarchy, setHierarchy] = useState<DiagramSubjectHierarchy[]>([]);
  const [loadingTopics, setLoadingTopics] = useState(true);
  const [selectedSubjectId, setSelectedSubjectId] = useState('');
  const [selectedModuleId, setSelectedModuleId] = useState('');
  const [selectedTopicId, setSelectedTopicId] = useState('');

  const [moduleDiagrams, setModuleDiagrams] = useState<TopicDiagram[]>([]);
  const [loadingDiagrams, setLoadingDiagrams] = useState(false);

  const [stage, setStage] = useState<Stage>('browse');
  const [attemptId, setAttemptId] = useState<string | undefined>(undefined);
  const [guidedMode, setGuidedMode] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [submittedImage, setSubmittedImage] = useState('');
  const [evaluation, setEvaluation] = useState<DiagramEvaluationResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoadingTopics(true);
    api
      .getDiagramTopics(user?.id)
      .then((res) => {
        if (!active) return;
        setHierarchy(res.subjects);
        if (res.subjects.length > 0) {
          const firstSubj = res.subjects[0];
          setSelectedSubjectId(firstSubj.id);
          if (firstSubj.modules.length > 0) {
            const firstMod = firstSubj.modules[0];
            setSelectedModuleId(firstMod.id);
            if (firstMod.topics.length > 0) {
              setSelectedTopicId(firstMod.topics[0].id);
            }
          }
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'Failed to load topics');
      })
      .finally(() => {
        if (active) setLoadingTopics(false);
      });
    return () => {
      active = false;
    };
  }, [user?.id]);

  const currentSubject = useMemo(
    () => hierarchy.find((s) => s.id === selectedSubjectId) || null,
    [hierarchy, selectedSubjectId],
  );

  const currentModule = useMemo(
    () => currentSubject?.modules.find((m) => m.id === selectedModuleId) || null,
    [currentSubject, selectedModuleId],
  );

  useEffect(() => {
    if (!selectedModuleId) {
      setModuleDiagrams([]);
      return;
    }
    let active = true;
    setLoadingDiagrams(true);
    api
      .getModuleDiagrams(selectedModuleId, user?.id)
      .then((res) => {
        if (!active) return;
        setModuleDiagrams(res.diagrams);
        if (res.diagrams.length > 0 && !res.diagrams.some((d) => d.topic_id === selectedTopicId)) {
          setSelectedTopicId(res.diagrams[0].topic_id);
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'Failed to fetch module diagrams');
      })
      .finally(() => {
        if (active) setLoadingDiagrams(false);
      });
    return () => {
      active = false;
    };
  }, [selectedModuleId, user?.id]);

  const selectedDiagram = useMemo(
    () => moduleDiagrams.find((d) => d.topic_id === selectedTopicId) || moduleDiagrams[0] || null,
    [moduleDiagrams, selectedTopicId],
  );

  const handleStartPractice = async () => {
    if (!selectedDiagram) return;
    setError(null);
    setGuidedMode(false);
    setEvaluation(null);
    try {
      const res = await api.startDiagramPractice({
        user_id: user?.id,
        topic_id: selectedDiagram.topic_id,
        reference_diagram_id: selectedDiagram.id,
        reference_diagram: selectedDiagram,
      });
      setAttemptId(res.attempt_id);
      setStage('practice');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to start practice');
    }
  };

  const handleEvaluate = async () => {
    if (!selectedDiagram || !canvasRef.current) return;
    const png = canvasRef.current.exportPng();
    const strokes = canvasRef.current.getStrokes();
    setSubmittedImage(png);
    setEvaluating(true);
    setError(null);
    try {
      const res = await api.evaluateDiagram({
        user_id: user?.id,
        attempt_id: attemptId,
        topic_id: selectedDiagram.topic_id,
        reference_diagram: selectedDiagram,
        image_base64: png,
        strokes,
      });
      setEvaluation(res);
      setStage('results');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Evaluation failed');
    } finally {
      setEvaluating(false);
    }
  };

  if (loadingTopics) {
    return (
      <div className="flex h-64 items-center justify-center p-6 text-slate-400">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-indigo-400" />
        Loading your learning hierarchy...
      </div>
    );
  }

  return (
    <div className="space-y-6 p-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2.5 text-2xl font-bold text-white">
            <PenTool className="h-6 w-6 text-indigo-400" />
            AI Diagram Practice & Evaluation
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Select a module, inspect verified educational diagrams, draw from recall, and get 5-criterion AI grading.
          </p>
        </div>
        {stage !== 'browse' && (
          <button
            onClick={() => setStage('browse')}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-white/10"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Module Diagrams
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Stage 1: Browse & Select */}
      {stage === 'browse' && (
        <>
          {/* Cascading Subject -> Module -> Topic Selector */}
          <div className="grid grid-cols-1 gap-3 rounded-2xl border border-white/10 bg-white/5 p-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">Subject</label>
              <select
                value={selectedSubjectId}
                onChange={(e) => {
                  const sid = e.target.value;
                  setSelectedSubjectId(sid);
                  const subj = hierarchy.find((s) => s.id === sid);
                  const firstMod = subj?.modules[0];
                  setSelectedModuleId(firstMod?.id || '');
                  setSelectedTopicId(firstMod?.topics[0]?.id || '');
                }}
                className="w-full rounded-lg border border-white/10 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                {hierarchy.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">Module</label>
              <select
                value={selectedModuleId}
                onChange={(e) => {
                  const mid = e.target.value;
                  setSelectedModuleId(mid);
                  const mod = currentSubject?.modules.find((m) => m.id === mid);
                  setSelectedTopicId(mod?.topics[0]?.id || '');
                }}
                className="w-full rounded-lg border border-white/10 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                {(currentSubject?.modules || []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.title}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">Topic</label>
              <select
                value={selectedTopicId}
                onChange={(e) => setSelectedTopicId(e.target.value)}
                className="w-full rounded-lg border border-white/10 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                {(currentModule?.topics || []).map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Module Topic Diagrams Grid */}
          {loadingDiagrams ? (
            <div className="flex h-48 items-center justify-center rounded-2xl border border-white/10 bg-white/5 text-sm text-slate-400">
              <Loader2 className="mr-2 h-5 w-5 animate-spin text-indigo-400" />
              Fetching & verifying educational diagrams for this module...
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:col-span-2">
                {moduleDiagrams.map((diag) => (
                  <div
                    key={diag.topic_id}
                    onClick={() => setSelectedTopicId(diag.topic_id)}
                    className={`cursor-pointer overflow-hidden rounded-2xl border transition ${
                      selectedDiagram?.topic_id === diag.topic_id
                        ? 'border-indigo-400 bg-indigo-500/10'
                        : 'border-white/10 bg-white/5 hover:border-white/25'
                    }`}
                  >
                    <div className="flex h-36 items-center justify-center bg-slate-950/80 p-2">
                      {diag.image_url ? (
                        <img
                          src={diag.image_url}
                          alt={diag.title}
                          className="max-h-full max-w-full object-contain"
                        />
                      ) : (
                        <span className="text-xs text-slate-500">No verified image</span>
                      )}
                    </div>
                    <div className="p-3.5">
                      <span className="text-[11px] font-medium uppercase tracking-wider text-indigo-300">
                        {diag.category}
                      </span>
                      <h3 className="mt-0.5 line-clamp-1 text-sm font-semibold text-white">
                        {diag.topic_title}
                      </h3>
                      <p className="mt-1 line-clamp-2 text-xs text-slate-400">{diag.description}</p>
                    </div>
                  </div>
                ))}
              </div>

              {/* Selected Diagram Preview */}
              <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
                {selectedDiagram ? (
                  <div className="space-y-4">
                    <div>
                      <span className="text-xs font-medium text-indigo-300">Selected Diagram</span>
                      <h2 className="mt-0.5 text-lg font-bold text-white">{selectedDiagram.title}</h2>
                    </div>

                    {selectedDiagram.image_url && (
                      <div className="overflow-hidden rounded-xl border border-white/10 bg-slate-950 p-2">
                        <img
                          src={selectedDiagram.image_url}
                          alt={selectedDiagram.title}
                          className="mx-auto max-h-56 object-contain"
                        />
                      </div>
                    )}

                    <p className="text-xs text-slate-300">{selectedDiagram.description}</p>

                    {selectedDiagram.components.length > 0 && (
                      <div>
                        <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                          Key Components
                        </h4>
                        <div className="flex flex-wrap gap-1.5">
                          {selectedDiagram.components.map((c) => (
                            <span
                              key={c}
                              className="rounded-md border border-white/10 bg-slate-900/70 px-2 py-0.5 text-xs text-slate-200"
                            >
                              {c}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Attribution */}
                    {selectedDiagram.source_title && (
                      <div className="rounded-xl border border-white/10 bg-slate-900/60 p-3 text-[11px] text-slate-400">
                        <div>Source: {selectedDiagram.source_title}</div>
                        <div>Author: {selectedDiagram.author}</div>
                        <div className="flex items-center gap-1.5">
                          <span>License: {selectedDiagram.license}</span>
                          {selectedDiagram.license_unclear && (
                            <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                              Verify License
                            </span>
                          )}
                        </div>
                        {selectedDiagram.external_source_url && (
                          <a
                            href={selectedDiagram.external_source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-1 inline-flex items-center gap-1 text-indigo-400 hover:underline"
                          >
                            View Original <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                    )}

                    <button
                      onClick={handleStartPractice}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500"
                    >
                      <PenTool className="h-4 w-4" />
                      Start Practice Diagram
                    </button>
                  </div>
                ) : (
                  <p className="text-sm text-slate-400">Select a topic diagram to preview.</p>
                )}
              </div>
            </div>
          )}
        </>
      )}

      {/* Stage 2: Practice Mode (Recall / Guided) */}
      {stage === 'practice' && selectedDiagram && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-white/5 p-4">
            <div>
              <span className="text-xs font-medium text-indigo-300">
                {guidedMode ? 'Guided Mode (Reference Visible)' : 'Recall Mode (Reference Hidden)'}
              </span>
              <h2 className="text-lg font-bold text-white">{selectedDiagram.topic_title}</h2>
            </div>
            <div className="flex items-center gap-2.5">
              <button
                onClick={() => setGuidedMode((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-slate-900/70 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-white/10"
              >
                {guidedMode ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                {guidedMode ? 'Hide Reference' : 'Reveal Reference (Guided Mode)'}
              </button>
              <button
                disabled={evaluating}
                onClick={handleEvaluate}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                {evaluating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Evaluating...
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    Submit for AI Evaluation
                  </>
                )}
              </button>
            </div>
          </div>

          <div className={`grid grid-cols-1 gap-6 ${guidedMode ? 'lg:grid-cols-3' : ''}`}>
            <div className={guidedMode ? 'lg:col-span-2' : ''}>
              <SmartDiagramCanvas ref={canvasRef} />
            </div>

            {guidedMode && (
              <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                <h3 className="mb-2 text-sm font-semibold text-white">Reference Diagram</h3>
                {selectedDiagram.image_url && (
                  <img
                    src={selectedDiagram.image_url}
                    alt={selectedDiagram.title}
                    className="mb-3 max-h-64 w-full rounded-xl bg-slate-950 object-contain p-2"
                  />
                )}
                <p className="text-xs text-slate-300">{selectedDiagram.description}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Stage 3: Results View */}
      {stage === 'results' && evaluation && selectedDiagram && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-2xl border border-indigo-500/30 bg-indigo-500/10 p-5">
              <div className="text-xs font-medium uppercase tracking-wider text-indigo-300">
                Overall Match
              </div>
              <div className="mt-1 text-3xl font-bold text-white">{evaluation.score}%</div>
            </div>
            <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/10 p-5">
              <div className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-emerald-300">
                <Trophy className="h-4 w-4" /> XP Earned
              </div>
              <div className="mt-1 text-3xl font-bold text-emerald-300">+{evaluation.xp_earned} XP</div>
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
                AI Summary
              </div>
              <p className="mt-1 text-sm text-slate-200">{evaluation.summary}</p>
            </div>
          </div>

          {/* 5 Weighted Criteria */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {(
              [
                { key: 'components', label: 'Components (30%)' },
                { key: 'connections', label: 'Connections (25%)' },
                { key: 'labels', label: 'Labels (20%)' },
                { key: 'arrow_directions', label: 'Arrows (15%)' },
                { key: 'structure', label: 'Structure (10%)' },
              ] as const
            ).map(({ key, label }) => (
              <div key={key} className="rounded-xl border border-white/10 bg-white/5 p-3.5 text-center">
                <div className="text-[11px] text-slate-400">{label}</div>
                <div className="mt-1 text-xl font-bold text-white">{evaluation.criteria[key]}%</div>
              </div>
            ))}
          </div>

          {/* Side-by-side comparison */}
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <h3 className="mb-2 text-sm font-semibold text-white">Reference Diagram</h3>
              {selectedDiagram.image_url ? (
                <img
                  src={selectedDiagram.image_url}
                  alt={selectedDiagram.title}
                  className="max-h-72 w-full rounded-xl bg-slate-950 object-contain p-2"
                />
              ) : (
                <p className="text-xs text-slate-400">No reference image</p>
              )}
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <h3 className="mb-2 text-sm font-semibold text-white">Your Submitted Drawing</h3>
              <img
                src={submittedImage}
                alt="Submitted Diagram"
                className="max-h-72 w-full rounded-xl bg-[#090d16] object-contain p-2"
              />
            </div>
          </div>

          {/* Feedback Breakdown */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-2xl border border-emerald-500/20 bg-emerald-500/5 p-4">
              <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-300">
                <CheckCircle2 className="h-4 w-4" /> Correct Components
              </h4>
              <ul className="space-y-1 text-xs text-slate-200">
                {evaluation.correct_components.map((c) => (
                  <li key={c}>• {c}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-2xl border border-rose-500/20 bg-rose-500/5 p-4">
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-rose-300">
                Missing / Structural Issues
              </h4>
              <ul className="space-y-1 text-xs text-slate-200">
                {[...evaluation.missing_components, ...evaluation.structural_issues].map((m) => (
                  <li key={m}>• {m}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-2xl border border-indigo-500/20 bg-indigo-500/5 p-4">
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-indigo-300">
                Improvement Suggestions
              </h4>
              <ul className="space-y-1 text-xs text-slate-200">
                {evaluation.suggestions.map((s) => (
                  <li key={s}>• {s}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              onClick={handleStartPractice}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-500"
            >
              <RotateCcw className="h-4 w-4" />
              Practice Again
            </button>
            <button
              onClick={() => setStage('browse')}
              className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-4 py-2.5 text-sm font-medium text-slate-200 hover:bg-white/10"
            >
              Review Reference
            </button>
            <button
              onClick={() => navigate(`/learning-space/topics/${selectedDiagram.topic_id}`)}
              className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-4 py-2.5 text-sm font-medium text-slate-200 hover:bg-white/10"
            >
              Return to Topic
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
