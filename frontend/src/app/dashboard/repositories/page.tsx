
"use client";

import {
  GitBranch,
  GitFork,
  LockKeyhole,
  RefreshCw,
  UnlockKeyhole,
  ExternalLink,
  AlertCircle,
} from "lucide-react";

import { useDashboard } from "@/context/DashboardContext";

export default function RepositoriesPage() {
  const {
    repositories,
    repositoriesLoading,
    repositoryError,
    handleSyncRepositories,
  } = useDashboard();

  return (
    <main className="mx-auto max-w-[1600px] px-5 py-8 sm:px-8 lg:px-10">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span>Workspace</span>
            <span>/</span>
            <span className="text-slate-300">Repositories</span>
          </div>

          <h1 className="mt-4 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Repositories
          </h1>

          <p className="mt-2 text-sm text-slate-400">
            Manage your connected GitHub repositories and review their
            configuration.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleSyncRepositories()}
          disabled={repositoriesLoading}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RefreshCw
            size={16}
            className={repositoriesLoading ? "animate-spin" : ""}
          />
          {repositoriesLoading ? "Synchronizing..." : "Sync repositories"}
        </button>
      </div>

      <div className="mb-6 grid gap-4 sm:grid-cols-2">
        <div className="rounded-2xl border border-white/[0.07] bg-[#101a2b] p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm text-slate-400">Connected repositories</p>
            <div className="rounded-xl bg-blue-500/10 p-2.5 text-blue-400">
              <GitBranch size={19} />
            </div>
          </div>
          <p className="mt-5 text-3xl font-semibold text-white">
            {repositories.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Repositories available in your workspace
          </p>
        </div>

        <div className="rounded-2xl border border-white/[0.07] bg-[#101a2b] p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm text-slate-400">Private repositories</p>
            <div className="rounded-xl bg-amber-500/10 p-2.5 text-amber-400">
              <LockKeyhole size={19} />
            </div>
          </div>
          <p className="mt-5 text-3xl font-semibold text-white">
            {repositories.filter((repository) => repository.is_private).length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Private repositories connected to CodeGuardian AI
          </p>
        </div>
      </div>

      {repositoryError && (
        <div
          role="alert"
          className="mb-6 flex items-start gap-3 rounded-xl border border-red-400/20 bg-red-500/[0.06] p-4 text-sm text-red-300"
        >
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <p>{repositoryError}</p>
        </div>
      )}

      <section className="overflow-hidden rounded-2xl border border-white/[0.07] bg-[#101a2b]">
        <div className="flex items-center justify-between border-b border-white/[0.07] px-5 py-5 sm:px-6">
          <div>
            <h2 className="font-semibold text-white">Your repositories</h2>
            <p className="mt-1 text-xs text-slate-500">
              GitHub repositories synchronized with your account
            </p>
          </div>
          <GitFork size={19} className="text-slate-500" />
        </div>

        {repositoriesLoading && repositories.length === 0 ? (
          <div className="p-10 text-center">
            <RefreshCw
              size={22}
              className="mx-auto animate-spin text-blue-400"
            />
            <p className="mt-3 text-sm text-slate-400">
              Loading repositories...
            </p>
          </div>
        ) : repositories.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <GitBranch size={30} className="mx-auto text-slate-600" />
            <h3 className="mt-4 font-medium text-white">
              No repositories found
            </h3>
            <p className="mx-auto mt-2 max-w-sm text-sm text-slate-500">
              Synchronize your GitHub account to discover repositories and
              make them available for AI code reviews.
            </p>
            <button
              type="button"
              onClick={() => void handleSyncRepositories()}
              disabled={repositoriesLoading}
              className="mt-5 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50"
            >
              Synchronize GitHub
            </button>
          </div>
        ) : (
          <div className="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-3 sm:p-6">
            {repositories.map((repository) => (
              <article
                key={repository.id}
                className="rounded-xl border border-white/[0.07] bg-[#0b1423] p-5 transition hover:border-blue-400/20"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="rounded-xl border border-blue-400/10 bg-blue-500/[0.07] p-2.5 text-blue-400">
                      <GitBranch size={19} />
                    </div>
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-semibold text-white">
                        {repository.full_name}
                      </h3>
                      <p className="mt-1 text-xs text-slate-500">
                        Repository
                      </p>
                    </div>
                  </div>

                  <span
                    className={`shrink-0 rounded-lg border px-2 py-1 text-[10px] font-medium ${
                      repository.is_private
                        ? "border-amber-400/20 bg-amber-500/10 text-amber-400"
                        : "border-emerald-400/20 bg-emerald-500/10 text-emerald-400"
                    }`}
                  >
                    {repository.is_private ? "Private" : "Public"}
                  </span>
                </div>

                <div className="mt-6 flex items-center justify-between border-t border-white/[0.06] pt-4">
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <GitFork size={14} />
                    <span>{repository.default_branch}</span>
                  </div>

                  <a
                    href={`https://github.com/${repository.full_name}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`Open ${repository.full_name} on GitHub`}
                    className="rounded-lg p-2 text-slate-500 transition hover:bg-white/5 hover:text-blue-400"
                  >
                    <ExternalLink size={16} />
                  </a>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <div className="mt-5 flex items-center gap-2 text-xs text-slate-500">
        {repositories.some((repository) => repository.is_private) ? (
          <LockKeyhole size={14} />
        ) : (
          <UnlockKeyhole size={14} />
        )}
        <span>
          Repository visibility is synchronized from GitHub.
        </span>
      </div>
    </main>
  );
}
