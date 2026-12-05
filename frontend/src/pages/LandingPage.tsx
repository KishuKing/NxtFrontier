import { motion } from 'framer-motion';
import {
  ArrowRight,
  BookOpen,
  BrainCircuit,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Layers,
  MessageSquareText,
  PenTool,
  Sparkles,
  UploadCloud,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { useAuth } from '../contexts/AuthContext';
import { staggerContainer, staggerItem } from '../lib/motion';

const FEATURES = [
  {
    icon: FileText,
    title: 'Multi-Format Document Intelligence',
    description:
      'Upload PDFs, scanned notes, PPTX slides, DOCX, TXT, and images. Every page and slide reference is preserved.',
  },
  {
    icon: BookOpen,
    title: 'My Learning Space',
    description:
      'Automatically organizes all sources into Subject → Module → Topic cards, merging duplicate explanations with preserved citations.',
  },
  {
    icon: ClipboardCheck,
    title: 'Adaptive Assessment Centre',
    description:
      'Topic-wise tests and full module exams grounded in your uploaded material, with weak-concept detection.',
  },
  {
    icon: MessageSquareText,
    title: 'RAG-Powered AI Tutor',
    description:
      'Ask questions in context and receive step-by-step explanations clearly distinguishing source material from general AI.',
  },
  {
    icon: Layers,
    title: 'Spaced Repetition Flashcards',
    description:
      'Review active recall decks by subject and topic with Easy, Medium, and Difficult scheduling.',
  },
  {
    icon: PenTool,
    title: 'Diagram Practice Studio',
    description:
      'Sketch system architectures and biological or engineering diagrams alongside reference material.',
  },
];

const WORKFLOW_STEPS = [
  {
    step: '01',
    icon: UploadCloud,
    title: 'Upload Multi-Format Notes',
    detail: 'Drop textbooks, lecture slides, DOCX handouts, or handwritten photos into private storage.',
  },
  {
    step: '02',
    icon: BrainCircuit,
    title: 'Extract, OCR & Deduplicate',
    detail: 'PyMuPDF, Tesseract OCR, and Gemini Vision extract text while merging overlapping concepts.',
  },
  {
    step: '03',
    icon: BookOpen,
    title: 'Explore My Learning Space',
    detail: 'Structured Subject → Module → Topic cards leading to complete Topic Learning Pages.',
  },
  {
    step: '04',
    icon: CheckCircle2,
    title: 'Test, Tutor & Master',
    detail: 'Targeted quizzes, RAG tutoring, and spaced repetition turn weak concepts into mastery.',
  },
];

export function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-[#0B0C0F] text-[#F5F2EA] ambient-spotlight">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-white/[0.07] glass-panel">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#C9A45C] to-[#E5C985] text-[#0B0C0F] shadow-[0_0_20px_rgba(201,164,92,0.35)]">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <span className="font-display text-xl font-semibold tracking-wide text-[#F5F2EA]">
                LearnSphere
              </span>
              <span className="ml-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#C9A45C]">
                AI
              </span>
            </div>
          </Link>

          <nav className="hidden md:flex items-center gap-7 text-sm text-[#A5A6AD]">
            <a href="#features" className="hover:text-[#F5F2EA] transition-colors">
              Features
            </a>
            <a href="#workflow" className="hover:text-[#F5F2EA] transition-colors">
              How It Works
            </a>
            <a href="#preview" className="hover:text-[#F5F2EA] transition-colors">
              Learning Space
            </a>
          </nav>

          <div className="flex items-center gap-3">
            {user ? (
              <Link to="/dashboard">
                <Button size="sm">
                  Open Dashboard
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost" size="sm">
                    Sign In
                  </Button>
                </Link>
                <Link to="/signup">
                  <Button size="sm">
                    Get Started
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden px-4 pt-20 pb-24 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-5xl text-center">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
          >
            <Badge tone="gold" className="mb-6 px-3.5 py-1">
              <Sparkles className="h-3.5 w-3.5" />
              AI-Powered Adaptive Learning Platform
            </Badge>

            <h1 className="font-display text-4xl font-semibold tracking-tight text-[#F5F2EA] sm:text-6xl lg:text-7xl leading-[1.08]">
              Learn Smarter.{' '}
              <span className="bg-gradient-to-r from-[#C9A45C] via-[#E5C985] to-[#C9A45C] bg-clip-text text-transparent">
                Understand Deeper.
              </span>{' '}
              Master Everything.
            </h1>

            <p className="mx-auto mt-6 max-w-2xl text-base sm:text-lg text-[#A5A6AD] leading-relaxed">
              Transform scattered PDFs, lecture slides, handwritten notes, and documents into a
              unified, source-cited Learning Space — paired with a RAG AI Tutor and adaptive mastery
              tracking.
            </p>

            <div className="mt-9 flex flex-wrap items-center justify-center gap-4">
              <Link to={user ? '/dashboard' : '/signup'}>
                <Button size="lg">
                  {user ? 'Continue to Dashboard' : 'Get Started Free'}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <a href="#features">
                <Button variant="secondary" size="lg">
                  Explore Features
                </Button>
              </a>
            </div>
          </motion.div>
        </div>
      </section>

      {/* Feature Showcase */}
      <section id="features" className="px-4 py-20 sm:px-6 lg:px-8 border-t border-white/[0.06]">
        <div className="mx-auto max-w-7xl">
          <div className="mb-12 text-center">
            <Badge tone="neutral">Platform Capabilities</Badge>
            <h2 className="mt-3 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
              Built for Deep Comprehension
            </h2>
            <p className="mt-2 text-sm text-[#A5A6AD]">
              Every module is engineered around your actual study material with zero hallucinated sources.
            </p>
          </div>

          <motion.div
            variants={staggerContainer}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.2 }}
            className="grid gap-6 md:grid-cols-2 lg:grid-cols-3"
          >
            {FEATURES.map((feat) => {
              const Icon = feat.icon;
              return (
                <motion.div key={feat.title} variants={staggerItem}>
                  <Card hoverable className="h-full">
                    <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-[#C9A45C]/30 bg-[#C9A45C]/10 text-[#E5C985]">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="mt-4 font-display text-2xl font-semibold text-[#F5F2EA]">
                      {feat.title}
                    </h3>
                    <p className="mt-2 text-sm text-[#A5A6AD] leading-relaxed">
                      {feat.description}
                    </p>
                  </Card>
                </motion.div>
              );
            })}
          </motion.div>
        </div>
      </section>

      {/* How It Works / AI Workflow */}
      <section
        id="workflow"
        className="px-4 py-20 sm:px-6 lg:px-8 bg-[#121419]/60 border-t border-white/[0.06]"
      >
        <div className="mx-auto max-w-7xl">
          <div className="mb-12 text-center">
            <Badge tone="gold">AI Learning Workflow</Badge>
            <h2 className="mt-3 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
              From Raw Files to Structured Mastery
            </h2>
          </div>

          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {WORKFLOW_STEPS.map((item) => {
              const Icon = item.icon;
              return (
                <Card key={item.step} hoverable goldGlow>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-semibold text-[#C9A45C]">
                      STEP {item.step}
                    </span>
                    <Icon className="h-4 w-4 text-[#E5C985]" />
                  </div>
                  <h3 className="mt-4 font-display text-xl font-semibold text-[#F5F2EA]">
                    {item.title}
                  </h3>
                  <p className="mt-2 text-xs text-[#A5A6AD] leading-relaxed">{item.detail}</p>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* Summary Book & AI Tutor Preview */}
      <section id="preview" className="px-4 py-20 sm:px-6 lg:px-8 border-t border-white/[0.06]">
        <div className="mx-auto grid max-w-7xl gap-8 lg:grid-cols-2">
          <Card goldGlow>
            <Badge tone="gold">My Learning Space</Badge>
            <h3 className="mt-3 font-display text-3xl font-semibold text-[#F5F2EA]">
              Subject → Module → Topic
            </h3>
            <p className="mt-2 text-sm text-[#A5A6AD]">
              Overlapping concepts across textbooks and lecture slides are merged into clean,
              distraction-free chapters with exact page and slide references.
            </p>
            <div className="mt-6 space-y-3 rounded-xl border border-white/10 bg-[#0B0C0F]/80 p-4 font-mono text-xs">
              <div className="text-[#E5C985]">Subject: Machine Learning Foundations</div>
              <div className="pl-4 text-[#F5F2EA]">├─ Module 1: Optimization & Training</div>
              <div className="pl-8 text-[#A5A6AD]">
                ├─ Topic: Gradient Descent{' '}
                <span className="text-[#56B98A]">[ml_textbook.pdf p.2, dl_slides.pptx s.1]</span>
              </div>
              <div className="pl-8 text-[#A5A6AD]">
                └─ Topic: Backpropagation{' '}
                <span className="text-[#56B98A]">[dl_slides.pptx s.2]</span>
              </div>
            </div>
          </Card>

          <Card>
            <Badge tone="neutral">RAG AI Tutor</Badge>
            <h3 className="mt-3 font-display text-3xl font-semibold text-[#F5F2EA]">
              Context-Aware Explanations
            </h3>
            <p className="mt-2 text-sm text-[#A5A6AD]">
              Stuck on a derivation or concept? Ask the AI Tutor while reading any topic—responses
              cite your uploaded documents first and clearly distinguish general knowledge.
            </p>
            <div className="mt-6 space-y-3 rounded-xl border border-white/10 bg-[#0B0C0F]/80 p-4 text-xs">
              <div className="rounded-lg bg-white/5 p-3 text-[#F5F2EA]">
                <span className="font-semibold text-[#E5C985]">You:</span> Why does learning rate
                matter in Gradient Descent?
              </div>
              <div className="rounded-lg border border-[#C9A45C]/25 bg-[#C9A45C]/5 p-3 text-[#A5A6AD]">
                <span className="font-semibold text-[#E5C985]">LearnSphere Tutor:</span> Based on{' '}
                <span className="font-mono text-[#56B98A]">dl_slides.pptx (Slide 1)</span>, learning
                rate α controls step size toward the minimum...
              </div>
            </div>
          </Card>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-white/[0.06] px-4 py-10 text-center text-xs text-[#A5A6AD]">
        <div className="mx-auto max-w-7xl flex flex-col sm:flex-row items-center justify-between gap-4">
          <span className="font-display text-base text-[#F5F2EA]">LearnSphere AI</span>
          <span>Adaptive Document Intelligence & Personalized Mastery Platform</span>
        </div>
      </footer>
    </div>
  );
}
