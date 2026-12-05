import { type MouseEvent, useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { AlertCircle, Eraser, PenTool, Send, Trash2 } from 'lucide-react';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import { staggerContainer, staggerItem } from '../lib/motion';
import { supabase } from '../lib/supabase';

export function DiagramPracticePage() {
  const { user } = useAuth();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [drawing, setDrawing] = useState(false);
  const [eraser, setEraser] = useState(false);
  const [color, setColor] = useState('#E5C985');
  const [topics, setTopics] = useState<{ id: string; title: string }[]>([]);
  const [selectedTopicId, setSelectedTopicId] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.fillStyle = '#0B0C0F';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  }, []);

  useEffect(() => {
    if (!supabase || !user) return;
    supabase
      .from('topics')
      .select('id, title')
      .eq('user_id', user.id)
      .then(({ data }) => {
        const list = data ?? [];
        setTopics(list);
        if (list.length > 0) setSelectedTopicId(list[0].id);
      });
  }, [user]);

  const getCoords = (e: MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current!;
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) / rect.width) * canvas.width,
      y: ((e.clientY - rect.top) / rect.height) * canvas.height,
    };
  };

  const handleStart = (e: MouseEvent<HTMLCanvasElement>) => {
    const ctx = canvasRef.current?.getContext('2d');
    if (!ctx) return;
    const { x, y } = getCoords(e);
    ctx.beginPath();
    ctx.moveTo(x, y);
    setDrawing(true);
  };

  const handleMove = (e: MouseEvent<HTMLCanvasElement>) => {
    if (!drawing) return;
    const ctx = canvasRef.current?.getContext('2d');
    if (!ctx) return;
    const { x, y } = getCoords(e);
    ctx.lineWidth = eraser ? 16 : 2.5;
    ctx.lineCap = 'round';
    ctx.strokeStyle = eraser ? '#0B0C0F' : color;
    ctx.lineTo(x, y);
    ctx.stroke();
  };

  const handleClear = () => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext('2d');
    if (!canvas || !ctx) return;
    ctx.fillStyle = '#0B0C0F';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  };

  const handleSubmitDiagram = async () => {
    if (!user || !canvasRef.current) return;
    setNotice(null);
    setSubmitting(true);
    try {
      const imageDataUrl = canvasRef.current.toDataURL('image/png');
      const res = await fetch(`${api.baseUrl}/api/diagrams/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: user.id,
          topic_id: selectedTopicId || null,
          image_base64: imageDataUrl,
        }),
      });
      if (!res.ok) {
        setNotice(
          res.status === 404
            ? 'Backend endpoint POST /api/diagrams/evaluate is not implemented yet. No fake AI score was generated.'
            : `Diagram evaluation failed (${res.status}).`,
        );
        return;
      }
      const data = (await res.json()) as { feedback?: string; score?: number };
      setNotice(`Evaluated (${data.score ?? 0}%): ${data.feedback ?? 'Saved.'}`);
    } catch {
      setNotice('Could not reach POST /api/diagrams/evaluate.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-6">
      <motion.div variants={staggerItem} className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Badge tone="gold">Visual Recall Studio</Badge>
          <h1 className="mt-2 font-display text-3xl sm:text-4xl font-semibold text-[#F5F2EA]">
            Diagram Practice
          </h1>
          <p className="mt-1 text-sm text-[#A5A6AD]">
            Sketch architecture, circuit, or concept diagrams from memory.
          </p>
        </div>

        <select
          value={selectedTopicId}
          onChange={(e) => setSelectedTopicId(e.target.value)}
          aria-label="Select topic for diagram practice"
          className="h-9 rounded-xl border border-white/10 bg-[#171A20] px-3 text-xs text-[#F5F2EA]"
        >
          <option value="">General Diagram</option>
          {topics.map((t) => (
            <option key={t.id} value={t.id}>
              {t.title}
            </option>
          ))}
        </select>
      </motion.div>

      <Card goldGlow className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Button
              variant={!eraser ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => setEraser(false)}
            >
              <PenTool className="h-3.5 w-3.5" />
              Pen
            </Button>
            <Button
              variant={eraser ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => setEraser(true)}
            >
              <Eraser className="h-3.5 w-3.5" />
              Eraser
            </Button>
            {['#E5C985', '#F5F2EA', '#56B98A', '#E46D6D'].map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => {
                  setColor(c);
                  setEraser(false);
                }}
                aria-label={`Select color ${c}`}
                className={`h-6 w-6 rounded-full border cursor-pointer ${
                  color === c && !eraser ? 'ring-2 ring-[#C9A45C]' : 'border-white/20'
                }`}
                style={{ backgroundColor: c }}
              />
            ))}
          </div>

          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={handleClear}>
              <Trash2 className="h-3.5 w-3.5" />
              Clear
            </Button>
            <Button size="sm" onClick={handleSubmitDiagram} isLoading={submitting} disabled={!user}>
              <Send className="h-3.5 w-3.5" />
              Submit for Evaluation
            </Button>
          </div>
        </div>

        <canvas
          ref={canvasRef}
          width={900}
          height={440}
          onMouseDown={handleStart}
          onMouseMove={handleMove}
          onMouseUp={() => setDrawing(false)}
          onMouseLeave={() => setDrawing(false)}
          className="w-full rounded-xl border border-white/10 bg-[#0B0C0F] cursor-crosshair touch-none"
        />

        {notice && (
          <div className="flex items-start gap-2 rounded-xl border border-[#E5AD55]/30 bg-[#E5AD55]/10 p-3 text-xs text-[#E5AD55]">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{notice}</span>
          </div>
        )}
      </Card>
    </motion.div>
  );
}
