
"use client";

import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Clock3,
  GitBranch,
  GitPullRequest,
  ScanSearch,
  ShieldCheck,
  XCircle,
} from "lucide-react";

import { useDashboard } from "@/context/DashboardContext";

function formatDate(value: string | null) {
  if (!value) return "Not available";

  return new Date(value).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function StatCard({
  label,
  value,
  description,
  icon: Icon,
}: {
  label: string;
  value: number;
  description: string;
  icon: React.ElementType;
}) {
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-[#101a2b] p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-400">{label}</p>
        <div className="rounded-xl bg-blue-500/10 p-2.5 text-blue-400">
          <Icon size={19} />
        </div>
      </div>

      <p className="mt-5 text-3xl font-semibold tracking-tight text-white">
        {value}
      </p>
      <p className="mt-1 text-xs text-slate-500">{description}</p>
    </div>
  );
}

export default function DashboardPage() {
  const {
    user,
    loading,
    error,
    repositories,
    repositoriesLoading,
    pullRequests,
    pullRequestsLoading,
    reviews,
    reviewHistoryLoading,
    testRuns,
  } = useDashboard();

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <div className="text-center">
          <div className="mx-auto h-9 w-9 animate-spin rounded-full border-2 border-blue-400/20 border-t-blue-400" />
          <p className="mt-4 text-sm text-slate-400">
            Loading your workspace...
          </p>
        </div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <div className="max-w-md rounded-2xl border border-red-400/20 bg-red-500/[0.06] p-6 text-center">
          <XCircle className="mx-auto text-red-400" size={28} />
          <h1 className="mt-4 text-lg font-semibold text-white">
            Unable to load dashboard
          </h1>
          <p className="mt-2 text-sm text-slate-400">{error}</p>
        </div>
      </main>
    );
  }

  const reviewList = Object.values(reviews);
  const completedReviews = reviewList.filter(
    (review) => review.status === "completed",
  ).length;
  const failedReviews = reviewList.filter(
    (review) => review.status === "failed",
  ).length;

  const recentPullRequests = [...pullRequests].slice(0, 5);

  const recentReviews = [...reviewList]
    .sort((a, b) => {
      const dateA = new Date(a.created_at).getTime();
      const dateB = new Date(b.created_at).getTime();
      return dateB - dateA;
    })
    .slice(0, 5);

  const totalTestRuns = Object.values(testRuns).reduce(
    (total, runs) => total + runs.length,
    0,
  );

  const repositoryNames = new Map(
    repositories.map((repository) => [
      repository.id,
      repository.full_name,
    ]),
  );

  return (
    <main className="mx-auto max-w-[1600px] px-5 py-8 sm:px-8 lg:px-10">
      <header className="mb-9">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
          <span>Workspace</span>
          <span>/</span>
          <span className="text-slate-300">Overview</span>
        </div>

        <div className="mt-4 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Welcome back
              {user?.github_username ? `, ${user.github_username}` : ""}
            </h1>
            <p className="mt-2 text-sm text-slate-400">
              Here&apos;s an overview of your code quality and testing workspace.
            </p>
          </div>

          <Link
            href="/dashboard/pull-requests"
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500"
          >
            Review pull requests
            <ArrowRight size={16} />
          </Link>
        </div>
      </header>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Repositories"
          value={repositories.length}
          description="Connected GitHub repositories"
          icon={GitBranch}
        />
        <StatCard
          label="Pull requests"
          value={pullRequests.length}
          description="Available pull requests"
          icon={GitPullRequest}
        />
        <StatCard
          label="Completed reviews"
          value={completedReviews}
          description="Successfully completed AI reviews"
          icon={CheckCircle2}
        />
        <StatCard
          label="Test executions"
          value={totalTestRuns}
          description="Recorded Docker test runs"
          icon={Activity}
        />
      </section>

      <section className="mt-8 grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <div className="rounded-2xl border border-white/[0.07] bg-[#101a2b]">
          <div className="flex items-center justify-between border-b border-white/[0.07] px-5 py-5 sm:px-6">
            <div>
              <h2 className="font-semibold text-white">Recent pull requests</h2>
              <p className="mt-1 text-xs text-slate-500">
                Latest pull requests from your repositories
              </p>
            </div>
            <Link
              href="/dashboard/pull-requests"
              className="text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              View all
            </Link>
          </div>

          <div className="divide-y divide-white/[0.06]">
            {pullRequestsLoading ? (
              <p className="p-6 text-sm text-slate-400">
                Loading pull requests...
              </p>
            ) : recentPullRequests.length === 0 ? (
              <div className="px-6 py-10 text-center">
                <GitPullRequest
                  className="mx-auto text-slate-600"
                  size={25}
                />
                <p className="mt-3 text-sm text-slate-400">
                  No pull requests available.
                </p>
              </div>
            ) : (
              recentPullRequests.map((pullRequest) => (
                <div
                  key={pullRequest.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-200">
                      {pullRequest.title}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {repositoryNames.get(pullRequest.repository_id) ??
                        "Repository"}{" "}
                      · #{pullRequest.pr_number}
                    </p>
                  </div>

                  <span className="rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1 text-xs capitalize text-slate-400">
                    {pullRequest.state}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-white/[0.07] bg-[#101a2b]">
          <div className="border-b border-white/[0.07] px-5 py-5 sm:px-6">
            <h2 className="font-semibold text-white">Review health</h2>
            <p className="mt-1 text-xs text-slate-500">
              Status of your latest reviews
            </p>
          </div>

          <div className="space-y-4 p-5 sm:p-6">
            <div className="flex items-center justify-between rounded-xl border border-emerald-400/10 bg-emerald-500/[0.05] p-4">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="text-emerald-400" size={20} />
                <span className="text-sm text-slate-300">Completed</span>
              </div>
              <span className="text-xl font-semibold text-white">
                {completedReviews}
              </span>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-red-400/10 bg-red-500/[0.05] p-4">
              <div className="flex items-center gap-3">
                <XCircle className="text-red-400" size={20} />
                <span className="text-sm text-slate-300">Failed</span>
              </div>
              <span className="text-xl font-semibold text-white">
                {failedReviews}
              </span>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-blue-400/10 bg-blue-500/[0.05] p-4">
              <div className="flex items-center gap-3">
                <Clock3 className="text-blue-400" size={20} />
                <span className="text-sm text-slate-300">In progress</span>
              </div>
              <span className="text-xl font-semibold text-white">
                {
                  reviewList.filter(
                    (review) =>
                      review.status === "pending" ||
                      review.status === "in_progress",
                  ).length
                }
              </span>
            </div>

            <Link
              href="/dashboard/reviews"
              className="flex items-center justify-center gap-2 rounded-xl border border-white/10 px-4 py-3 text-sm font-medium text-slate-300 transition hover:border-blue-400/30 hover:bg-blue-500/[0.05] hover:text-white"
            >
              Explore code reviews
              <ArrowRight size={16} />
            </Link>
          </div>
        </div>
      </section>

      <section className="mt-6 rounded-2xl border border-white/[0.07] bg-[#101a2b]">
        <div className="flex items-center justify-between border-b border-white/[0.07] px-5 py-5 sm:px-6">
          <div>
            <h2 className="font-semibold text-white">Recent review activity</h2>
            <p className="mt-1 text-xs text-slate-500">
              Your latest AI code review results
            </p>
          </div>
          <Link
            href="/dashboard/reviews"
            className="text-xs font-medium text-blue-400 hover:text-blue-300"
          >
            View review history
          </Link>
        </div>

        {reviewHistoryLoading ? (
          <p className="p-6 text-sm text-slate-400">
            Loading review activity...
          </p>
        ) : recentReviews.length === 0 ? (
          <div className="px-6 py-10 text-center">
            <ScanSearch className="mx-auto text-slate-600" size={26} />
            <p className="mt-3 text-sm text-slate-400">
              No reviews have been created yet.
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Start a review from the Pull Requests page.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-white/[0.06]">
            {recentReviews.map((review) => (
              <div
                key={review.id}
                className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-200">
                    {repositoryNames.get(
                      pullRequests.find(
                        (pr) => pr.id === review.pull_request_id,
                      )?.repository_id ?? "",
                    ) ?? "Code review"}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Created {formatDate(review.created_at)}
                    {review.model_name ? ` · ${review.model_name}` : ""}
                  </p>
                </div>

                <div className="flex items-center gap-3">
                  <span className="text-xs capitalize text-slate-400">
                    {review.status.replace("_", " ")}
                  </span>
                  <Link
                    href={`/dashboard/reviews/${review.id}`}
                    aria-label="Open review details"
                    className="rounded-lg border border-white/10 p-2 text-slate-400 transition hover:border-blue-400/30 hover:text-blue-400"
                  >
                    <ArrowRight size={16} />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="mt-6 grid gap-4 sm:grid-cols-2">
        <Link
          href="/dashboard/repositories"
          className="group rounded-2xl border border-white/[0.07] bg-[#101a2b] p-5 transition hover:border-blue-400/20"
        >
          <div className="flex items-center justify-between">
            <div className="rounded-xl bg-blue-500/10 p-3 text-blue-400">
              <GitBranch size={21} />
            </div>
            <ArrowRight
              size={18}
              className="text-slate-500 transition group-hover:translate-x-1 group-hover:text-blue-400"
            />
          </div>
          <h3 className="mt-4 font-semibold text-white">Manage repositories</h3>
          <p className="mt-1 text-sm text-slate-400">
            Browse and synchronize your connected GitHub repositories.
          </p>
        </Link>

        <Link
          href="/dashboard/analytics"
          className="group rounded-2xl border border-white/[0.07] bg-[#101a2b] p-5 transition hover:border-blue-400/20"
        >
          <div className="flex items-center justify-between">
            <div className="rounded-xl bg-blue-500/10 p-3 text-blue-400">
              <ShieldCheck size={21} />
            </div>
            <ArrowRight
              size={18}
              className="text-slate-500 transition group-hover:translate-x-1 group-hover:text-blue-400"
            />
          </div>
          <h3 className="mt-4 font-semibold text-white">Testing analytics</h3>
          <p className="mt-1 text-sm text-slate-400">
            Explore execution statistics, test trends, and failure patterns.
          </p>
        </Link>
      </section>

      {repositoriesLoading && (
        <p className="mt-4 text-xs text-slate-500">
          Refreshing repository information...
        </p>
      )}
    </main>
  );
}
