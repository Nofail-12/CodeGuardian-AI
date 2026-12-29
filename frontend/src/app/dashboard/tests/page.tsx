"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  Clock3,
  Code2,
  FileCode2,
  FlaskConical,
  Play,
  RefreshCw,
  Search,
  XCircle,
} from "lucide-react";

import { useDashboard } from "@/context/DashboardContext";

type TestFilter = "all" | "passed" | "failed" | "other";

function formatDate(value: string | null) {
  if (!value) return "Not available";

  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function statusStyle(status: string) {
  switch (status.toLowerCase()) {
    case "completed":
    case "passed":
    case "success":
      return "border-emerald-500/20 bg-emerald-500/10 text-emerald-400";
    case "failed":
    case "error":
      return "border-red-500/20 bg-red-500/10 text-red-400";
    case "running":
    case "in_progress":
      return "border-blue-500/20 bg-blue-500/10 text-blue-400";
    default:
      return "border-white/10 bg-white/5 text-gray-400";
  }
}

export default function TestManagementPage() {
  const {
    reviewHistory,
    pullRequests,
    repositories,
    generatedTests,
    testRuns,
    generatingTests,
    executingTests,
    generationErrors,
    executionErrors,
    handleGenerateTests,
    handleExecuteTests,
  } = useDashboard();

  const [filter, setFilter] = useState<TestFilter>("all");
  const [search, setSearch] = useState("");

  const pullRequestMap = useMemo(
    () => new Map(pullRequests.map((item) => [item.id, item])),
    [pullRequests]
  );

  const repositoryMap = useMemo(
    () => new Map(repositories.map((item) => [item.id, item])),
    [repositories]
  );

  const reviewMap = useMemo(
    () => new Map(reviewHistory.map((item) => [item.id, item])),
    [reviewHistory]
  );

  const testEntries = useMemo(
    () =>
      Object.entries(generatedTests).flatMap(([reviewId, tests]) =>
        tests.map((test) => ({ ...test, reviewId }))
      ),
    [generatedTests]
  );

  const runEntries = useMemo(
    () =>
      Object.entries(testRuns).flatMap(([reviewId, runs]) =>
        runs.map((run) => ({ ...run, reviewId }))
      ),
    [testRuns]
  );

  const filteredTests = useMemo(() => {
    const normalizedSearch = search.trim().toLowerCase();

    return testEntries.filter((test) => {
      const review = reviewMap.get(test.reviewId);
      const pullRequest = review
        ? pullRequestMap.get(review.pull_request_id)
        : undefined;
      const repository = pullRequest
        ? repositoryMap.get(pullRequest.repository_id)
        : undefined;

      const matchesSearch =
        !normalizedSearch ||
        test.file_path.toLowerCase().includes(normalizedSearch) ||
        (repository?.full_name.toLowerCase().includes(normalizedSearch) ??
          false) ||
        (pullRequest?.title.toLowerCase().includes(normalizedSearch) ?? false);

      if (!matchesSearch) return false;

      if (filter === "passed") return test.status.toLowerCase() === "passed";
      if (filter === "failed") return test.status.toLowerCase() === "failed";
      if (filter === "other") {
        return !["passed", "failed"].includes(test.status.toLowerCase());
      }

      return true;
    });
  }, [
    testEntries,
    reviewMap,
    pullRequestMap,
    repositoryMap,
    search,
    filter,
  ]);

  const totalExecutions = runEntries.length;

  const completedExecutions = runEntries.filter(
    (run) => run.status === "completed"
  ).length;

  const failedExecutions = runEntries.filter(
    (run) => run.status === "failed"
  ).length;

  const totalPassed = runEntries.reduce(
    (total, run) => total + (run.report?.passed ?? 0),
    0
  );

  const totalFailed = runEntries.reduce(
    (total, run) => total + (run.report?.failed ?? 0),
    0
  );

  const filters: { label: string; value: TestFilter }[] = [
    { label: "All tests", value: "all" },
    { label: "Passed", value: "passed" },
    { label: "Failed", value: "failed" },
    { label: "Other", value: "other" },
  ];

  return (
    <main className="mx-auto max-w-7xl space-y-8 p-6 lg:p-8">
      {/* Heading */}
      <section>
        <div className="flex items-center gap-2 text-sm text-blue-400">
          <FlaskConical className="h-4 w-4" />
          Quality assurance
        </div>

        <h1 className="mt-3 text-2xl font-semibold tracking-tight text-white">
          Test Management
        </h1>

        <p className="mt-2 max-w-2xl text-sm leading-6 text-gray-400">
          Manage AI-generated unit tests, execute them in isolated Docker
          containers, and inspect execution results across your code reviews.
        </p>
      </section>

      {/* Statistics */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: "Generated test files",
            value: testEntries.length,
            description: "Stored test files",
            icon: FileCode2,
            color: "text-blue-400",
          },
          {
            label: "Total executions",
            value: totalExecutions,
            description: "Recorded sandbox runs",
            icon: Play,
            color: "text-purple-400",
          },
          {
            label: "Passed tests",
            value: totalPassed,
            description: "Across available reports",
            icon: CheckCircle2,
            color: "text-emerald-400",
          },
          {
            label: "Failed tests",
            value: totalFailed,
            description: "Across available reports",
            icon: XCircle,
            color: "text-red-400",
          },
        ].map((stat) => {
          const Icon = stat.icon;

          return (
            <div
              key={stat.label}
              className="rounded-xl border border-white/10 bg-[#101827] p-5"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm text-gray-400">{stat.label}</p>
                <Icon className={`h-5 w-5 ${stat.color}`} />
              </div>

              <p className="mt-3 text-2xl font-semibold text-white">
                {stat.value}
              </p>

              <p className="mt-1 text-xs text-gray-500">
                {stat.description}
              </p>
            </div>
          );
        })}
      </section>

      {/* Execution overview */}
      <section className="rounded-xl border border-white/10 bg-[#101827] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold text-white">Execution overview</h2>
            <p className="mt-1 text-xs text-gray-500">
              Summary of recorded test runs.
            </p>
          </div>

          <span className="text-xs text-gray-500">
            {totalExecutions} total runs
          </span>
        </div>

        <div className="mt-5 grid gap-4 sm:grid-cols-3">
          <div className="rounded-lg bg-[#0b1220] p-4">
            <p className="text-xs text-gray-500">Completed runs</p>
            <p className="mt-2 text-xl font-semibold text-emerald-400">
              {completedExecutions}
            </p>
          </div>

          <div className="rounded-lg bg-[#0b1220] p-4">
            <p className="text-xs text-gray-500">Failed runs</p>
            <p className="mt-2 text-xl font-semibold text-red-400">
              {failedExecutions}
            </p>
          </div>

          <div className="rounded-lg bg-[#0b1220] p-4">
            <p className="text-xs text-gray-500">Test files</p>
            <p className="mt-2 text-xl font-semibold text-white">
              {testEntries.length}
            </p>
          </div>
        </div>
      </section>

      {/* Generated tests */}
      <section>
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Generated test files
            </h2>
            <p className="mt-1 text-sm text-gray-500">
              Browse and manage tests generated for individual code reviews.
            </p>
          </div>

          <div className="relative w-full sm:max-w-xs">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-500" />

            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search files or repositories..."
              className="w-full rounded-lg border border-white/10 bg-[#101827] py-2.5 pl-9 pr-3 text-sm text-white outline-none transition placeholder:text-gray-600 focus:border-blue-500/50"
            />
          </div>
        </div>

        <div className="mt-5 flex flex-wrap gap-2">
          {filters.map((item) => (
            <button
              key={item.value}
              type="button"
              onClick={() => setFilter(item.value)}
              className={`rounded-lg border px-3 py-2 text-xs font-medium transition ${
                filter === item.value
                  ? "border-blue-500/30 bg-blue-500/10 text-blue-300"
                  : "border-white/10 bg-[#101827] text-gray-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {filteredTests.length === 0 ? (
          <div className="mt-5 rounded-xl border border-dashed border-white/10 p-10 text-center">
            <FileCode2 className="mx-auto h-9 w-9 text-gray-600" />

            <h3 className="mt-3 font-medium text-white">
              {testEntries.length === 0
                ? "No generated tests yet"
                : "No matching test files"}
            </h3>

            <p className="mt-2 text-sm text-gray-500">
              {testEntries.length === 0
                ? "Open a completed code review to generate its unit tests."
                : "Try changing your search or selected filter."}
            </p>

            <Link
              href="/dashboard/reviews"
              className="mt-4 inline-flex items-center gap-2 text-sm text-blue-400 hover:text-blue-300"
            >
              Browse code reviews
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        ) : (
          <div className="mt-5 space-y-3">
            {filteredTests.map((test) => {
              const review = reviewMap.get(test.reviewId);
              const pullRequest = review
                ? pullRequestMap.get(review.pull_request_id)
                : undefined;
              const repository = pullRequest
                ? repositoryMap.get(pullRequest.repository_id)
                : undefined;

              return (
                <article
                  key={test.id}
                  className="rounded-xl border border-white/10 bg-[#101827] p-4 transition hover:border-white/20"
                >
                  <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                    <div className="flex min-w-0 items-start gap-3">
                      <div className="rounded-lg bg-blue-500/10 p-2.5">
                        <FileCode2 className="h-5 w-5 text-blue-400" />
                      </div>

                      <div className="min-w-0">
                        <p className="break-all text-sm font-medium text-white">
                          {test.file_path}
                        </p>

                        <p className="mt-1 text-xs text-gray-500">
                          {repository?.full_name ?? "Unknown repository"}
                          {pullRequest
                            ? ` · PR #${pullRequest.pr_number}`
                            : ""}
                        </p>

                        <p className="mt-1 text-xs text-gray-600">
                          Review: {test.reviewId.slice(0, 8)}
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                      <span
                        className={`rounded-md border px-2.5 py-1 text-xs capitalize ${statusStyle(
                          test.status
                        )}`}
                      >
                        {test.status}
                      </span>

                      <Link
                        href={`/dashboard/reviews/${test.reviewId}`}
                        className="inline-flex items-center gap-1.5 text-xs text-blue-400 transition hover:text-blue-300"
                      >
                        View review
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      {/* Recent executions */}
      <section>
        <div className="mb-4">
          <h2 className="text-lg font-semibold text-white">
            Recent executions
          </h2>
          <p className="mt-1 text-sm text-gray-500">
            Latest Docker sandbox runs across your code reviews.
          </p>
        </div>

        {runEntries.length === 0 ? (
          <div className="rounded-xl border border-dashed border-white/10 p-10 text-center">
            <Clock3 className="mx-auto h-9 w-9 text-gray-600" />

            <h3 className="mt-3 font-medium text-white">
              No execution history
            </h3>

            <p className="mt-2 text-sm text-gray-500">
              Generate and execute tests to start building execution history.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {[...runEntries]
              .sort(
                (a, b) =>
                  new Date(b.created_at).getTime() -
                  new Date(a.created_at).getTime()
              )
              .slice(0, 10)
              .map((run) => {
                const review = reviewMap.get(run.reviewId);
                const pullRequest = review
                  ? pullRequestMap.get(review.pull_request_id)
                  : undefined;
                const repository = pullRequest
                  ? repositoryMap.get(pullRequest.repository_id)
                  : undefined;

                return (
                  <article
                    key={run.id}
                    className="rounded-xl border border-white/10 bg-[#101827] p-5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <Play className="h-4 w-4 text-gray-500" />

                          <h3 className="text-sm font-medium text-white">
                            Execution {run.id.slice(0, 8)}
                          </h3>
                        </div>

                        <p className="mt-2 text-xs text-gray-500">
                          {repository?.full_name ?? "Unknown repository"}
                          {pullRequest
                            ? ` · PR #${pullRequest.pr_number}`
                            : ""}
                        </p>

                        <p className="mt-1 text-xs text-gray-600">
                          {formatDate(run.created_at)}
                        </p>
                      </div>

                      <span
                        className={`rounded-md border px-2.5 py-1 text-xs capitalize ${statusStyle(
                          run.status
                        )}`}
                      >
                        {run.status.replaceAll("_", " ")}
                      </span>
                    </div>

                    {run.report && (
                      <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 border-t border-white/10 pt-4 text-xs">
                        <span className="text-gray-400">
                          Total: {run.report.total_tests}
                        </span>

                        <span className="text-emerald-400">
                          Passed: {run.report.passed}
                        </span>

                        <span className="text-red-400">
                          Failed: {run.report.failed}
                        </span>

                        <span className="text-amber-400">
                          Skipped: {run.report.skipped}
                        </span>

                        <span className="text-gray-400">
                          Errors: {run.report.errors}
                        </span>
                      </div>
                    )}

                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                      <p className="text-xs text-gray-500">
                        {run.execution_summary || "No execution summary"}
                      </p>

                      <Link
                        href={`/dashboard/reviews/${run.reviewId}`}
                        className="inline-flex shrink-0 items-center gap-1.5 text-xs text-blue-400 hover:text-blue-300"
                      >
                        View report
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </div>
                  </article>
                );
              })}
          </div>
        )}
      </section>

      {/* Review actions */}
      <section>
        <div className="mb-4">
          <h2 className="text-lg font-semibold text-white">
            Review test actions
          </h2>
          <p className="mt-1 text-sm text-gray-500">
            Generate or execute tests for a specific code review.
          </p>
        </div>

        {reviewHistory.length === 0 ? (
          <p className="rounded-xl border border-white/10 bg-[#101827] p-6 text-sm text-gray-500">
            No code reviews are available yet.
          </p>
        ) : (
          <div className="grid gap-3 lg:grid-cols-2">
            {reviewHistory.map((review) => {
              const pullRequest = pullRequestMap.get(review.pull_request_id);
              const repository = pullRequest
                ? repositoryMap.get(pullRequest.repository_id)
                : undefined;

              const isGenerating = generatingTests === review.id;
              const isExecuting = executingTests === review.id;
              const hasTests = (generatedTests[review.id] ?? []).length > 0;

              return (
                <article
                  key={review.id}
                  className="rounded-xl border border-white/10 bg-[#101827] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs text-gray-500">
                      {repository?.full_name ?? "Unknown repository"}
                    </span>

                    <span
                      className={`rounded-md border px-2 py-1 text-xs capitalize ${statusStyle(
                        review.status
                      )}`}
                    >
                      {review.status.replaceAll("_", " ")}
                    </span>
                  </div>

                  <h3 className="mt-3 line-clamp-2 text-sm font-medium text-white">
                    {pullRequest?.title ?? "Code review"}
                  </h3>

                  <p className="mt-1 text-xs text-gray-500">
                    {pullRequest
                      ? `Pull request #${pullRequest.pr_number}`
                      : `Review ${review.id.slice(0, 8)}`}
                  </p>

                  {generationErrors[review.id] && (
                    <p className="mt-3 text-xs text-red-400">
                      {generationErrors[review.id]}
                    </p>
                  )}

                  {executionErrors[review.id] && (
                    <p className="mt-2 text-xs text-red-400">
                      {executionErrors[review.id]}
                    </p>
                  )}

                  <div className="mt-4 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => handleGenerateTests(review.id)}
                      disabled={isGenerating || isExecuting}
                      className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-blue-500 disabled:opacity-50"
                    >
                      {isGenerating ? (
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Code2 className="h-3.5 w-3.5" />
                      )}

                      {isGenerating ? "Generating..." : "Generate"}
                    </button>

                    <button
                      type="button"
                      onClick={() => handleExecuteTests(review.id)}
                      disabled={!hasTests || isExecuting || isGenerating}
                      className="inline-flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-xs text-gray-300 transition hover:bg-white/5 disabled:opacity-40"
                    >
                      {isExecuting ? (
                        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Play className="h-3.5 w-3.5" />
                      )}

                      {isExecuting ? "Executing..." : "Execute"}
                    </button>

                    <Link
                      href={`/dashboard/reviews/${review.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 px-3 py-2 text-xs text-gray-400 transition hover:bg-white/5 hover:text-white"
                    >
                      Details
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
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