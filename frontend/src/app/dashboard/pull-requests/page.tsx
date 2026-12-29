
"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  GitPullRequest,
  RefreshCw,
  Search,
  ScanSearch,
  ExternalLink,
  AlertCircle,
  CheckCircle2,
  Clock3,
  XCircle,
  LoaderCircle,
} from "lucide-react";

import { useDashboard } from "@/context/DashboardContext";

type Filter = "all" | "open" | "closed";

function ReviewStatus({ status }: { status: string }) {
  const styles: Record<string, string> = {
    completed: "border-emerald-400/20 bg-emerald-500/10 text-emerald-400",
    failed: "border-red-400/20 bg-red-500/10 text-red-400",
    pending: "border-amber-400/20 bg-amber-500/10 text-amber-400",
    in_progress: "border-blue-400/20 bg-blue-500/10 text-blue-400",
  };

  const icons: Record<string, typeof CheckCircle2> = {
    completed: CheckCircle2,
    failed: XCircle,
    pending: Clock3,
    in_progress: LoaderCircle,
  };

  const Icon = icons[status] ?? Clock3;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs capitalize ${
        styles[status] ?? "border-white/10 bg-white/5 text-slate-400"
      }`}
    >
      <Icon size={13} />
      {status.replace("_", " ")}
    </span>
  );
}

export default function PullRequestsPage() {
  const {
    pullRequests,
    pullRequestsLoading,
    pullRequestError,
    repositories,
    reviews,
    reviewLoading,
    reviewErrors,
    handleSyncPullRequests,
    handleStartReview,
  } = useDashboard();

  const [filter, setFilter] = useState<Filter>("all");
  const [search, setSearch] = useState("");

  const repositoryNames = useMemo(
    () =>
      new Map(
        repositories.map((repository) => [
          repository.id,
          repository.full_name,
        ]),
      ),
    [repositories],
  );

  const filteredPullRequests = useMemo(() => {
    return pullRequests.filter((pullRequest) => {
      const matchesFilter =
        filter === "all" ||
        pullRequest.state.toLowerCase() === filter;

      const repositoryName =
        repositoryNames.get(pullRequest.repository_id) ?? "";

      const matchesSearch =
        pullRequest.title.toLowerCase().includes(search.toLowerCase()) ||
        repositoryName.toLowerCase().includes(search.toLowerCase()) ||
        String(pullRequest.pr_number).includes(search);

      return matchesFilter && matchesSearch;
    });
  }, [pullRequests, filter, search, repositoryNames]);

  const openCount = pullRequests.filter(
    (pullRequest) => pullRequest.state.toLowerCase() === "open",
  ).length;

  const closedCount = pullRequests.length - openCount;

  return (
    <main className="mx-auto max-w-[1600px] px-5 py-8 sm:px-8 lg:px-10">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span>Workspace</span>
            <span>/</span>
            <span className="text-slate-300">Pull Requests</span>
          </div>

          <h1 className="mt-4 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Pull Requests
          </h1>

          <p className="mt-2 text-sm text-slate-400">
            Review your GitHub pull requests with AI-powered code analysis.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleSyncPullRequests()}
          disabled={pullRequestsLoading}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RefreshCw
            size={16}
            className={pullRequestsLoading ? "animate-spin" : ""}
          />
          {pullRequestsLoading ? "Synchronizing..." : "Sync pull requests"}
        </button>
      </div>

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        {[
          {
            label: "Total pull requests",
            value: pullRequests.length,
            icon: GitPullRequest,
            color: "text-blue-400",
            background: "bg-blue-500/10",
          },
          {
            label: "Open",
            value: openCount,
            icon: Clock3,
            color: "text-emerald-400",
            background: "bg-emerald-500/10",
          },
          {
            label: "Closed",
            value: closedCount,
            icon: CheckCircle2,
            color: "text-slate-300",
            background: "bg-white/[0.06]",
          },
        ].map((stat) => {
          const Icon = stat.icon;

          return (
            <div
              key={stat.label}
              className="rounded-2xl border border-white/[0.07] bg-[#101a2b] p-5"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm text-slate-400">{stat.label}</p>
                <div className={`rounded-xl p-2.5 ${stat.background} ${stat.color}`}>
                  <Icon size={19} />
                </div>
              </div>
              <p className="mt-5 text-3xl font-semibold text-white">
                {stat.value}
              </p>
            </div>
          );
        })}
      </div>

      {pullRequestError && (
        <div
          role="alert"
          className="mb-6 flex items-center gap-3 rounded-xl border border-red-400/20 bg-red-500/[0.06] p-4 text-sm text-red-300"
        >
          <AlertCircle size={18} />
          {pullRequestError}
        </div>
      )}

      <section className="overflow-hidden rounded-2xl border border-white/[0.07] bg-[#101a2b]">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/[0.07] px-5 py-5 sm:px-6">
          <div>
            <h2 className="font-semibold text-white">All pull requests</h2>
            <p className="mt-1 text-xs text-slate-500">
              Select a pull request to run an AI code review.
            </p>
          </div>

          <div className="relative w-full sm:w-64">
            <Search
              size={16}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
            />
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search pull requests..."
              aria-label="Search pull requests"
              className="w-full rounded-xl border border-white/10 bg-[#0b1423] py-2.5 pl-9 pr-3 text-sm text-white outline-none placeholder:text-slate-600 focus:border-blue-400/40"
            />
          </div>
        </div>

        <div className="flex gap-2 border-b border-white/[0.06] px-5 py-3 sm:px-6">
          {(["all", "open", "closed"] as Filter[]).map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setFilter(item)}
              className={`rounded-lg px-3 py-2 text-xs font-medium capitalize transition ${
                filter === item
                  ? "bg-blue-500/10 text-blue-400"
                  : "text-slate-500 hover:bg-white/5 hover:text-slate-300"
              }`}
            >
              {item}
            </button>
          ))}
        </div>

        {pullRequestsLoading && pullRequests.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-400">
            Loading pull requests...
          </div>
        ) : filteredPullRequests.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <GitPullRequest
              size={30}
              className="mx-auto text-slate-600"
            />
            <p className="mt-3 font-medium text-white">
              No matching pull requests
            </p>
            <p className="mt-1 text-sm text-slate-500">
              Try another filter or synchronize your GitHub pull requests.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-white/[0.06]">
            {filteredPullRequests.map((pullRequest) => {
              const review = reviews[pullRequest.id];
              const isReviewing = reviewLoading === pullRequest.id;

              return (
                <article
                  key={pullRequest.id}
                  className="px-5 py-5 transition hover:bg-white/[0.015] sm:px-6"
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-white">
                          {pullRequest.title}
                        </h3>
                        <span className="text-xs text-slate-500">
                          #{pullRequest.pr_number}
                        </span>
                      </div>

                      <p className="mt-2 text-xs text-slate-500">
                        {repositoryNames.get(pullRequest.repository_id) ??
                          "Unknown repository"}
                      </p>

                      <div className="mt-3 flex flex-wrap items-center gap-2">
                        <span className="rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1 text-xs capitalize text-slate-400">
                          {pullRequest.state}
                        </span>

                        {review ? (
                          <ReviewStatus status={review.status} />
                        ) : (
                          <span className="rounded-lg border border-white/10 px-2.5 py-1 text-xs text-slate-500">
                            Not reviewed
                          </span>
                        )}
                      </div>

                      {reviewErrors[pullRequest.id] && (
                        <p
                          role="alert"
                          className="mt-3 text-xs text-red-400"
                        >
                          {reviewErrors[pullRequest.id]}
                        </p>
                      )}

                      {review?.status === "completed" && (
                        <p className="mt-3 text-xs text-slate-400">
                          {review.findings.length} finding
                          {review.findings.length === 1 ? "" : "s"} identified
                        </p>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      {review?.status === "completed" ? (
                        <Link
                          href={`/dashboard/reviews/${review.id}`}
                          className="inline-flex items-center gap-2 rounded-lg border border-blue-400/20 bg-blue-500/[0.07] px-3 py-2 text-xs font-medium text-blue-400 transition hover:bg-blue-500/15"
                        >
                          <ScanSearch size={14} />
                          View review
                        </Link>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            void handleStartReview(pullRequest.id)
                          }
                          disabled={isReviewing}
                          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {isReviewing ? (
                            <LoaderCircle
                              size={14}
                              className="animate-spin"
                            />
                          ) : (
                            <ScanSearch size={14} />
                          )}
                          {isReviewing ? "Reviewing..." : "Start AI review"}
                        </button>
                      )}

                      <a
                        href={`https://github.com/${repositoryNames.get(
                          pullRequest.repository_id,
                        )}/pull/${pullRequest.pr_number}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        aria-label={`Open pull request ${pullRequest.pr_number} on GitHub`}
                        className="rounded-lg border border-white/10 p-2 text-slate-400 transition hover:border-white/20 hover:text-white"
                      >
                        <ExternalLink size={15} />
                      </a>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </main>
  );
}
