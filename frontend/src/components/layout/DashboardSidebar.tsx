"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChartLine,
  FlaskConical,
  GitBranch,
  GitPullRequest,
  LayoutDashboard,
  ShieldCheck,
  ScanSearch,
  X,
  type LucideIcon,
} from "lucide-react";

interface NavigationItem {
  label: string;
  href: string;
  icon: LucideIcon;
}

interface DashboardSidebarProps {
  mobileOpen: boolean;
  onClose: () => void;
}

const navigationItems: NavigationItem[] = [
  {
    label: "Overview",
    href: "/dashboard",
    icon: LayoutDashboard,
  },
  {
    label: "Repositories",
    href: "/dashboard/repositories",
    icon: GitBranch,
  },
  {
    label: "Pull Requests",
    href: "/dashboard/pull-requests",
    icon: GitPullRequest,
  },
  {
    label: "Code Reviews",
    href: "/dashboard/reviews",
    icon: ScanSearch,
  },
  {
    label: "Test Management",
    href: "/dashboard/tests",
    icon: FlaskConical,
  },
  {
    label: "Analytics",
    href: "/dashboard/analytics",
    icon: ChartLine,
  },
];

export default function DashboardSidebar({
  mobileOpen,
  onClose,
}: DashboardSidebarProps) {
  const pathname = usePathname();

  function isActive(href: string) {
    if (href === "/dashboard") {
      return pathname === href;
    }

    return pathname === href || pathname.startsWith(`${href}/`);
  }

  function renderNavigation() {
    return navigationItems.map((item) => {
      const Icon = item.icon;
      const active = isActive(item.href);

      return (
        <Link
          key={item.href}
          href={item.href}
          onClick={onClose}
          aria-current={active ? "page" : undefined}
          className={`flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition ${
            active
              ? "border border-blue-400/20 bg-blue-500/10 text-blue-400"
              : "text-slate-400 hover:bg-white/[0.05] hover:text-white"
          }`}
        >
          <Icon size={19} strokeWidth={1.8} />
          <span>{item.label}</span>
        </Link>
      );
    });
  }

  function renderSidebarContent() {
    return (
      <>
        <div className="flex h-20 shrink-0 items-center gap-3 border-b border-white/[0.07] px-6">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-400/20 bg-blue-500/10 text-blue-400">
            <ShieldCheck size={23} />
          </div>

          <span className="text-lg font-semibold tracking-tight text-white">
            CodeGuardian <span className="text-blue-400">AI</span>
          </span>
        </div>

        <div className="px-4 pt-8">
          <p className="mb-4 px-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
            Workspace
          </p>

          <nav className="space-y-1" aria-label="Main navigation">
            {renderNavigation()}
          </nav>
        </div>

        <div className="mt-auto border-t border-white/[0.07] p-5">
          <div className="rounded-xl border border-blue-400/10 bg-blue-500/[0.05] p-4">
            <div className="flex items-center gap-2 text-blue-400">
              <ShieldCheck size={17} />
              <span className="text-xs font-semibold">
                CodeGuardian AI
              </span>
            </div>

            <p className="mt-2 text-xs leading-5 text-slate-500">
              AI-powered code quality and automated testing.
            </p>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col border-r border-white/[0.07] bg-[#0b1220] md:flex">
        {renderSidebarContent()}
      </aside>

      {/* Mobile sidebar drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label="Close navigation overlay"
            onClick={onClose}
            className="absolute inset-0 bg-black/70 backdrop-blur-[2px]"
          />

          <aside
            id="mobile-dashboard-navigation"
            className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col border-r border-white/10 bg-[#0b1220] shadow-2xl"
          >
            <div className="flex h-16 shrink-0 items-center justify-between border-b border-white/[0.07] px-5">
              <span className="text-sm font-semibold text-white">
                Navigation
              </span>

              <button
                type="button"
                onClick={onClose}
                aria-label="Close navigation"
                className="rounded-lg p-2 text-slate-400 transition hover:bg-white/5 hover:text-white"
              >
                <X size={20} />
              </button>
            </div>

            <div className="overflow-y-auto pb-6">
              <nav
                className="space-y-1 px-4 pt-6"
                aria-label="Mobile navigation"
              >
                {renderNavigation()}
              </nav>
            </div>
          </aside>
        </div>
      )}
    </>
  );
}
