import { type FormEvent, useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Layers, Plus, RotateCw } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Modal } from '../components/ui/Modal';
import { useAuth } from '../contexts/AuthContext';
import { staggerContainer, staggerItem } from '../lib/motion';
import { supabase } from '../lib/supabase';

interface FlashcardRow {
  id: string;
  topic_id: string | null;
  front: string;
  back: string;
  difficulty: string | null;
  next_review_at: string | null;
  status: string | null;
}

export function FlashcardsPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const topicFilter = searchParams.get('topicId') ?? '';

  const [cards, setCards] = useState<FlashcardRow[]>([]);
  const [topics, setTopics] = useState<{ id: string; title: string }[]>([]);
  const [activeIndex, setActiveIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);

  const [newFront, setNewFront] = useState('');
  const [newBack, setNewBack] = useState('');
  const [newTopicId, setNewTopicId] = useState(topicFilter);
  const [saving, setSaving] = useState(false);

  const loadCards = useCallback(async () => {
    if (!supabase || !user) return;
    let q = supabase.from('flashcards').select('*').eq('user_id', user.id).order('created_at', { ascending: false });
    if (topicFilter) q = q.eq('topic_id', topicFilter);
    const { data } = await q;
    setCards((data ?? []) as FlashcardRow[]);
  }, [user, topicFilter]);

  useEffect(() => {
    loadCards();
    if (!supabase || !user) return;
    supabase
      .from('topics')
      .select('id, title')
      .eq('user_id', user.id)
      .then(({ data }) => setTopics(data ?? []));
  }, [user, loadCards]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase || !user) return;
    setSaving(true);
    try {
      await supabase.from('flashcards').insert({
        user_id: user.id,
        topic_id: newTopicId || null,
        front: newFront.trim(),
        back: newBack.trim(),
        difficulty: 'medium',
        status: 'pending',
        next_review_at: new Date().toISOString(),
      });
      setNewFront('');
      setNewBack('');
      setCreateOpen(false);
      await loadCards();
    } finally {
      setSaving(false);
    }
  };

  const handleRate = async (rating: 'easy' | 'medium' | 'hard') => {
    const card = cards[activeIndex];
    if (!supabase || !user || !card) return;
    const days = rating === 'easy' ? 4 : rating === 'medium' ? 2 : 1;
    const nextDate = new Date(Date.now() + days * 86400_000).toISOString();
    const nextStatus = rating === 'easy' ? 'mastered' : 'pending';

    await supabase
      .from('flashcards')
      .update({
        difficulty: rating,
        status: nextStatus,
        next_review_at: nextDate,
      })
      .eq('id', card.id)
      .eq('user_id', user.id);

    setFlipped(false);
    setActiveIndex((i) => (cards.length > 0 ? (i + 1) % cards.length : 0));
    await loadCards();
  };

  const current = cards[activeIndex];
  const masteredCount = cards.filter((c) => c.status === 'mastered').length;

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      <motion.div variants={staggerItem} className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Badge tone="gold">Spaced Repetition</Badge>
          <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
            Flashcards
          </h1>
          <p className="mt-1 text-sm text-[#A5A6AD]">
            Active recall decks linked to your Learning Space topics.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Badge tone="success">{masteredCount} Mastered</Badge>
          <Badge tone="neutral">{cards.length - masteredCount} Pending</Badge>
          <Button size="sm" onClick={() => setCreateOpen(true)} disabled={!user}>
            <Plus className="h-4 w-4" />
            New Card
          </Button>
        </div>
      </motion.div>

      {cards.length === 0 ? (
        <Card goldGlow className="py-12 text-center">
          <Layers className="mx-auto h-10 w-10 text-[#C9A45C]" />
          <h2 className="mt-4 font-display text-2xl font-semibold text-[#F5F2EA]">
            No Flashcards Yet
          </h2>
          <p className="mt-1.5 text-xs text-[#A5A6AD]">
            Create your first flashcard to start spaced repetition review.
          </p>
        </Card>
      ) : (
        <motion.div variants={staggerItem} className="mx-auto max-w-2xl space-y-5">
          <motion.div
            onClick={() => setFlipped((f) => !f)}
            whileHover={{ y: -2 }}
            className="glass-card gold-border-glow min-h-[260px] rounded-2xl p-8 flex flex-col items-center justify-center text-center cursor-pointer select-none"
          >
            <Badge tone={flipped ? 'success' : 'gold'} className="mb-4">
              {flipped ? 'Answer' : 'Prompt'} • Card {activeIndex + 1}/{cards.length}
            </Badge>
            <p className="font-display text-2xl sm:text-3xl font-semibold text-[#F5F2EA]">
              {flipped ? current.back : current.front}
            </p>
            <span className="mt-6 inline-flex items-center gap-1.5 text-xs text-[#A5A6AD]">
              <RotateCw className="h-3.5 w-3.5" />
              Click card to flip
            </span>
          </motion.div>

          <div className="flex flex-wrap items-center justify-center gap-3">
            <Button variant="danger" size="sm" onClick={() => handleRate('hard')}>
              Difficult (1d)
            </Button>
            <Button variant="secondary" size="sm" onClick={() => handleRate('medium')}>
              Medium (2d)
            </Button>
            <Button size="sm" onClick={() => handleRate('easy')}>
              Easy / Mastered (4d)
            </Button>
          </div>
        </motion.div>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Flashcard">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-xs text-[#A5A6AD] mb-1.5">Topic (Optional)</label>
            <select
              value={newTopicId}
              onChange={(e) => setNewTopicId(e.target.value)}
              className="h-10 w-full rounded-xl border border-white/10 bg-[#0B0C0F] px-3 text-sm text-[#F5F2EA]"
            >
              <option value="">General</option>
              {topics.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-[#A5A6AD] mb-1.5">Front (Question / Term)</label>
            <textarea
              required
              rows={2}
              value={newFront}
              onChange={(e) => setNewFront(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#0B0C0F] p-3 text-sm text-[#F5F2EA]"
            />
          </div>
          <div>
            <label className="block text-xs text-[#A5A6AD] mb-1.5">Back (Answer / Definition)</label>
            <textarea
              required
              rows={3}
              value={newBack}
              onChange={(e) => setNewBack(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#0B0C0F] p-3 text-sm text-[#F5F2EA]"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={saving}>
              Save Card
            </Button>
          </div>
        </form>
      </Modal>
    </motion.div>
  );
}
