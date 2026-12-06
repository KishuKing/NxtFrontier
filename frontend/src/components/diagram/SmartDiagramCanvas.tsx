import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import {
  ArrowUpRight,
  Circle,
  Eraser,
  Pencil,
  Redo2,
  Square,
  Trash2,
  Undo2,
} from 'lucide-react';

export type DiagramTool = 'pen' | 'arrow' | 'rect' | 'circle' | 'eraser';

export interface DiagramPoint {
  x: number;
  y: number;
}

export interface DiagramStroke {
  id: string;
  tool: DiagramTool;
  shape_type: 'freehand' | 'line' | 'arrow' | 'rect' | 'circle';
  color: string;
  width: number;
  points: DiagramPoint[];
  snapped: boolean;
  angle_deg: number | null;
}

export interface SmartDiagramCanvasHandle {
  exportPng: () => string;
  getStrokes: () => DiagramStroke[];
  clear: () => void;
}

interface SmartDiagramCanvasProps {
  onStrokesChange?: (strokes: DiagramStroke[]) => void;
}

const COLORS = ['#f8fafc', '#818cf8', '#34d399', '#fbbf24', '#f87171', '#38bdf8'];
const WIDTHS = [
  { label: 'Thin', value: 2 },
  { label: 'Medium', value: 4 },
  { label: 'Thick', value: 7 },
];

function pointToLineDistance(p: DiagramPoint, a: DiagramPoint, b: DiagramPoint): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) return Math.hypot(p.x - a.x, p.y - a.y);
  const t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / lenSq;
  const projX = a.x + t * dx;
  const projY = a.y + t * dy;
  return Math.hypot(p.x - projX, p.y - projY);
}

function snapAngle(a: DiagramPoint, b: DiagramPoint): { end: DiagramPoint; angleDeg: number } {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = Math.hypot(dx, dy);
  const rawDeg = (Math.atan2(dy, dx) * 180) / Math.PI;
  const snapTargets = [0, 45, 90, 135, 180, -45, -90, -135, -180];
  for (const target of snapTargets) {
    if (Math.abs(rawDeg - target) <= 8) {
      const rad = (target * Math.PI) / 180;
      return {
        end: { x: a.x + len * Math.cos(rad), y: a.y + len * Math.sin(rad) },
        angleDeg: target,
      };
    }
  }
  return { end: b, angleDeg: Math.round(rawDeg) };
}

function analyzeAndCorrectStroke(
  tool: DiagramTool,
  points: DiagramPoint[],
  color: string,
  width: number,
): DiagramStroke {
  const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

  if (tool === 'rect' && points.length >= 2) {
    const start = points[0];
    const end = points[points.length - 1];
    return { id, tool, shape_type: 'rect', color, width, points: [start, end], snapped: true, angle_deg: 0 };
  }
  if (tool === 'circle' && points.length >= 2) {
    const start = points[0];
    const end = points[points.length - 1];
    return { id, tool, shape_type: 'circle', color, width, points: [start, end], snapped: true, angle_deg: null };
  }
  if (tool === 'arrow' && points.length >= 2) {
    const start = points[0];
    const { end, angleDeg } = snapAngle(start, points[points.length - 1]);
    return { id, tool, shape_type: 'arrow', color, width, points: [start, end], snapped: true, angle_deg: angleDeg };
  }

  if (tool === 'pen' && points.length >= 5) {
    const start = points[0];
    const end = points[points.length - 1];
    const chord = Math.hypot(end.x - start.x, end.y - start.y);

    if (chord > 25) {
      const devs = points.map((p) => pointToLineDistance(p, start, end));
      const maxDev = Math.max(...devs);
      const meanDev = devs.reduce((s, d) => s + d, 0) / devs.length;

      if (maxDev / chord < 0.085 && meanDev / chord < 0.045) {
        const snapped = snapAngle(start, end);
        return {
          id,
          tool,
          shape_type: 'line',
          color,
          width,
          points: [start, snapped.end],
          snapped: true,
          angle_deg: snapped.angleDeg,
        };
      }
    }

    // Closed pen stroke -> circle or box recognition
    const xs = points.map((p) => p.x);
    const ys = points.map((p) => p.y);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const boxW = maxX - minX;
    const boxH = maxY - minY;
    const diag = Math.hypot(boxW, boxH);

    if (diag > 40 && Math.hypot(end.x - start.x, end.y - start.y) < diag * 0.25) {
      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      const r = (boxW + boxH) / 4;
      const radialDevs = points.map((p) => Math.abs(Math.hypot(p.x - cx, p.y - cy) - r) / (r || 1));
      const meanRadial = radialDevs.reduce((s, d) => s + d, 0) / radialDevs.length;
      if (meanRadial < 0.18 && Math.abs(boxW - boxH) / Math.max(boxW, boxH) < 0.3) {
        return {
          id,
          tool,
          shape_type: 'circle',
          color,
          width,
          points: [{ x: minX, y: minY }, { x: maxX, y: maxY }],
          snapped: true,
          angle_deg: null,
        };
      }
      return {
        id,
        tool,
        shape_type: 'rect',
        color,
        width,
        points: [{ x: minX, y: minY }, { x: maxX, y: maxY }],
        snapped: true,
        angle_deg: 0,
      };
    }
  }

  return { id, tool, shape_type: 'freehand', color, width, points, snapped: false, angle_deg: null };
}

function drawStroke(ctx: CanvasRenderingContext2D, stroke: DiagramStroke) {
  if (stroke.points.length === 0) return;
  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.lineWidth = stroke.tool === 'eraser' ? stroke.width * 3 : stroke.width;
  ctx.strokeStyle = stroke.tool === 'eraser' ? '#090d16' : stroke.color;

  const pts = stroke.points;

  if (stroke.shape_type === 'rect' && pts.length >= 2) {
    const [a, b] = [pts[0], pts[pts.length - 1]];
    ctx.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
  } else if (stroke.shape_type === 'circle' && pts.length >= 2) {
    const [a, b] = [pts[0], pts[pts.length - 1]];
    const cx = (a.x + b.x) / 2;
    const cy = (a.y + b.y) / 2;
    const rx = Math.abs(b.x - a.x) / 2;
    const ry = Math.abs(b.y - a.y) / 2;
    ctx.beginPath();
    ctx.ellipse(cx, cy, Math.max(2, rx), Math.max(2, ry), 0, 0, Math.PI * 2);
    ctx.stroke();
  } else if ((stroke.shape_type === 'line' || stroke.shape_type === 'arrow') && pts.length >= 2) {
    const [a, b] = [pts[0], pts[pts.length - 1]];
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();

    if (stroke.shape_type === 'arrow') {
      const angle = Math.atan2(b.y - a.y, b.x - a.x);
      const headLen = 12 + stroke.width;
      ctx.beginPath();
      ctx.moveTo(b.x, b.y);
      ctx.lineTo(b.x - headLen * Math.cos(angle - Math.PI / 6), b.y - headLen * Math.sin(angle - Math.PI / 6));
      ctx.moveTo(b.x, b.y);
      ctx.lineTo(b.x - headLen * Math.cos(angle + Math.PI / 6), b.y - headLen * Math.sin(angle + Math.PI / 6));
      ctx.stroke();
    }
  } else {
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length - 1; i++) {
      const midX = (pts[i].x + pts[i + 1].x) / 2;
      const midY = (pts[i].y + pts[i + 1].y) / 2;
      ctx.quadraticCurveTo(pts[i].x, pts[i].y, midX, midY);
    }
    const last = pts[pts.length - 1];
    ctx.lineTo(last.x, last.y);
    ctx.stroke();
  }

  ctx.restore();
}

export const SmartDiagramCanvas = forwardRef<SmartDiagramCanvasHandle, SmartDiagramCanvasProps>(
  ({ onStrokesChange }, ref) => {
    const canvasRef = useRef<HTMLCanvasElement | null>(null);
    const [tool, setTool] = useState<DiagramTool>('pen');
    const [color, setColor] = useState<string>(COLORS[0]);
    const [width, setWidth] = useState<number>(4);
    const [strokes, setStrokes] = useState<DiagramStroke[]>([]);
    const [redoStack, setRedoStack] = useState<DiagramStroke[]>([]);
    const activePointsRef = useRef<DiagramPoint[]>([]);
    const isDrawingRef = useRef(false);

    const redraw = (list: DiagramStroke[], preview?: DiagramStroke | null) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.fillStyle = '#090d16';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      list.forEach((s) => drawStroke(ctx, s));
      if (preview) drawStroke(ctx, preview);
    };

    useEffect(() => {
      redraw(strokes);
      onStrokesChange?.(strokes);
    }, [strokes]);

    useImperativeHandle(ref, () => ({
      exportPng: () => canvasRef.current?.toDataURL('image/png') || '',
      getStrokes: () => strokes,
      clear: () => {
        setStrokes([]);
        setRedoStack([]);
      },
    }));

    const getPos = (e: React.PointerEvent<HTMLCanvasElement>): DiagramPoint => {
      const rect = e.currentTarget.getBoundingClientRect();
      const scaleX = e.currentTarget.width / rect.width;
      const scaleY = e.currentTarget.height / rect.height;
      return {
        x: (e.clientX - rect.left) * scaleX,
        y: (e.clientY - rect.top) * scaleY,
      };
    };

    const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
      e.currentTarget.setPointerCapture(e.pointerId);
      isDrawingRef.current = true;
      activePointsRef.current = [getPos(e)];
    };

    const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
      if (!isDrawingRef.current) return;
      activePointsRef.current.push(getPos(e));
      const preview: DiagramStroke = {
        id: 'preview',
        tool,
        shape_type:
          tool === 'rect' ? 'rect' : tool === 'circle' ? 'circle' : tool === 'arrow' ? 'arrow' : 'freehand',
        color,
        width,
        points: activePointsRef.current,
        snapped: false,
        angle_deg: null,
      };
      redraw(strokes, preview);
    };

    const handlePointerUp = () => {
      if (!isDrawingRef.current) return;
      isDrawingRef.current = false;
      const pts = activePointsRef.current;
      activePointsRef.current = [];
      if (pts.length === 0) return;

      const corrected = analyzeAndCorrectStroke(tool, pts, color, width);
      setStrokes((prev) => [...prev, corrected]);
      setRedoStack([]);
    };

    return (
      <div className="space-y-3">
        {/* Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/10 bg-white/5 p-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                { id: 'pen', label: 'Pen', icon: Pencil },
                { id: 'arrow', label: 'Arrow', icon: ArrowUpRight },
                { id: 'rect', label: 'Box', icon: Square },
                { id: 'circle', label: 'Circle', icon: Circle },
                { id: 'eraser', label: 'Eraser', icon: Eraser },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTool(id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                  tool === id
                    ? 'bg-indigo-600 text-white'
                    : 'bg-slate-900/70 text-slate-300 hover:bg-white/10'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {COLORS.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setColor(c)}
                className={`h-5 w-5 rounded-full border transition ${
                  color === c ? 'scale-110 border-white ring-2 ring-indigo-400' : 'border-white/20'
                }`}
                style={{ backgroundColor: c }}
              />
            ))}

            <div className="mx-1 h-4 w-px bg-white/10" />

            {WIDTHS.map((w) => (
              <button
                key={w.label}
                type="button"
                onClick={() => setWidth(w.value)}
                className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                  width === w.value
                    ? 'bg-indigo-500/30 text-indigo-200'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {w.label}
              </button>
            ))}

            <div className="mx-1 h-4 w-px bg-white/10" />

            <button
              type="button"
              disabled={strokes.length === 0}
              onClick={() => {
                const last = strokes[strokes.length - 1];
                if (!last) return;
                setStrokes((prev) => prev.slice(0, -1));
                setRedoStack((prev) => [...prev, last]);
              }}
              className="rounded-lg border border-white/10 p-1.5 text-slate-300 hover:bg-white/10 disabled:opacity-40"
              title="Undo"
            >
              <Undo2 className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              disabled={redoStack.length === 0}
              onClick={() => {
                const next = redoStack[redoStack.length - 1];
                if (!next) return;
                setRedoStack((prev) => prev.slice(0, -1));
                setStrokes((prev) => [...prev, next]);
              }}
              className="rounded-lg border border-white/10 p-1.5 text-slate-300 hover:bg-white/10 disabled:opacity-40"
              title="Redo"
            >
              <Redo2 className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => {
                setStrokes([]);
                setRedoStack([]);
              }}
              className="rounded-lg border border-rose-500/30 p-1.5 text-rose-300 hover:bg-rose-500/10"
              title="Clear"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Canvas */}
        <div className="overflow-hidden rounded-2xl border border-white/10 bg-[#090d16]">
          <canvas
            ref={canvasRef}
            width={960}
            height={520}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerCancel={handlePointerUp}
            className="h-[420px] w-full cursor-crosshair touch-none"
          />
        </div>
      </div>
    );
  },
);
