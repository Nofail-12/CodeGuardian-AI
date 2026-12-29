
"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  CalendarDays,
  CheckCircle2,
  Clock3,
  GitPullRequest,
  Search,
  ScanSearch,
  ShieldAlert,
  XCircle,
} from "lucide-react";

import { useDashboard } from "@/context/DashboardContext";
import type { CodeReview } from "@/types/dashboard";

type ReviewFilter =
  | "all"
  | "pending"
  | "in_progress"
  | "completed"
  | "failed";

const filters: { label: string; value: ReviewFilter }[] = [
  { label: "All reviews", value: "all" },
  { label: "Completed", value: "completed" },
  { label: "In progress", value: "in_progress" },
  { label: "Pending", value: "pending" },
  { label: "Failed", value: "failed" },
];

function getStatusStyles(status: CodeReview["status"]) {
  switch (status) {
    case "completed":
      return "border-emerald-400/20 bg-emerald-400/10 text-emerald-400";
    case "in_progress":
      return "border-blue-400/20 bg-blue-400/10 text-blue-400";
    case "pending":
      return "border-amber-400/20 bg-amber-400/10 text-amber-400";
    case "failed":
      return "border-red-400/20 bg-red-400/10 text-red-400";
  }
}

function getStatusLabel(status: CodeReview["status"]) {
  return status.replace("_", " ");
}

function formatDate(value: string) {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unknown date";
  }

  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export default function ReviewsPage() {
  const {
    reviewHistory,
    reviewHistoryLoading,
    pullRequests,
    repositories,
  } = useDashboard();

  const [filter, setFilter] = useState<ReviewFilter>("all");
  const [search, setSearch] = useState("");

  const pullRequestMap = useMemo(
    () => new Map(pullRequests.map((item) => [item.id, item])),
    [pullRequests],
  );

  const repositoryMap = useMemo(
    () => new Map(repositories.map((item) => [item.id, item])),
    [repositories],
  );

  const sortedReviews = useMemo(
    () =>
      [...reviewHistory].sort(
        (a, b) =>
          new Date(b.created_at).getTime() -
          new Date(a.created_at).getTime(),
      ),
    [reviewHistory],
  );

  const filteredReviews = useMemo(() => {
    const query = search.trim().toLowerCase();

    return sortedReviews.filter((review) => {
      const pullRequest = pullRequestMap.get(review.pull_request_id);
      const repository = pullRequest
        ? repositoryMap.get(pullRequest.repository_id)
        : undefined;

      const matchesFilter =
        filter === "all" || review.status === filter;

      const searchableText = [
        review.id,
        review.summary ?? "",
        pullRequest?.title ?? "",
        repository?.full_name ?? "",
        pullRequest ? `#${pullRequest.pr_number}` : "",
      ]
        .join(" ")
        .toLowerCase();

      return matchesFilter && searchableText.includes(query);
    });
  }, [
    sortedReviews,
    filter,
    search,
    pullRequestMap,
    repositoryMap,
  ]);

  const completedCount = reviewHistory.filter(
    (review) => review.status === "completed",
  ).length;

  const failedCount = reviewHistory.filter(
    (review) => review.status === "failed",
  ).length;

  const totalFindings = reviewHistory.reduce(
    (total, review) => total + review.findings.length,
    0,
  );

  const criticalFindings = reviewHistory.reduce(
    (total, review) =>
      total +
      review.findings.filter(
        (finding) => finding.severity === "critical",
      ).length,
    0,
  );

  return (
    <main className="mx-auto max-w-[1600px] space-y-8 p-5 sm:p-8 lg:p-10">
      <section className="flex flex-col justify-between gap-5 lg:flex-row lg:items-end">
        <div>
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-blue-400">
            <ScanSearch size={15} />
            Review management
          </div>

          <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Code Reviews
          </h1>

          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">
            Explore AI-powered code reviews, inspect findings, and
            track review outcomes across your repositories.
          </p>
        </div>

        <div className="flex items-center gap-2 text-sm text-slate-400">
          <GitPullRequest size={17} />
          {reviewHistory.length} reviews recorded
        </div>
      </section>

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total reviews"
          value={reviewHistory.length}
          icon={<ScanSearch size={19} />}
          iconClass="bg-blue-500/10 text-blue-400"
        />
        <StatCard
          label="Completed reviews"
          value={completedCount}
          icon={<CheckCircle2 size={19} />}
          iconClass="bg-emerald-500/10 text-emerald-400"
        />
        <StatCard
          label="Failed reviews"
          value={failedCount}
          icon={<XCircle size={19} />}
          iconClass="bg-red-500/10 text-red-400"
        />
        <StatCard
          label="Critical findings"
          value={criticalFindings}
          icon={<ShieldAlert size={19} />}
          iconClass="bg-amber-500/10 text-amber-400"
          description={`${totalFindings} findings across recorded reviews`}
        />
      </section>

      <section className="overflow-hidden rounded-2xl border border-white/[0.07] bg-[#0b1220]">
        <div className="border-b border-white/[0.07] p-5 sm:p-6">
          <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
            <div>
              <h2 className="text-base font-semibold text-white">
                Review history
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Browse and inspect your previous AI code reviews.
              </p>
            </div>

            <div className="relative w-full lg:max-w-sm">
              <Search
                size={17}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              />
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search reviews, repositories..."
                aria-label="Search reviews"
                className="w-full rounded-xl border border-white/10 bg-[#080d18] py-2.5 pl-10 pr-4 text-sm text-white outline-none transition placeholder:text-slate-600 focus:border-blue-400/40"
              />
            </div>
          </div>

          <div className="mt-5 flex gap-2 overflow-x-auto pb-1">
            {filters.map((item) => (
              <button
                key={item.value}
                type="button"
                onClick={() => setFilter(item.value)}
                className={`shrink-0 rounded-lg border px-3.5 py-2 text-xs font-medium capitalize transition ${
                  filter === item.value
                    ? "border-blue-400/30 bg-blue-500/10 text-blue-400"
                    : "border-white/[0.07] text-slate-400 hover:bg-white/[0.04] hover:text-white"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        {reviewHistoryLoading ? (
          <div className="space-y-4 p-6">
            {[1, 2, 3].map((item) => (
              <div
                key={item}
                className="h-28 animate-pulse rounded-xl bg-white/[0.035]"
              />
            ))}
          </div>
        ) : filteredReviews.length === 0 ? (
          <div className="flex flex-col items-center px-6 py-16 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-white/10 bg-white/[0.03] text-slate-500">
              <ScanSearch size={25} />
            </div>

            <h3 className="mt-5 text-base font-semibold text-white">
              {reviewHistory.length === 0
                ? "No code reviews yet"
                : "No matching reviews"}
            </h3>

            <p className="mt-2 max-w-sm text-sm leading-6 text-slate-500">
              {reviewHistory.length === 0
                ? "Start an AI review from the Pull Requests page to see your review history here."
                : "Try changing your search query or selecting another review status."}
            </p>

            {reviewHistory.length === 0 && (
              <Link
                href="/dashboard/pull-requests"
                className="mt-5 inline-flex items-center gap-2 rounded-xl bg-blue-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-400"
              >
                View pull requests
                <ArrowUpRight size={16} />
              </Link>
            )}
          </div>
        ) : (
          <div className="divide-y divide-white/[0.06]">
            {filteredReviews.map((review) => {
              const pullRequest = pullRequestMap.get(
                review.pull_request_id,
              );

              const repository = pullRequest
                ? repositoryMap.get(pullRequest.repository_id)
                : undefined;

              const findings = review.findings;
              const highCount = findings.filter(
                (finding) =>
                  finding.severity === "high" ||
                  finding.severity === "critical",
              ).length;

              return (
                <article
                  key={review.id}
                  className="p-5 transition hover:bg-white/[0.02] sm:p-6"
                >
                  <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-center">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold capitalize ${getStatusStyles(review.status)}`}
                        >
                          {getStatusLabel(review.status)}
                        </span>

                        {review.model_name && (
                          <span className="rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1 text-[10px] text-slate-400">
                            {review.model_name}
                          </span>
                        )}
                      </div>

                      <h3 className="mt-3 truncate text-sm font-semibold text-white sm:text-base">
                        {pullRequest?.title ?? "Pull request review"}
                      </h3>

                      <p className="mt-1 truncate text-xs text-slate-400">
                        {repository?.full_name ?? "Repository unavailable"}
                        {pullRequest && (
                          <span className="ml-2 text-slate-500">
                            #{pullRequest.pr_number}
                          </span>
                        )}
                      </p>

                      {review.summary && (
                        <p className="mt-3 line-clamp-2 max-w-3xl text-xs leading-5 text-slate-500">
                          {review.summary}
                        </p>
                      )}

                      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-500">
                        <span className="flex items-center gap-1.5">
                          <CalendarDays size={14} />
                          {formatDate(review.created_at)}
                        </span>

                        <span>
                          {findings.length}{" "}
                          {findings.length === 1 ? "finding" : "findings"}
                        </span>

                        {highCount > 0 && (
                          <span className="flex items-center gap-1.5 text-red-400">
                            <ShieldAlert size={14} />
                            {highCount} high/critical
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-4 border-t border-white/[0.06] pt-4 xl:border-0 xl:pt-0">
                      <div className="text-xs text-slate-500">
                        {review.completed_at ? (
                          <span className="flex items-center gap-1.5">
                            <CheckCircle2
                              size={14}
                              className="text-emerald-400"
                            />
                            Completed {formatDate(review.completed_at)}
                          </span>
                        ) : (
                          <span className="flex items-center gap-1.5">
                            <Clock3 size={14} />
                            Awaiting completion
                          </span>
                        )}
                      </div>

                      <Link
                        href={`/dashboard/reviews/${review.id}`}
                        className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-blue-400/20 bg-blue-500/10 px-3.5 py-2.5 text-xs font-semibold text-blue-400 transition hover:bg-blue-500/20"
                      >
                        View review
                        <ArrowUpRight size={15} />
                      </Link>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}

        {!reviewHistoryLoading && filteredReviews.length > 0 && (
          <div className="border-t border-white/[0.07] px-5 py-3 text-xs text-slate-500 sm:px-6">
            Showing {filteredReviews.length} of {reviewHistory.length} reviews
          </div>
        )}
      </section>
    </main>
  );
}

function StatCard({
  label,
  value,
  icon,
  iconClass,
  description,
}: {
  label: string;
  value: number;
  icon: React.ReactNode;
  iconClass: string;
  description?: string;
}) {
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-[#0b1220] p-5">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-slate-400">{label}</p>
        <div className={`rounded-xl p-2.5 ${iconClass}`}>{icon}</div>
      </div>

      <p className="mt-4 text-3xl font-semibold tracking-tight text-white">
        {value.toLocaleString()}
      </p>

      {description && (
        <p className="mt-1 text-[11px] text-slate-500">{description}</p>
      )}
    </div>
  );
}
