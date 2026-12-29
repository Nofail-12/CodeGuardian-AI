"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Clock3,
  Code2,
  FileCode2,
  FlaskConical,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";

import { useDashboard } from "@/context/DashboardContext";
import type {
  CodeReview,
  ReviewFinding,
  TestRun,
} from "@/types/dashboard";

function formatDate(value: string | null) {
  if (!value) return "Not available";

  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatDuration(seconds: number) {
  if (seconds < 60) return `${seconds.toFixed(2)}s`;

  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = Math.round(seconds % 60);

  return `${minutes}m ${remainingSeconds}s`;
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

    case "in_progress":
    case "running":
      return "border-blue-500/20 bg-blue-500/10 text-blue-400";

    case "pending":
    case "skipped":
      return "border-amber-500/20 bg-amber-500/10 text-amber-400";

    default:
      return "border-white/10 bg-white/5 text-gray-400";
  }
}

function severityStyle(severity: string) {
  switch (severity.toLowerCase()) {
    case "critical":
      return "border-red-500/20 bg-red-500/10 text-red-400";

    case "high":
      return "border-orange-500/20 bg-orange-500/10 text-orange-400";

    case "medium":
      return "border-amber-500/20 bg-amber-500/10 text-amber-400";

    default:
      return "border-blue-500/20 bg-blue-500/10 text-blue-400";
  }
}

function findingCategory(category: string) {
  return category.replaceAll("_", " ");
}

function StatCard({
  label,
  value,
  description,
  icon: Icon,
}: {
  label: string;
  value: string | number;
  description: string;
  icon: React.ElementType;
}) {
  return (
    <div className="rounded-xl border border-white/10 bg-[#101827] p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-gray-400">{label}</p>
        <Icon className="h-5 w-5 text-gray-500" />
      </div>

      <p className="mt-3 text-2xl font-semibold text-white">{value}</p>

      <p className="mt-1 text-xs text-gray-500">{description}</p>
    </div>
  );
}

function FindingCard({ finding }: { finding: ReviewFinding }) {
  return (
    <article className="rounded-xl border border-white/10 bg-[#101827] p-5">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`rounded-md border px-2.5 py-1 text-xs font-medium capitalize ${severityStyle(
            finding.severity
          )}`}
        >
          {finding.severity}
        </span>

        <span className="rounded-md border border-white/10 bg-white/5 px-2.5 py-1 text-xs capitalize text-gray-400">
          {findingCategory(finding.category)}
        </span>
      </div>

      <h3 className="mt-4 font-semibold text-white">{finding.title}</h3>

      <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-gray-400">
        {finding.description}
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-white/10 pt-4 text-xs text-gray-400">
        <FileCode2 className="h-4 w-4" />

        <span className="break-all">{finding.file_path}</span>

        <span className="text-gray-600">·</span>

        <span>
          Line {finding.start_line}
          {finding.end_line && finding.end_line !== finding.start_line
            ? `–${finding.end_line}`
            : ""}
        </span>
      </div>
    </article>
  );
}

function TestRunCard({ run }: { run: TestRun }) {
  const report = run.report;

  return (
    <article className="rounded-xl border border-white/10 bg-[#101827] p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-gray-400" />

            <h3 className="font-medium text-white">
              Execution {run.id.slice(0, 8)}
            </h3>
          </div>

          <p className="mt-2 text-xs text-gray-500">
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

      {run.execution_summary && (
        <p className="mt-4 whitespace-pre-wrap text-sm leading-6 text-gray-400">
          {run.execution_summary}
        </p>
      )}

      {report && (
        <>
          <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              {
                label: "Total",
                value: report.total_tests,
                color: "text-white",
              },
              {
                label: "Passed",
                value: report.passed,
                color: "text-emerald-400",
              },
              {
                label: "Failed",
                value: report.failed,
                color: "text-red-400",
              },
              {
                label: "Skipped",
                value: report.skipped,
                color: "text-amber-400",
              },
            ].map((item) => (
              <div
                key={item.label}
                className="rounded-lg border border-white/10 bg-[#0b1220] p-3"
              >
                <p className="text-xs text-gray-500">{item.label}</p>
                <p className={`mt-1 text-xl font-semibold ${item.color}`}>
                  {item.value}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-xs text-gray-400">
            <span>
              Duration: {formatDuration(report.duration_seconds)}
            </span>

            <span>Errors: {report.errors}</span>

            {run.exit_code !== null && (
              <span>Exit code: {run.exit_code}</span>
            )}
          </div>

          {(report.timed_out ||
            report.output_truncated ||
            report.collection_errors.length > 0) && (
            <div className="mt-4 space-y-2">
              {report.timed_out && (
                <p className="text-sm text-amber-400">
                  Execution reached its time limit.
                </p>
              )}

              {report.output_truncated && (
                <p className="text-sm text-amber-400">
                  Execution output was truncated.
                </p>
              )}

              {report.collection_errors.map((error) => (
                <div
                  key={error.node_id}
                  className="rounded-lg border border-red-500/20 bg-red-500/5 p-3"
                >
                  <p className="break-all text-xs font-medium text-red-400">
                    {error.node_id}
                  </p>

                  <p className="mt-2 whitespace-pre-wrap text-xs text-gray-400">
                    {error.details}
                  </p>
                </div>
              ))}
            </div>
          )}

          {report.tests.length > 0 && (
            <div className="mt-5 border-t border-white/10 pt-4">
              <h4 className="mb-3 text-sm font-medium text-white">
                Individual test results
              </h4>

              <div className="space-y-2">
                {report.tests.map((test) => (
                  <div
                    key={test.node_id}
                    className="rounded-lg border border-white/10 bg-[#0b1220] p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="break-all text-xs text-gray-300">
                        {test.node_id}
                      </p>

                      <span
                        className={`rounded-md border px-2 py-1 text-xs capitalize ${statusStyle(
                          test.outcome
                        )}`}
                      >
                        {test.outcome}
                      </span>
                    </div>

                    <div className="mt-2 text-xs text-gray-500">
                      Duration: {formatDuration(test.duration_seconds)}
                    </div>

                    {test.failure_details && (
                      <pre className="mt-3 overflow-x-auto whitespace-pre-wrap rounded-lg bg-red-500/5 p-3 text-xs leading-5 text-red-300">
                        {test.failure_details}
                      </pre>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {!report && (
        <p className="mt-4 text-sm text-gray-500">
          No structured execution report is available for this run.
        </p>
      )}
    </article>
  );
}

export default function ReviewDetailsPage() {
  const params = useParams();
  const reviewId =
    typeof params.reviewId === "string" ? params.reviewId : "";

  const {
    loading,
    reviewHistory,
    reviewHistoryLoading,
    pullRequests,
    repositories,
    generatedTests,
    generatingTests,
    generationErrors,
    testRuns,
    executingTests,
    executionErrors,
    handleGenerateTests,
    handleExecuteTests,
  } = useDashboard();

  const review: CodeReview | undefined = reviewHistory.find(
    (item) => item.id === reviewId
  );

  const pullRequest = review
    ? pullRequests.find((item) => item.id === review.pull_request_id)
    : undefined;

  const repository = pullRequest
    ? repositories.find((item) => item.id === pullRequest.repository_id)
    : undefined;

  const reviewTests = generatedTests[reviewId] ?? [];
  const reviewRuns = testRuns[reviewId] ?? [];

  const isGenerating = generatingTests === reviewId;
  const isExecuting = executingTests === reviewId;

  const findings = review?.findings ?? [];

  const criticalFindings = findings.filter(
    (finding) => finding.severity === "critical"
  ).length;

  const highFindings = findings.filter(
    (finding) => finding.severity === "high"
  ).length;

  const passedRuns = reviewRuns.filter(
    (run) => run.status === "completed"
  ).length;

  if (loading || reviewHistoryLoading) {
    return (
      <main className="mx-auto max-w-7xl space-y-5 p-6 lg:p-8">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-white/10" />
        <div className="h-36 animate-pulse rounded-xl bg-white/5" />
        <div className="grid gap-4 md:grid-cols-3">
          <div className="h-28 animate-pulse rounded-xl bg-white/5" />
          <div className="h-28 animate-pulse rounded-xl bg-white/5" />
          <div className="h-28 animate-pulse rounded-xl bg-white/5" />
        </div>
        <div className="h-64 animate-pulse rounded-xl bg-white/5" />
      </main>
    );
  }

  if (!review) {
    return (
      <main className="mx-auto max-w-7xl p-6 lg:p-8">
        <Link
          href="/dashboard/reviews"
          className="inline-flex items-center gap-2 text-sm text-gray-400 transition hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to reviews
        </Link>

        <div className="mt-8 rounded-xl border border-white/10 bg-[#101827] p-10 text-center">
          <ShieldAlert className="mx-auto h-10 w-10 text-gray-500" />

          <h2 className="mt-4 text-lg font-semibold text-white">
            Review not found
          </h2>

          <p className="mt-2 text-sm text-gray-400">
            This review is not available in the currently loaded review history.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-7xl space-y-8 p-6 lg:p-8">
      {/* Page heading */}
      <section>
        <Link
          href="/dashboard/reviews"
          className="inline-flex items-center gap-2 text-sm text-gray-400 transition hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          All code reviews
        </Link>

        <div className="mt-5 flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl font-semibold tracking-tight text-white">
                Review details
              </h1>

              <span
                className={`rounded-md border px-2.5 py-1 text-xs capitalize ${statusStyle(
                  review.status
                )}`}
              >
                {review.status.replaceAll("_", " ")}
              </span>
            </div>

            <p className="mt-2 break-all text-sm text-gray-400">
              Review ID: {review.id}
            </p>

            {pullRequest && (
              <p className="mt-2 text-sm text-gray-400">
                {repository?.full_name ?? "Repository"} · PR #
                {pullRequest.pr_number} · {pullRequest.title}
              </p>
            )}
          </div>

          <Link
            href={`/dashboard/analytics?reviewId=${review.id}`}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg border border-white/10 bg-white/5 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-white/10"
          >
            <Activity className="h-4 w-4" />
            View analytics
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      {/* Review overview */}
      <section className="rounded-xl border border-white/10 bg-[#101827] p-5 lg:p-6">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-blue-400" />
          <h2 className="font-semibold text-white">AI review summary</h2>
        </div>

        <p className="mt-4 whitespace-pre-wrap text-sm leading-7 text-gray-300">
          {review.summary || "No review summary is available."}
        </p>

        <div className="mt-5 flex flex-wrap gap-x-6 gap-y-2 border-t border-white/10 pt-4 text-xs text-gray-500">
          <span>Model: {review.model_name || "Not specified"}</span>
          <span>Created: {formatDate(review.created_at)}</span>
          <span>Started: {formatDate(review.started_at)}</span>
          <span>Completed: {formatDate(review.completed_at)}</span>
        </div>
      </section>

      {/* Finding statistics */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total findings"
          value={findings.length}
          description="Issues identified by AI review"
          icon={Code2}
        />

        <StatCard
          label="Critical"
          value={criticalFindings}
          description="Highest-priority findings"
          icon={ShieldAlert}
        />

        <StatCard
          label="High severity"
          value={highFindings}
          description="Important findings to address"
          icon={XCircle}
        />

        <StatCard
          label="Generated tests"
          value={reviewTests.length}
          description="Persisted generated test files"
          icon={FlaskConical}
        />
      </section>

      {/* Findings */}
      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Review findings
            </h2>
            <p className="mt-1 text-sm text-gray-500">
              Detailed issues identified in the pull request.
            </p>
          </div>

          <span className="text-sm text-gray-400">
            {findings.length} findings
          </span>
        </div>

        {findings.length === 0 ? (
          <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-6">
            <div className="flex items-center gap-3">
              <CheckCircle2 className="h-6 w-6 text-emerald-400" />

              <div>
                <h3 className="font-medium text-emerald-300">
                  No issues identified
                </h3>

                <p className="mt-1 text-sm text-gray-400">
                  The AI review did not identify any findings.
                </p>
              </div>
            </div>
          </div>
        ) : (
          <div className="grid gap-4">
            {findings.map((finding) => (
              <FindingCard key={finding.id} finding={finding} />
            ))}
          </div>
        )}
      </section>

      {/* Test management */}
      <section className="rounded-xl border border-white/10 bg-[#101827] p-5 lg:p-6">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <div className="flex items-center gap-2">
              <FlaskConical className="h-5 w-5 text-blue-400" />

              <h2 className="text-lg font-semibold text-white">
                Test management
              </h2>
            </div>

            <p className="mt-2 text-sm text-gray-400">
              Generate unit tests and execute them in the isolated Docker sandbox.
            </p>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => handleGenerateTests(reviewId)}
              disabled={isGenerating || isExecuting}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isGenerating ? (
                <RefreshCw className="h-4 w-4 animate-spin" />
              ) : (
                <Code2 className="h-4 w-4" />
              )}

              {isGenerating ? "Generating..." : "Generate tests"}
            </button>

            <button
              type="button"
              onClick={() => handleExecuteTests(reviewId)}
              disabled={
                reviewTests.length === 0 || isExecuting || isGenerating
              }
              className="inline-flex items-center justify-center gap-2 rounded-lg border border-white/10 bg-white/5 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {isExecuting ? (
                <RefreshCw className="h-4 w-4 animate-spin" />
              ) : (
                <Play className="h-4 w-4" />
              )}

              {isExecuting ? "Executing..." : "Execute tests"}
            </button>
          </div>
        </div>

        {generationErrors[reviewId] && (
          <div className="mt-4 rounded-lg border border-red-500/20 bg-red-500/5 p-4 text-sm text-red-300">
            {generationErrors[reviewId]}
          </div>
        )}

        {executionErrors[reviewId] && (
          <div className="mt-4 rounded-lg border border-red-500/20 bg-red-500/5 p-4 text-sm text-red-300">
            {executionErrors[reviewId]}
          </div>
        )}

        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          <div className="rounded-lg border border-white/10 bg-[#0b1220] p-4">
            <p className="text-xs text-gray-500">Generated test files</p>
            <p className="mt-2 text-2xl font-semibold text-white">
              {reviewTests.length}
            </p>
          </div>

          <div className="rounded-lg border border-white/10 bg-[#0b1220] p-4">
            <p className="text-xs text-gray-500">Execution runs</p>
            <p className="mt-2 text-2xl font-semibold text-white">
              {reviewRuns.length}
            </p>
          </div>

          <div className="rounded-lg border border-white/10 bg-[#0b1220] p-4">
            <p className="text-xs text-gray-500">Completed runs</p>
            <p className="mt-2 text-2xl font-semibold text-white">
              {passedRuns}
            </p>
          </div>
        </div>
      </section>

      {/* Generated test files */}
      <section>
        <div className="mb-4">
          <h2 className="text-lg font-semibold text-white">
            Generated test files
          </h2>

          <p className="mt-1 text-sm text-gray-500">
            Test code generated and stored for this review.
          </p>
        </div>

        {reviewTests.length === 0 ? (
          <div className="rounded-xl border border-dashed border-white/10 p-8 text-center">
            <FileCode2 className="mx-auto h-8 w-8 text-gray-600" />

            <p className="mt-3 text-sm text-gray-400">
              No generated tests are available yet.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {reviewTests.map((test) => (
              <article
                key={test.id}
                className="overflow-hidden rounded-xl border border-white/10 bg-[#101827]"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 p-4">
                  <div className="flex min-w-0 items-center gap-2">
                    <FileCode2 className="h-4 w-4 shrink-0 text-gray-400" />

                    <p className="break-all text-sm font-medium text-white">
                      {test.file_path}
                    </p>
                  </div>

                  <span
                    className={`rounded-md border px-2 py-1 text-xs capitalize ${statusStyle(
                      test.status
                    )}`}
                  >
                    {test.status}
                  </span>
                </div>

                <pre className="max-h-[420px] overflow-auto bg-[#080d18] p-4 text-xs leading-6 text-gray-300">
                  <code>{test.test_code}</code>
                </pre>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* Execution history */}
      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Execution history
            </h2>

            <p className="mt-1 text-sm text-gray-500">
              Previous Docker sandbox test executions.
            </p>
          </div>

          <span className="text-sm text-gray-400">
            {reviewRuns.length} runs
          </span>
        </div>

        {reviewRuns.length === 0 ? (
          <div className="rounded-xl border border-dashed border-white/10 p-8 text-center">
            <Clock3 className="mx-auto h-8 w-8 text-gray-600" />

            <p className="mt-3 text-sm text-gray-400">
              No test executions have been recorded.
            </p>

            <p className="mt-1 text-xs text-gray-500">
              Generate tests and execute them to see results here.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {[...reviewRuns]
              .sort(
                (a, b) =>
                  new Date(b.created_at).getTime() -
                  new Date(a.created_at).getTime()
              )
              .map((run) => (
                <TestRunCard key={run.id} run={run} />
              ))}
          </div>
        )}
      </section>

      {/* Navigation */}
      <div className="flex flex-wrap justify-between gap-3 border-t border-white/10 pt-6">
        <Link
          href="/dashboard/reviews"
          className="inline-flex items-center gap-2 text-sm text-gray-400 transition hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to reviews
        </Link>

        <Link
          href={`/dashboard/analytics?reviewId=${review.id}`}
          className="inline-flex items-center gap-2 text-sm text-blue-400 transition hover:text-blue-300"
        >
          Explore test analytics
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    </main>
  );
}