import {
  BarChart3,
  BookOpen,
  ClipboardCheck,
  FolderOpen,
  Layers,
  LayoutDashboard,
  MessageSquareText,
  PenTool,
  Settings,
  type LucideIcon,
} from 'lucide-react';

export interface NavItem {
  label: string;
  path: string;
  icon: LucideIcon;
  badge?: string;
}

export const SIDEBAR_NAV_ITEMS: NavItem[] = [
  { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
  { label: 'My Library', path: '/library', icon: FolderOpen },
  { label: 'My Learning', path: '/learning-space', icon: BookOpen },
  { label: 'Assessments', path: '/assessments', icon: ClipboardCheck },
  { label: 'AI Tutor', path: '/tutor', icon: MessageSquareText },
  { label: 'Learning Progress', path: '/progress', icon: BarChart3 },
  { label: 'Flashcards', path: '/flashcards', icon: Layers },
  { label: 'Diagram Practice', path: '/diagram-practice', icon: PenTool },
  { label: 'Settings', path: '/settings', icon: Settings },
];

export const ROUTE_TITLES: Record<string, string> = {
  '/dashboard': 'Dashboard',
  '/library': 'My Library',
  '/learning-space': 'My Learning',
  '/assessments': 'Assessment Centre',
  '/tutor': 'AI Tutor',
  '/progress': 'Learning Progress',
  '/flashcards': 'Flashcards',
  '/diagram-practice': 'Diagram Practice',
  '/settings': 'Settings',
};
