import { supabase } from './supabase';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || 'http://localhost:8000';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export interface VideoResult {
  id: string;
  title: string;
  channelTitle: string;
  thumbnail: string;
}

async function request<T>(path: string, init?: RequestInit, baseUrl = API_BASE_URL): Promise<T> {
  const headers = new Headers(init?.headers);
  if (supabase) {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }
  }

  const res = await fetch(`${baseUrl}${path}`, { ...init, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || body.message || detail;
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

export const api = {
  baseUrl: API_BASE_URL,

  health: () => request<{ status: string; service: string }>('/health'),

  // Served by the site's own Netlify Function, which keeps the YouTube key server-side.
  searchVideos: (query: string) =>
    request<{ videos: VideoResult[] }>(
      `/api/video-search?q=${encodeURIComponent(query)}`,
      undefined,
      '',
    ),

  listDocuments: (userId: string) =>
    request<{ documents: Record<string, unknown>[] }>(
      `/api/documents?user_id=${encodeURIComponent(userId)}`,
    ),

  getDocument: (documentId: string, userId: string) =>
    request<{
      document: Record<string, unknown>;
      signed_url: string | null;
      chunks: Record<string, unknown>[];
    }>(`/api/documents/${encodeURIComponent(documentId)}?user_id=${encodeURIComponent(userId)}`),

  deleteDocument: (documentId: string, userId: string) =>
    request<{ deleted: boolean; document_id: string; file_name: string }>(
      `/api/documents/${encodeURIComponent(documentId)}?user_id=${encodeURIComponent(userId)}`,
      { method: 'DELETE' },
    ),

  getDocumentLearning: (documentId: string, userId: string) =>
    request<{
      document: { id: string; title: string; file_name: string; file_type: string; subject: string };
      topics: Record<string, unknown>[];
      modules: Record<string, unknown>[];
      subjects: Record<string, unknown>[];
    }>(`/api/documents/${encodeURIComponent(documentId)}/learning?user_id=${encodeURIComponent(userId)}`),

  uploadDocuments: (userId: string, files: File[], subject = 'General', instruction?: string) => {
    const form = new FormData();
    form.append('user_id', userId);
    form.append('subject', subject);
    if (instruction) form.append('instruction', instruction);
    files.forEach((f) => form.append('files', f));
    return request<{ uploaded_count: number; documents: Record<string, unknown>[] }>(
      '/api/documents/upload',
      { method: 'POST', body: form },
    );
  },

  processDocuments: (userId: string, documentIds?: string[], runAsync = true) =>
    request<Record<string, unknown>>('/api/jobs/process', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_id: userId,
        document_ids: documentIds ?? null,
        run_async: runAsync,
      }),
    }),

  getJobStatus: (jobId: string, userId: string) =>
    request<{ job: Record<string, unknown> }>(
      `/api/jobs/${encodeURIComponent(jobId)}?user_id=${encodeURIComponent(userId)}`,
    ),

  retryJob: (jobId: string, userId: string) =>
    request<Record<string, unknown>>(
      `/api/jobs/${encodeURIComponent(jobId)}/retry?user_id=${encodeURIComponent(userId)}`,
      { method: 'POST' },
    ),

  cancelJob: (jobId: string, userId: string) =>
    request<{ job_id: string; status: string; stage: string }>(
      `/api/jobs/${encodeURIComponent(jobId)}/cancel?user_id=${encodeURIComponent(userId)}`,
      { method: 'POST' },
    ),

  getLearningSpace: (userId: string) =>
    request<{ subjects: Record<string, unknown>[] }>(
      `/api/learning-space?user_id=${encodeURIComponent(userId)}`,
    ),

  getSubjectModules: (subjectId: string, userId: string) =>
    request<{
      subject: Record<string, unknown>;
      modules: Record<string, unknown>[];
      direct_topics?: Record<string, unknown>[];
    }>(`/api/learning-space/subjects/${encodeURIComponent(subjectId)}?user_id=${encodeURIComponent(userId)}`),

  getModuleTopics: (moduleId: string, userId: string) =>
    request<{
      subject: Record<string, unknown> | null;
      module: Record<string, unknown>;
      topics: Record<string, unknown>[];
    }>(`/api/learning-space/modules/${encodeURIComponent(moduleId)}?user_id=${encodeURIComponent(userId)}`),

  getTopicLearningPage: (topicId: string, userId: string, signal?: AbortSignal) =>
    request<{
      subject: Record<string, unknown> | null;
      module: Record<string, unknown> | null;
      topic: Record<string, unknown>;
      summary: Record<string, unknown> | null;
      sources: Record<string, unknown>[];
      prev_topic_id: string | null;
      next_topic_id: string | null;
      completed?: boolean;
    }>(`/api/learning-space/topics/${encodeURIComponent(topicId)}?user_id=${encodeURIComponent(userId)}`, { signal }),

  regenerateTopicContent: (topicId: string, userId: string, signal?: AbortSignal) =>
    request<{
      subject: Record<string, unknown> | null;
      module: Record<string, unknown> | null;
      topic: Record<string, unknown>;
      summary: Record<string, unknown> | null;
      sources: Record<string, unknown>[];
      prev_topic_id: string | null;
      next_topic_id: string | null;
    }>(`/api/topics/${encodeURIComponent(topicId)}/generate-learning-content?user_id=${encodeURIComponent(userId)}`, {
      method: 'POST',
      signal,
    }),

  getSubtopicProgress: (topicId: string, userId: string) =>
    request<{
      topic_id: string;
      subtopics: { title: string; completed: boolean }[];
      completed_subtopics: string[];
      completed_count: number;
      total_count: number;
      progress_percent: number;
    }>(`/api/topics/${encodeURIComponent(topicId)}/subtopics/progress?user_id=${encodeURIComponent(userId)}`),

  updateSubtopicProgress: (topicId: string, userId: string, completedSubtopics: string[]) =>
    request<{
      topic_id: string;
      subtopics: { title: string; completed: boolean }[];
      completed_subtopics: string[];
      completed_count: number;
      total_count: number;
      progress_percent: number;
    }>(`/api/topics/${encodeURIComponent(topicId)}/subtopics/progress`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: userId, completed_subtopics: completedSubtopics }),
    }),

  markTopicComplete: (topicId: string, userId: string) =>
    request<{ topic_id: string; status: string }>(
      `/api/topics/${encodeURIComponent(topicId)}/complete?user_id=${encodeURIComponent(userId)}`,
      { method: 'POST' },
    ),

  generateAssessment: (
    payload: {
      user_id: string;
      mode: 'topic' | 'module';
      subject_id?: string | null;
      module_id?: string | null;
      topic_id?: string | null;
      difficulty?: string;
      count?: number;
    },
    signal?: AbortSignal,
  ) =>
    request<{
      session_id: string;
      mode: string;
      subject_id: string | null;
      module_id: string | null;
      topic_id: string | null;
      subject_name: string;
      topic_title: string;
      difficulty: string;
      questions: {
        id: string;
        question_index: number;
        type: string;
        question: string;
        options: string[];
        concept_tag: string;
      }[];
    }>('/api/assessments/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),

  submitAssessment: (
    payload: {
      user_id: string;
      session_id: string;
      time_spent_seconds: number;
      answers: { question_id: string; selected_answer: string; response_time_ms?: number }[];
    },
    signal?: AbortSignal,
  ) =>
    request<Record<string, unknown>>('/api/assessments/submit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),

  getAssessmentResult: (attemptId: string, userId: string) =>
    request<Record<string, unknown>>(
      `/api/assessments/results/${encodeURIComponent(attemptId)}?user_id=${encodeURIComponent(userId)}`,
    ),

  getAdaptiveInsights: (userId: string) =>
    request<{
      mastery: Record<string, unknown>[];
      recommendations: Record<string, unknown>[];
    }>(`/api/adaptive/insights?user_id=${encodeURIComponent(userId)}`),

  getTutorTopics: (userId: string) =>
    request<{
      shared_document_count: number;
      shared_chunk_count: number;
      shared_documents: { id: string; file_name: string; subject: string }[];
      topics: {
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
      }[];
    }>(`/api/tutor/topics?user_id=${encodeURIComponent(userId)}`),

  getTutorSession: (topicId: string, userId: string, attemptId?: string | null) => {
    const params = new URLSearchParams({ topic_id: topicId, user_id: userId });
    if (attemptId) params.set('attempt_id', attemptId);
    return request<Record<string, unknown>>(`/api/tutor/session?${params.toString()}`);
  },

  startTutor: (
    payload: {
      user_id: string;
      topic_id: string;
      attempt_id?: string | null;
      force_new?: boolean;
      practice_all_concepts?: boolean;
    },
    signal?: AbortSignal,
  ) =>
    request<Record<string, unknown>>('/api/tutor/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),

  submitTutorAnswer: (
    payload: {
      user_id: string;
      session_id: string;
      student_answer: string;
    },
    signal?: AbortSignal,
  ) =>
    request<Record<string, unknown>>('/api/tutor/answer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),

  askTutorClarify: (
    payload: {
      user_id: string;
      topic_id?: string | null;
      session_id?: string | null;
      message: string;
      history?: { role: string; content: string }[];
    },
    signal?: AbortSignal,
  ) =>
    request<{
      reply: string;
      from_uploaded_material: boolean;
      model_used: string;
      topic_id: string | null;
      topic_title: string;
      shared_document_count: number;
      sources: {
        document_id: string;
        document_name: string;
        source_page: number | null;
        source_slide: number | null;
      }[];
    }>('/api/tutor/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal,
    }),

  getTutorReport: (sessionId: string, userId: string) =>
    request<Record<string, unknown>>(
      `/api/tutor/report/${encodeURIComponent(sessionId)}?user_id=${encodeURIComponent(userId)}`,
    ),

  getKnowledgeNetwork: (userId?: string) =>
    request<KnowledgeNetworkResponse>(
      `/api/knowledge-network${userId ? `?user_id=${encodeURIComponent(userId)}` : ''}`,
    ),

  getDiagramTopics: (userId?: string) =>
    request<{ subjects: DiagramSubjectHierarchy[] }>(
      `/api/diagrams/topics${userId ? `?user_id=${encodeURIComponent(userId)}` : ''}`,
    ),

  getModuleDiagrams: (moduleId: string, userId?: string) =>
    request<{ module_id: string; diagrams: TopicDiagram[] }>(
      `/api/modules/${encodeURIComponent(moduleId)}/diagrams${userId ? `?user_id=${encodeURIComponent(userId)}` : ''}`,
    ),

  startDiagramPractice: (payload: {
    user_id?: string;
    topic_id: string;
    reference_diagram_id: string;
    reference_diagram?: TopicDiagram;
  }) =>
    request<{ attempt_id: string; topic_id: string; reference_diagram_id: string }>(
      '/api/diagrams/practice/start',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),

  evaluateDiagram: (payload: {
    user_id?: string;
    attempt_id?: string;
    topic_id: string;
    reference_diagram: TopicDiagram;
    image_base64: string;
    strokes: unknown[];
  }) =>
    request<DiagramEvaluationResult>('/api/diagrams/evaluate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
};

export interface DiagramSubjectHierarchy {
  id: string;
  title: string;
  modules: {
    id: string;
    title: string;
    topics: { id: string; title: string; difficulty: string }[];
  }[];
}

export interface TopicDiagram {
  id: string;
  topic_id: string;
  topic_title: string;
  title: string;
  category: string;
  components: string[];
  labels: string[];
  description: string;
  image_url: string;
  external_source_url: string;
  source_title: string;
  author: string;
  license: string;
  license_url: string;
  license_unclear: boolean;
  verified: boolean;
}

export interface DiagramEvaluationResult {
  attempt_id: string;
  topic_id: string;
  topic: string;
  storage_path: string;
  score: number;
  xp_earned: number;
  criteria: {
    components: number;
    connections: number;
    labels: number;
    arrow_directions: number;
    structure: number;
  };
  summary: string;
  correct_components: string[];
  missing_components: string[];
  structural_issues: string[];
  suggestions: string[];
}

export interface KnowledgeNode {
  id: string;
  title: string;
  description: string;
  subject_id: string | null;
  subject_title: string;
  module_id: string | null;
  module_title: string;
  difficulty: string;
  sort_order: number;
  mastery_score: number;
  status: 'mastered' | 'learning' | 'weak' | 'locked' | 'available';
  source_documents: { id: string; name: string; page?: number | null; slide?: number | null }[];
}

export interface KnowledgeEdge {
  id: string;
  source: string;
  target: string;
  type: 'prerequisite' | 'related';
  reason: string;
}

export interface KnowledgeRecommendation {
  topic_id: string;
  title: string;
  subject_title: string;
  module_title: string;
  difficulty: string;
  mastery_score: number;
  ready: boolean;
  unlocks_count: number;
  reason: string;
  why?: string;
  how_it_connects?: string;
}

export interface KnowledgeGap {
  topic_id: string;
  title: string;
  subject_title: string;
  gap_type: 'weak_concept' | 'missing_prerequisite';
  mastery_score: number;
  message: string;
}

export interface KnowledgeNetworkResponse {
  nodes: KnowledgeNode[];
  edges: KnowledgeEdge[];
  recommendations: KnowledgeRecommendation[];
  knowledge_gaps?: KnowledgeGap[];
  subjects: { id: string; title: string }[];
  stats: {
    total_topics: number;
    total_connections: number;
    mastered_count: number;
    documents_connected: number;
    gaps_count?: number;
  };
}
