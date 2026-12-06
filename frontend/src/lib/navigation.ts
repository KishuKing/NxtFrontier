import {
  BarChart3,
  BookOpen,
  ClipboardCheck,
  FolderOpen,
  LayoutDashboard,
  MessageSquareText,
  Network,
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
  { label: 'Knowledge Network', path: '/knowledge-network', icon: Network },
  { label: 'Assessments', path: '/assessments', icon: ClipboardCheck },
  { label: 'AI Tutor', path: '/tutor', icon: MessageSquareText },
  { label: 'Learning Progress', path: '/progress', icon: BarChart3 },
  { label: 'Diagram Practice', path: '/diagram-practice', icon: PenTool },
  { label: 'Settings', path: '/settings', icon: Settings },
];

export const ROUTE_TITLES: Record<string, string> = {
  '/dashboard': 'Dashboard',
  '/library': 'My Library',
  '/learning-space': 'My Learning',
  '/knowledge-network': 'Knowledge Network',
  '/assessments': 'Assessment Centre',
  '/tutor': 'AI Tutor',
  '/progress': 'Learning Progress',
  '/diagram-practice': 'Diagram Practice',
  '/settings': 'Settings',
};
