import type { ReactNode } from 'react';

type BadgeTone = 'gold' | 'success' | 'warning' | 'error' | 'neutral';

interface BadgeProps {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  gold: 'bg-[#C9A45C]/15 text-[#E5C985] border-[#C9A45C]/30',
  success: 'bg-[#56B98A]/15 text-[#56B98A] border-[#56B98A]/30',
  warning: 'bg-[#E5AD55]/15 text-[#E5AD55] border-[#E5AD55]/30',
  error: 'bg-[#E46D6D]/15 text-[#E46D6D] border-[#E46D6D]/30',
  neutral: 'bg-white/5 text-[#A5A6AD] border-white/10',
};

export function Badge({ children, tone = 'neutral', className = '' }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
