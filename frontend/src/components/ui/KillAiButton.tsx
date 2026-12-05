import { OctagonX } from 'lucide-react';

interface KillAiButtonProps {
  onKill: () => void;
  label?: string;
}

export function KillAiButton({ onKill, label = 'Stop AI' }: KillAiButtonProps) {
  return (
    <button
      type="button"
      onClick={onKill}
      title="Manually stop the AI request if it is taking too long"
      className="inline-flex items-center gap-1.5 rounded-xl border border-[#E46D6D]/50 bg-[#E46D6D]/15 px-3 py-1.5 text-xs font-semibold text-[#E46D6D] hover:bg-[#E46D6D]/25 cursor-pointer transition-colors"
    >
      <OctagonX className="h-3.5 w-3.5" />
      {label}
    </button>
  );
}
