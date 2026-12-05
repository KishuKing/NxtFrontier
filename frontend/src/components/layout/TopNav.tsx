import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Bell, ChevronRight, LogOut, Menu, Search, Settings, User } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import { ROUTE_TITLES } from '../../lib/navigation';

interface TopNavProps {
  onOpenMobileMenu: () => void;
}

export function TopNav({ onOpenMobileMenu }: TopNavProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, signOut } = useAuth();
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const pageTitle = ROUTE_TITLES[location.pathname] ?? 'Workspace';

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-white/[0.07] glass-panel px-4 sm:px-6">
      {/* Left: Mobile drawer trigger + Breadcrumb */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded-lg p-2 text-[#A5A6AD] hover:bg-white/5 hover:text-[#F5F2EA] lg:hidden cursor-pointer"
        >
          <Menu className="h-5 w-5" />
        </button>

        <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-sm">
          <Link to="/dashboard" className="text-[#A5A6AD] hover:text-[#F5F2EA] transition-colors">
            LearnSphere
          </Link>
          <ChevronRight className="h-3.5 w-3.5 text-[#A5A6AD]/60" />
          <span className="font-medium text-[#E5C985]">{pageTitle}</span>
        </nav>
      </div>

      {/* Right: Global Search, Notifications, Profile */}
      <div className="flex items-center gap-2.5 sm:gap-3">
        <div className="relative hidden md:block">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#A5A6AD]" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search subjects, topics, documents..."
            aria-label="Global search"
            className="h-9 w-64 rounded-xl border border-white/10 bg-[#0B0C0F]/70 pl-9 pr-3 text-xs text-[#F5F2EA] placeholder:text-[#A5A6AD]/70 focus:border-[#C9A45C]/50 focus:outline-none"
          />
        </div>

        {/* Notifications */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setNotifOpen((v) => !v);
              setProfileOpen(false);
            }}
            aria-label="Notifications"
            className="relative rounded-xl border border-white/[0.08] bg-[#171A20] p-2 text-[#A5A6AD] hover:border-[#C9A45C]/40 hover:text-[#F5F2EA] cursor-pointer"
          >
            <Bell className="h-4 w-4" />
          </button>

          <AnimatePresence>
            {notifOpen && (
              <motion.div
                initial={{ opacity: 0, y: 6, scale: 0.97 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 4, scale: 0.97 }}
                transition={{ duration: 0.16 }}
                className="absolute right-0 mt-2 w-72 rounded-2xl border border-white/10 bg-[#171A20] p-4 shadow-2xl"
              >
                <p className="text-xs font-semibold uppercase tracking-wider text-[#E5C985]">
                  Notifications
                </p>
                <p className="mt-2 text-xs text-[#A5A6AD]">
                  No new alerts. Document processing updates and study reminders will appear here.
                </p>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* Profile Menu */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setProfileOpen((v) => !v);
              setNotifOpen(false);
            }}
            aria-label="User profile menu"
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#C9A45C]/40 bg-[#171A20] text-[#E5C985] hover:bg-[#1E222A] cursor-pointer"
          >
            <User className="h-4 w-4" />
          </button>

          <AnimatePresence>
            {profileOpen && (
              <motion.div
                initial={{ opacity: 0, y: 6, scale: 0.97 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 4, scale: 0.97 }}
                transition={{ duration: 0.16 }}
                className="absolute right-0 mt-2 w-52 rounded-2xl border border-white/10 bg-[#171A20] p-2 shadow-2xl"
              >
                <Link
                  to="/settings"
                  onClick={() => setProfileOpen(false)}
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs text-[#F5F2EA] hover:bg-white/5"
                >
                  <Settings className="h-3.5 w-3.5 text-[#C9A45C]" />
                  Settings & Preferences
                </Link>
                {user ? (
                  <button
                    type="button"
                    onClick={async () => {
                      setProfileOpen(false);
                      await signOut();
                      navigate('/login');
                    }}
                    className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-xs text-[#E46D6D] hover:bg-[#E46D6D]/10 cursor-pointer"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign Out
                  </button>
                ) : (
                  <Link
                    to="/login"
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs text-[#A5A6AD] hover:bg-white/5 hover:text-[#F5F2EA]"
                  >
                    <User className="h-3.5 w-3.5 text-[#C9A45C]" />
                    Sign In
                  </Link>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </header>
  );
}
