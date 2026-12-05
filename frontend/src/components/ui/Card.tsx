import type { ReactNode } from 'react';
import { motion } from 'framer-motion';

interface CardProps {
  id?: string;
  children: ReactNode;
  className?: string;
  hoverable?: boolean;
  goldGlow?: boolean;
}

export function Card({ id, children, className = '', hoverable = false, goldGlow = false }: CardProps) {
  return (
    <motion.div
      id={id}
      whileHover={hoverable ? { y: -3, transition: { duration: 0.2 } } : undefined}
      className={`glass-card rounded-2xl p-5 transition-colors ${
        hoverable ? 'hover:border-[#C9A45C]/30' : ''
      } ${goldGlow ? 'gold-border-glow' : ''} ${className}`}
    >
      {children}
    </motion.div>
  );
}
