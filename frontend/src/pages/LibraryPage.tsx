import { type ChangeEvent, type DragEvent, useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  Eye,
  FileImage,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { KillAiButton } from '../components/ui/KillAiButton';
import { MarkdownText } from '../components/ui/MarkdownText';
import { Modal } from '../components/ui/Modal';
import { ProgressBar } from '../components/ui/ProgressBar';
import { Skeleton } from '../components/ui/Skeleton';
import { useAuth } from '../contexts/AuthContext';
import { ApiError, api } from '../lib/api';
import { staggerContainer, staggerItem } from '../lib/motion';

const ALLOWED_EXTS = ['.pdf', '.ppt', '.pptx', '.docx', '.txt', '.png', '.jpg', '.jpeg'];
const MAX_SIZE_BYTES = 50 * 1024 * 1024;

interface BackendDocument {
  id: string;
  title: string;
  subject: string;
  file_name: string;
  file_type: string;
  file_size: number | null;
  status: string;
  extraction_status: string | null;
  metadata?: {
    page_count?: number;
    slide_count?: number;
    chunk_count?: number;
    extraction_detail_status?: string;
    extraction_methods?: string[];
    empty_pages?: number[];
    empty_slides?: number[];
    warnings?: string[];
    extraction_error?: string | null;
  };
  created_at: string;
}

interface JobState {
  id: string;
  status: string;
  stage: string | null;
  progress: number;
  error_message: string | null;
}

function formatBytes(bytes: number | null | undefined): string {
  if (!bytes) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function FileTypeIcon({ fileType }: { fileType: string }) {
  if (fileType === 'image') return <FileImage className="h-5 w-5 text-[#E5C985]" />;
  if (fileType === 'ppt' || fileType === 'pptx')
    return <FileSpreadsheet className="h-5 w-5 text-[#E5AD55]" />;
  return <FileText className="h-5 w-5 text-[#C9A45C]" />;
}

export function LibraryPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [documents, setDocuments] = useState<BackendDocument[]>([]);
  const [loading, setLoading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [queuedFiles, setQueuedFiles] = useState<File[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [activeJob, setActiveJob] = useState<JobState | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');

  // Extracted content modal
  const [inspectOpen, setInspectOpen] = useState(false);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectedDoc, setInspectedDoc] = useState<{
    document: BackendDocument;
    signed_url: string | null;
    chunks: {
      id: string;
      chunk_index: number;
      content: string;
      source_page: number | null;
      source_slide: number | null;
      metadata?: { section_label?: string };
    }[];
  } | null>(null);

  const loadDocuments = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const res = await api.listDocuments(user.id);
      setDocuments((res.documents ?? []) as unknown as BackendDocument[]);
      setUploadError(null);
    } catch (err) {
      // Avoid showing a blocking red upload error on initial page load if the backend is still starting up
      const isOffline = err instanceof ApiError && err.status === 0;
      if (!isOffline) {
        setUploadError(err instanceof Error ? err.message : 'Failed to load documents.');
      }
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    loadDocuments();
    if (!user) return;
    const savedJobId = window.localStorage.getItem(`learnsphere_active_job_${user.id}`);
    if (savedJobId) {
      api
        .getJobStatus(savedJobId, user.id)
        .then((res) => {
          const job = res.job as unknown as JobState;
          setActiveJob(job);
          if (job.status === 'completed') {
            window.localStorage.removeItem(`learnsphere_active_job_${user.id}`);
          }
        })
        .catch(() => {
          window.localStorage.removeItem(`learnsphere_active_job_${user.id}`);
        });
    }
  }, [loadDocuments, user]);

  // Poll active processing job
  useEffect(() => {
    if (!user || !activeJob) return;
    if (activeJob.status === 'completed' || activeJob.status === 'failed') {
      if (activeJob.status === 'completed') {
        window.localStorage.removeItem(`learnsphere_active_job_${user.id}`);
      }
      return;
    }

    const timer = window.setInterval(async () => {
      try {
        const res = await api.getJobStatus(activeJob.id, user.id);
        const job = res.job as unknown as JobState;
        setActiveJob(job);
        if (job.status === 'completed' || job.status === 'failed') {
          if (job.status === 'completed') {
            window.localStorage.removeItem(`learnsphere_active_job_${user.id}`);
          }
          loadDocuments();
        }
      } catch {
        // ignore transient poll error
      }
    }, 2000);

    return () => window.clearInterval(timer);
  }, [activeJob, user, loadDocuments]);

  const addFiles = (incoming: FileList | null) => {
    if (!incoming) return;
    setUploadError(null);
    const valid: File[] = [];
    for (const file of Array.from(incoming)) {
      const ext = `.${file.name.split('.').pop()?.toLowerCase() ?? ''}`;
      if (!ALLOWED_EXTS.includes(ext)) {
        setUploadError(`Unsupported file '${file.name}'. Allowed: ${ALLOWED_EXTS.join(', ')}`);
        continue;
      }
      if (file.size === 0) {
        setUploadError(`File '${file.name}' is empty.`);
        continue;
      }
      if (file.size > MAX_SIZE_BYTES) {
        setUploadError(`File '${file.name}' exceeds 50 MB limit.`);
        continue;
      }
      valid.push(file);
    }
    setQueuedFiles((prev) => [...prev, ...valid]);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    addFiles(e.dataTransfer.files);
  };

  const handleFileInput = (e: ChangeEvent<HTMLInputElement>) => {
    addFiles(e.target.files);
    e.target.value = '';
  };

  const handleUploadAll = async () => {
    if (!user || queuedFiles.length === 0) return;
    setUploadError(null);
    setUploading(true);
    try {
      await api.uploadDocuments(user.id, queuedFiles);
      setQueuedFiles([]);
      await loadDocuments();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleProcessDocuments = async (docIds?: string[]) => {
    if (!user) return;
    setUploadError(null);
    try {
      const res = await api.processDocuments(user.id, docIds, true);
      const jobId = String(res.job_id);
      window.localStorage.setItem(`learnsphere_active_job_${user.id}`, jobId);
      setActiveJob({
        id: jobId,
        status: String(res.status ?? 'queued'),
        stage: String(res.stage ?? 'upload'),
        progress: Number(res.progress ?? 0),
        error_message: null,
      });
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Could not start analysis job.');
    }
  };

  const handleRetryJob = async (jobId: string) => {
    if (!user) return;
    setUploadError(null);
    try {
      const res = await api.retryJob(jobId, user.id);
      setActiveJob({
        id: String(res.job_id ?? jobId),
        status: String(res.status ?? 'queued'),
        stage: String(res.stage ?? 'retrying_analysis'),
        progress: Number(res.progress ?? 10),
        error_message: null,
      });
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Could not retry analysis job.');
    }
  };

  const handleCancelJob = async (jobId: string) => {
    if (!user) return;
    try {
      await api.cancelJob(jobId, user.id);
    } catch {
      // Stop polling locally even if backend call fails
    } finally {
      window.localStorage.removeItem(`learnsphere_active_job_${user.id}`);
      setActiveJob((prev) =>
        prev
          ? {
            ...prev,
            status: 'failed',
            stage: 'cancelled',
            error_message: 'AI analysis stopped manually by student.',
          }
          : null,
      );
    }
  };

  const handleDeleteDocument = async (docId: string, fileName: string) => {
    if (!user) return;
    setUploadError(null);
    setDeletingId(docId);
    try {
      await api.deleteDocument(docId, user.id);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : `Could not delete '${fileName}'.`);
    } finally {
      setDeletingId(null);
    }
  };

  const handleInspect = async (docId: string) => {
    if (!user) return;
    setInspectOpen(true);
    setInspectLoading(true);
    try {
      const res = await api.getDocument(docId, user.id);
      setInspectedDoc(res as unknown as typeof inspectedDoc);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Could not fetch document details.');
      setInspectOpen(false);
    } finally {
      setInspectLoading(false);
    }
  };

  const filteredDocs = documents.filter((d) => {
    const matchesSearch =
      d.file_name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (d.subject ?? '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchesType = typeFilter === 'all' || d.file_type === typeFilter;
    return matchesSearch && matchesType;
  });

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      {/* Header */}
      <motion.div variants={staggerItem} className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Badge tone="gold">Document Intelligence</Badge>
          <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
            My Library
          </h1>
          <p className="mt-1 text-sm text-[#A5A6AD]">
            Upload PDFs, PPT/PPTX slides, DOCX, TXT, or images and organize them into My Learning
            Space.
          </p>
        </div>

        <div className="flex flex-wrap gap-3">
          <Button
            variant="secondary"
            disabled={!user || documents.length === 0}
            onClick={() => handleProcessDocuments()}
          >
            <Sparkles className="h-4 w-4 text-[#C9A45C]" />
            Analyze Uploaded Notes
          </Button>
          <Link to="/learning-space">
            <Button>
              <BookOpen className="h-4 w-4" />
              Open My Learning
            </Button>
          </Link>
        </div>
      </motion.div>

      {!user && (
        <Card goldGlow>
          <p className="text-sm text-[#E5C985]">
            Please <Link to="/login" className="underline font-semibold">sign in</Link> to upload
            documents to your private Supabase storage bucket.
          </p>
        </Card>
      )}

      {/* Upload Dropzone */}
      <motion.div variants={staggerItem}>
        <Card
          className={`transition-all ${dragActive ? 'border-[#C9A45C] bg-[#C9A45C]/5' : ''
            }`}
        >
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            className="flex flex-col items-center justify-center rounded-xl border border-dashed border-white/15 px-6 py-10 text-center"
          >
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[#C9A45C]/30 bg-[#C9A45C]/10 text-[#E5C985]">
              <UploadCloud className="h-6 w-6" />
            </div>
            <p className="mt-4 text-sm font-medium text-[#F5F2EA]">
              Drag &amp; drop study files here, or browse from your device
            </p>
            <p className="mt-1 text-xs text-[#A5A6AD]">
              Supports PDF, PPT, PPTX, DOCX, TXT, PNG, JPG, JPEG (up to 50 MB each)
            </p>

            <label className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-xl border border-[#C9A45C]/40 bg-[#171A20] px-4 py-2 text-xs font-medium text-[#E5C985] hover:bg-[#1E222A]">
              <FolderOpen className="h-4 w-4" />
              Browse Files
              <input
                type="file"
                multiple
                accept={ALLOWED_EXTS.join(',')}
                onChange={handleFileInput}
                className="hidden"
              />
            </label>
          </div>

          {/* Queued files */}
          {queuedFiles.length > 0 && (
            <div className="mt-5 space-y-2 border-t border-white/[0.06] pt-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#E5C985]">
                  Ready to upload ({queuedFiles.length})
                </span>
                <Button size="sm" onClick={handleUploadAll} isLoading={uploading} disabled={!user}>
                  Upload &amp; Extract
                </Button>
              </div>
              {queuedFiles.map((file, idx) => (
                <div
                  key={`${file.name}-${idx}`}
                  className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-[#0B0C0F]/70 px-3 py-2 text-xs"
                >
                  <span className="truncate text-[#F5F2EA]">{file.name}</span>
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-[#A5A6AD]">{formatBytes(file.size)}</span>
                    <button
                      type="button"
                      onClick={() => setQueuedFiles((prev) => prev.filter((_, i) => i !== idx))}
                      aria-label={`Remove ${file.name}`}
                      className="text-[#A5A6AD] hover:text-[#E46D6D] cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {uploadError && (
            <div className="mt-4 flex items-center gap-2 rounded-xl border border-[#E46D6D]/30 bg-[#E46D6D]/10 px-3 py-2 text-xs text-[#E46D6D]">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{uploadError}</span>
            </div>
          )}
        </Card>
      </motion.div>

      {/* Active Processing Job Progress */}
      {activeJob && (
        <motion.div variants={staggerItem}>
          <Card goldGlow>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                {activeJob.status === 'completed' ? (
                  <CheckCircle2 className="h-4 w-4 text-[#56B98A]" />
                ) : activeJob.status === 'failed' ? (
                  <AlertCircle className="h-4 w-4 text-[#E46D6D]" />
                ) : (
                  <Sparkles className="h-4 w-4 text-[#C9A45C]" />
                )}
                <span className="text-sm font-semibold text-[#F5F2EA]">
                  {activeJob.status === 'failed'
                    ? 'AI Analysis Failed'
                    : activeJob.status === 'completed'
                      ? 'AI Analysis Completed'
                      : `AI Intelligence Job: ${activeJob.stage ?? activeJob.status}`}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Badge
                  tone={
                    activeJob.status === 'completed'
                      ? 'success'
                      : activeJob.status === 'failed'
                        ? 'error'
                        : 'gold'
                  }
                >
                  {activeJob.status === 'failed' ? 'Failed' : activeJob.status}
                </Badge>
                {activeJob.status !== 'completed' && activeJob.status !== 'failed' && (
                  <KillAiButton onKill={() => handleCancelJob(activeJob.id)} label="Kill AI" />
                )}
                {activeJob.status === 'failed' && (
                  <Button size="sm" onClick={() => handleRetryJob(activeJob.id)}>
                    <RefreshCw className="h-3.5 w-3.5" />
                    Retry Analysis
                  </Button>
                )}
              </div>
            </div>

            {activeJob.status !== 'failed' ? (
              <ProgressBar
                value={activeJob.status === 'completed' ? 100 : activeJob.progress}
                label="Pipeline Progress"
              />
            ) : (
              <p className="text-xs text-[#E46D6D] leading-relaxed">
                {activeJob.error_message ||
                  'AI analysis encountered a temporary error. Your extracted chunks are preserved—click Retry Analysis.'}
              </p>
            )}
          </Card>
        </motion.div>
      )}

      {/* Search & Filter */}
      <motion.div variants={staggerItem} className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#A5A6AD]" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter by filename or subject..."
            className="h-9 w-full rounded-xl border border-white/10 bg-[#121419] pl-9 pr-3 text-xs text-[#F5F2EA] focus:border-[#C9A45C]/50 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          {['all', 'pdf', 'pptx', 'docx', 'txt', 'image'].map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTypeFilter(t)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium uppercase cursor-pointer transition-colors ${typeFilter === t
                ? 'bg-[#C9A45C]/20 text-[#E5C985] border border-[#C9A45C]/40'
                : 'bg-[#171A20] text-[#A5A6AD] border border-white/5 hover:text-[#F5F2EA]'
                }`}
            >
              {t}
            </button>
          ))}
        </div>
      </motion.div>

      {/* Documents List */}
      <motion.div variants={staggerItem} className="grid gap-4 md:grid-cols-2">
        {loading ? (
          <>
            <Skeleton className="h-28 w-full" />
            <Skeleton className="h-28 w-full" />
          </>
        ) : filteredDocs.length === 0 ? (
          <Card className="md:col-span-2 text-center py-10">
            <p className="text-sm text-[#A5A6AD]">No matching documents found in your library.</p>
          </Card>
        ) : (
          filteredDocs.map((doc) => (
            <Card key={doc.id} hoverable>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3 min-w-0">
                  <div className="rounded-xl border border-white/10 bg-[#0B0C0F] p-2.5">
                    <FileTypeIcon fileType={doc.file_type} />
                  </div>
                  <div className="min-w-0">
                    <h3 className="truncate text-sm font-semibold text-[#F5F2EA]">
                      {doc.file_name}
                    </h3>
                    <p className="mt-0.5 text-xs text-[#A5A6AD]">
                      {doc.subject} • {formatBytes(doc.file_size)} •{' '}
                      {doc.metadata?.chunk_count ?? 0} chunks
                    </p>
                  </div>
                </div>

                <Badge
                  tone={
                    doc.extraction_status === 'completed'
                      ? 'success'
                      : doc.extraction_status === 'failed'
                        ? 'error'
                        : 'warning'
                  }
                >
                  {doc.extraction_status ?? doc.status}
                </Badge>
              </div>

              {doc.metadata?.warnings && doc.metadata.warnings.length > 0 && (
                <p className="mt-2.5 text-[11px] text-[#E5AD55] line-clamp-2">
                  Warning: {doc.metadata.warnings[0]}
                </p>
              )}

              <div className="mt-4 flex flex-wrap items-center justify-end gap-2">
                {doc.status === 'failed' && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => handleProcessDocuments([doc.id])}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Retry
                  </Button>
                )}
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => handleProcessDocuments([doc.id])}
                >
                  <Sparkles className="h-3.5 w-3.5 text-[#C9A45C]" />
                  Analyze File
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => navigate(`/learning-space?documentId=${encodeURIComponent(doc.id)}`)}
                >
                  <BookOpen className="h-3.5 w-3.5 text-[#56B98A]" />
                  File Learning
                </Button>
                <Button variant="secondary" size="sm" onClick={() => handleInspect(doc.id)}>
                  <Eye className="h-3.5 w-3.5" />
                  View Content
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  isLoading={deletingId === doc.id}
                  onClick={() => handleDeleteDocument(doc.id, doc.file_name)}
                  aria-label={`Delete ${doc.file_name}`}
                  className="text-[#E46D6D] hover:bg-[#E46D6D]/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete
                </Button>
              </div>
            </Card>
          ))
        )}
      </motion.div>

      {/* Extracted Content Modal */}
      <Modal
        open={inspectOpen}
        onClose={() => setInspectOpen(false)}
        title={inspectedDoc?.document?.file_name ?? 'Extracted Content'}
      >
        {inspectLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : inspectedDoc ? (
          <div className="space-y-4 max-h-[65vh] overflow-y-auto pr-1">
            {inspectedDoc.signed_url && (
              <a
                href={inspectedDoc.signed_url}
                target="_blank"
                rel="noreferrer"
                className="inline-block text-xs text-[#E5C985] underline"
              >
                Download Original File (Signed URL)
              </a>
            )}
            <div className="space-y-3">
              {inspectedDoc.chunks.length === 0 ? (
                <p className="text-xs text-[#A5A6AD]">No extracted chunks available.</p>
              ) : (
                inspectedDoc.chunks.map((ch) => (
                  <div
                    key={ch.id}
                    className="rounded-xl border border-white/10 bg-[#0B0C0F] p-3 text-xs"
                  >
                    <div className="mb-1.5 flex items-center gap-2 font-mono text-[11px] text-[#C9A45C]">
                      <span>Chunk #{ch.chunk_index + 1}</span>
                      {ch.source_page && <span>• Page {ch.source_page}</span>}
                      {ch.source_slide && <span>• Slide {ch.source_slide}</span>}
                      {ch.metadata?.section_label && <span>• {ch.metadata.section_label}</span>}
                    </div>
                    <MarkdownText
                      content={ch.content}
                      className="text-[#F5F2EA]/90 leading-relaxed"
                    />
                  </div>
                ))
              )}
            </div>
          </div>
        ) : null}
      </Modal>
    </motion.div>
  );
}