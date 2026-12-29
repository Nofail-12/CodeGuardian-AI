"use client";

import { usePathname } from "next/navigation";
import { LogOut, Menu, ShieldCheck } from "lucide-react";
import { useDashboard } from "@/context/DashboardContext";
import Image from "next/image";

interface DashboardHeaderProps {
  onMenuClick: () => void;
  mobileMenuOpen: boolean;
}

const pageTitles: Record<string, string> = {
  "/dashboard": "Overview",
  "/dashboard/repositories": "Repositories",
  "/dashboard/pull-requests": "Pull Requests",
  "/dashboard/reviews": "Code Reviews",
  "/dashboard/tests": "Test Management",
  "/dashboard/analytics": "Analytics",
};

export default function DashboardHeader({
  onMenuClick,
  mobileMenuOpen,
}: DashboardHeaderProps) {
  const pathname = usePathname();
  const { user, handleLogout } = useDashboard();

  const title =
    pageTitles[pathname] ??
    (pathname.startsWith("/dashboard/reviews/")
      ? "Review Details"
      : "Dashboard");

  const initials = user?.github_username
    ? user.github_username.slice(0, 2).toUpperCase()
    : "CG";

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-white/[0.07] bg-[#080d18]/95 px-4 backdrop-blur-xl sm:px-8 lg:px-10">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          aria-label="Open navigation"
          aria-controls="mobile-dashboard-navigation"
          aria-expanded={mobileMenuOpen}
          className="rounded-lg border border-white/10 p-2 text-slate-300 transition hover:bg-white/5 hover:text-white md:hidden"
        >
          <Menu size={20} />
        </button>

        <div className="hidden rounded-lg border border-blue-400/20 bg-blue-500/10 p-2 text-blue-400 sm:block">
          <ShieldCheck size={18} />
        </div>

        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-white">
            {title}
          </p>
          <p className="hidden text-[11px] text-slate-500 sm:block">
            CodeGuardian AI Workspace
          </p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-3 sm:gap-4">
        <div className="flex items-center gap-2.5">
          {user?.avatar_url ? (
            <Image
              src={user.avatar_url}
              alt={`${user.github_username} avatar`}
              width={32}
              height={32}
              unoptimized
              className="h-8 w-8 rounded-full border border-white/10 object-cover"
            />
          ) : (
            <div className="flex h-8 w-8 items-center justify-center rounded-full border border-blue-400/20 bg-blue-500/10 text-xs font-semibold text-blue-400">
              {initials}
            </div>
          )}

          <span className="hidden max-w-36 truncate text-sm font-medium text-slate-300 sm:block">
            {user?.github_username ?? "Developer"}
          </span>
        </div>

        <div className="h-6 w-px bg-white/10" />

        <button
          type="button"
          onClick={() => void handleLogout()}
          title="Sign out"
          aria-label="Sign out"
          className="rounded-lg border border-white/10 p-2 text-slate-400 transition hover:border-red-400/20 hover:bg-red-500/10 hover:text-red-400"
        >
          <LogOut size={17} />
        </button>
      </div>
    </header>
  );
}
