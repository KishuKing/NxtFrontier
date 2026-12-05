import { AnimatePresence, motion } from 'framer-motion';
import { ChevronLeft, ChevronRight, Sparkles, X } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import { drawerVariants } from '../../lib/motion';
import { SIDEBAR_NAV_ITEMS } from '../../lib/navigation';

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function SidebarContent({
  collapsed,
  onToggleCollapse,
  onNavigate,
  isMobile = false,
}: {
  collapsed: boolean;
  onToggleCollapse?: () => void;
  onNavigate?: () => void;
  isMobile?: boolean;
}) {
  const { user, profile } = useAuth();
  const displayName = profile?.full_name || user?.email || 'Guest Learner';
  const initials = displayName
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="flex h-full flex-col justify-between bg-[#121419] border-r border-white/[0.07]">
      <div>
        {/* Brand Header */}
        <div className="flex h-16 items-center justify-between px-4 border-b border-white/[0.06]">
          <NavLink
            to="/dashboard"
            onClick={onNavigate}
            className="flex items-center gap-3 overflow-hidden"
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#C9A45C] to-[#E5C985] text-[#0B0C0F] shadow-[0_0_20px_rgba(201,164,92,0.35)]">
              <Sparkles className="h-5 w-5" />
            </div>
            {(!collapsed || isMobile) && (
              <div className="truncate">
                <span className="font-display text-xl font-semibold tracking-wide text-[#F5F2EA]">
                  LearnSphere
                </span>
                <span className="ml-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#C9A45C]">
                  AI
                </span>
              </div>
            )}
          </NavLink>

          {isMobile ? (
            <button
              type="button"
              onClick={onNavigate}
              aria-label="Close navigation menu"
              className="rounded-lg p-1.5 text-[#A5A6AD] hover:bg-white/5 hover:text-[#F5F2EA] cursor-pointer"
            >
              <X className="h-5 w-5" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="hidden lg:flex rounded-lg p-1.5 text-[#A5A6AD] hover:bg-white/5 hover:text-[#F5F2EA] cursor-pointer"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </button>
          )}
        </div>

        {/* Navigation Links */}
        <nav aria-label="Main navigation" className="mt-4 space-y-1 px-3">
          {SIDEBAR_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                onClick={onNavigate}
                title={collapsed && !isMobile ? item.label : undefined}
                className={({ isActive }) =>
                  `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all ${
                    isActive
                      ? 'bg-[#C9A45C]/12 text-[#E5C985] border border-[#C9A45C]/25'
                      : 'text-[#A5A6AD] hover:bg-white/[0.04] hover:text-[#F5F2EA] border border-transparent'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon
                      className={`h-4 w-4 shrink-0 transition-colors ${
                        isActive ? 'text-[#E5C985]' : 'text-[#A5A6AD] group-hover:text-[#F5F2EA]'
                      }`}
                    />
                    {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      {/* Bottom Profile Slot */}
      <div className="border-t border-white/[0.06] p-3">
        <NavLink
          to="/settings"
          onClick={onNavigate}
          className="flex items-center gap-3 rounded-xl p-2 transition-colors hover:bg-white/[0.04]"
        >
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#C9A45C]/40 bg-[#171A20] text-xs font-semibold text-[#E5C985]">
            {initials}
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-[#F5F2EA]">{displayName}</p>
              <p className="truncate text-xs text-[#A5A6AD]">
                {user ? `Level ${profile?.level ?? 1} • ${profile?.xp ?? 0} XP` : 'Sign in to sync'}
              </p>
            </div>
          )}
        </NavLink>
      </div>
    </div>
  );
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  return (
    <>
      {/* Desktop Sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 76 : 256 }}
        transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
        className="hidden lg:block shrink-0 h-screen sticky top-0 z-30"
      >
        <SidebarContent collapsed={collapsed} onToggleCollapse={onToggleCollapse} />
      </motion.aside>

      {/* Mobile Animated Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={onCloseMobile}
              className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            />
            <motion.aside
              variants={drawerVariants}
              initial="hidden"
              animate="visible"
              exit="exit"
              className="relative z-10 h-full w-72"
            >
              <SidebarContent collapsed={false} isMobile onNavigate={onCloseMobile} />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </>
  );
}
