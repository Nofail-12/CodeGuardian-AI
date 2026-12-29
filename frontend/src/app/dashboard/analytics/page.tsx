"use client";

import {
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
} from "react";
import Link from "next/link";
import {
  Activity,
  AlertCircle,
  ArrowDownRight,
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  Clock3,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  XCircle,
} from "lucide-react";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useDashboard } from "@/context/DashboardContext";
import type { TestAnalyticsResponse } from "@/components/analytics/types";

function subscribeToSearchParams(callback: () => void) {
  window.addEventListener("popstate", callback);

  return () => {
    window.removeEventListener("popstate", callback);
  };
}

function getSearchParamsSnapshot() {
  return window.location.search;
}

function getServerSearchParamsSnapshot() {
  return "";
}

function formatDate(value: string) {
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatDuration(value: number) {
  if (value < 60) return `${value.toFixed(2)}s`;

  const minutes = Math.floor(value / 60);
  const seconds = Math.round(value % 60);

  return `${minutes}m ${seconds}s`;
}

function signedValue(value: number, suffix = "") {
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}${suffix}`;
}

function StatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase();

  const style =
    normalized === "completed" || normalized === "passed"
      ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-400"
      : normalized === "failed" || normalized === "error"
        ? "border-red-500/20 bg-red-500/10 text-red-400"
        : normalized === "running" || normalized === "in_progress"
          ? "border-blue-500/20 bg-blue-500/10 text-blue-400"
          : "border-white/10 bg-white/5 text-gray-400";

  return (
    <span
      className={`inline-flex rounded-md border px-2.5 py-1 text-xs capitalize ${style}`}
    >
      {status.replaceAll("_", " ")}
    </span>
  );
}

function StatCard({
  label,
  value,
  description,
  icon: Icon,
  color,
}: {
  label: string;
  value: string | number;
  description: string;
  icon: React.ElementType;
  color: string;
}) {
  return (
    <div className="rounded-xl border border-white/10 bg-[#101827] p-5 transition hover:border-white/20">
      <div className="flex items-center justify-between">
        <p className="text-sm text-gray-400">{label}</p>
        <Icon className={`h-5 w-5 ${color}`} />
      </div>

      <p className="mt-3 text-2xl font-semibold tracking-tight text-white">
        {value}
      </p>

      <p className="mt-1 text-xs text-gray-500">{description}</p>
    </div>
  );
}

function ChartCard({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-xl border border-white/10 bg-[#101827] p-5 lg:p-6">
      <div>
        <h2 className="font-semibold text-white">{title}</h2>
        <p className="mt-1 text-xs leading-5 text-gray-500">
          {description}
        </p>
      </div>

      <div className="mt-6 h-[280px] w-full">{children}</div>
    </section>
  );
}

function EmptyChart({ message }: { message: string }) {
  return (
    <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-white/10">
      <div className="text-center">
        <BarChart3 className="mx-auto h-8 w-8 text-gray-600" />
        <p className="mt-3 text-sm text-gray-400">{message}</p>
      </div>
    </div>
  );
}

function ComparisonCard({
  analytics,
}: {
  analytics: TestAnalyticsResponse;
}) {
  const comparison = analytics.comparison;

  if (!comparison) {
    return (
      <section className="rounded-xl border border-white/10 bg-[#101827] p-6">
        <h2 className="font-semibold text-white">
          Latest run comparison
        </h2>
        <p className="mt-3 text-sm text-gray-400">
          A second execution is required before two runs can be compared.
        </p>
      </section>
    );
  }

  const passChange = comparison.pass_rate_change_percentage_points;
  const durationChange = comparison.duration_change_seconds;

  return (
    <section className="rounded-xl border border-white/10 bg-[#101827] p-5 lg:p-6">
      <div className="flex items-center gap-2">
        <Activity className="h-5 w-5 text-blue-400" />
        <h2 className="font-semibold text-white">
          Latest run comparison
        </h2>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div className="rounded-lg border border-white/10 bg-[#0b1220] p-4">
          <p className="text-xs text-gray-500">Latest execution</p>
          <div className="mt-2 flex items-center justify-between gap-3">
            <p className="text-2xl font-semibold text-white">
              {comparison.latest_pass_rate_percent.toFixed(2)}%
            </p>
            <StatusBadge status={comparison.latest_status} />
          </div>
          <p className="mt-2 text-xs text-gray-500">
            Pass rate
          </p>
        </div>

        <div className="rounded-lg border border-white/10 bg-[#0b1220] p-4">
          <p className="text-xs text-gray-500">Previous execution</p>
          <div className="mt-2 flex items-center justify-between gap-3">
            <p className="text-2xl font-semibold text-white">
              {comparison.previous_pass_rate_percent === null
                ? "N/A"
                : `${comparison.previous_pass_rate_percent.toFixed(2)}%`}
            </p>
            {comparison.previous_status && (
              <StatusBadge status={comparison.previous_status} />
            )}
          </div>
          <p className="mt-2 text-xs text-gray-500">
            Pass rate
          </p>
        </div>

        <div className="rounded-lg border border-white/10 bg-[#0b1220] p-4">
          <p className="text-xs text-gray-500">Pass rate change</p>

          <div className="mt-2 flex items-center gap-2">
            {passChange !== null && passChange !== 0 && (
              passChange > 0 ? (
                <ArrowUpRight className="h-5 w-5 text-emerald-400" />
              ) : (
                <ArrowDownRight className="h-5 w-5 text-red-400" />
              )
            )}

            <p
              className={`text-xl font-semibold ${
                passChange === null
                  ? "text-gray-400"
                  : passChange > 0
                    ? "text-emerald-400"
                    : passChange < 0
                      ? "text-red-400"
                      : "text-gray-300"
              }`}
            >
              {passChange === null
                ? "N/A"
                : signedValue(passChange, " pp")}
            </p>
          </div>

          <p className="mt-2 text-xs text-gray-500">
            Percentage-point difference
          </p>
        </div>

        <div className="rounded-lg border border-white/10 bg-[#0b1220] p-4">
          <p className="text-xs text-gray-500">Execution duration change</p>

          <div className="mt-2 flex items-center gap-2">
            {durationChange !== null && durationChange !== 0 && (
              durationChange < 0 ? (
                <ArrowDownRight className="h-5 w-5 text-emerald-400" />
              ) : (
                <ArrowUpRight className="h-5 w-5 text-amber-400" />
              )
            )}

            <p className="text-xl font-semibold text-white">
              {durationChange === null
                ? "N/A"
                : signedValue(durationChange, "s")}
            </p>
          </div>

          <p className="mt-2 text-xs text-gray-500">
            Latest duration:{" "}
            {formatDuration(comparison.latest_duration_seconds)}
          </p>
        </div>
      </div>
    </section>
  );
}

export default function AnalyticsPage() {
  const {
    loading,
    reviewHistory,
    reviewHistoryLoading,
    pullRequests,
    repositories,
    analytics,
    analyticsLoading,
    analyticsErrors,
    analyticsLimits,
    handleLoadAnalytics,
    setAnalyticsLimit,
  } = useDashboard();

  const [manualReviewId, setManualReviewId] = useState("");

    const search = useSyncExternalStore(
    subscribeToSearchParams,
    getSearchParamsSnapshot,
    getServerSearchParamsSnapshot
    );

    const queryReviewId = new URLSearchParams(search).get("reviewId");

    const selectedReviewId =
    (manualReviewId &&
    reviewHistory.some((review) => review.id === manualReviewId)
        ? manualReviewId
        : undefined) ??
    (queryReviewId &&
    reviewHistory.some((review) => review.id === queryReviewId)
        ? queryReviewId
        : undefined) ??
    reviewHistory[0]?.id ??
    "";

  // Load analytics whenever the selected review or its history limit changes.
  useEffect(() => {
    if (!selectedReviewId) return;

    void handleLoadAnalytics(selectedReviewId);
  }, [selectedReviewId, handleLoadAnalytics]);

  const selectedReview = reviewHistory.find(
    (review) => review.id === selectedReviewId
  );

  const selectedPullRequest = selectedReview
    ? pullRequests.find(
        (item) => item.id === selectedReview.pull_request_id
      )
    : undefined;

  const selectedRepository = selectedPullRequest
    ? repositories.find(
        (item) => item.id === selectedPullRequest.repository_id
      )
    : undefined;

  const currentAnalytics = analytics[
    selectedReviewId
  ] as TestAnalyticsResponse | undefined;

  const isLoading = selectedReviewId
    ? analyticsLoading[selectedReviewId] ?? false
    : false;

  const error = selectedReviewId
    ? analyticsErrors[selectedReviewId] ?? ""
    : "";

  const limit = selectedReviewId
    ? analyticsLimits[selectedReviewId] ?? 30
    : 30;

  const durationChartData = useMemo(() => {
    const trends = currentAnalytics?.duration_trends ?? [];

    return [...trends].reverse().map((trend, index) => ({
      ...trend,
      run: `Run ${index + 1}`,
      date: formatDate(trend.created_at),
    }));
  }, [currentAnalytics]);

  const outcomeChartData = useMemo(
    () =>
      durationChartData.map((trend) => ({
        run: trend.run,
        passed: trend.passed,
        failed: trend.failed,
        skipped: trend.skipped,
        errors: trend.errors,
      })),
    [durationChartData]
  );

  const statistics = currentAnalytics?.statistics;

  const hasReviews = reviewHistory.length > 0;

  if (loading || reviewHistoryLoading) {
    return (
      <main className="mx-auto max-w-7xl space-y-5 p-6 lg:p-8">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-white/10" />
        <div className="h-32 animate-pulse rounded-xl bg-white/5" />
        <div className="grid gap-4 md:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div
              key={index}
              className="h-28 animate-pulse rounded-xl bg-white/5"
            />
          ))}
        </div>
        <div className="h-72 animate-pulse rounded-xl bg-white/5" />
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-7xl space-y-8 p-6 lg:p-8">
      {/* Heading */}
      <section>
        <div className="flex items-center gap-2 text-sm text-blue-400">
          <TrendingUp className="h-4 w-4" />
          Quality insights
        </div>

        <h1 className="mt-3 text-2xl font-semibold tracking-tight text-white">
          Test Analytics
        </h1>

        <p className="mt-2 max-w-2xl text-sm leading-6 text-gray-400">
          Monitor test quality, execution performance, and recurring failures
          across your AI code reviews.
        </p>
      </section>

      {!hasReviews ? (
        <section className="rounded-xl border border-dashed border-white/10 bg-[#101827] p-12 text-center">
          <BarChart3 className="mx-auto h-10 w-10 text-gray-600" />
          <h2 className="mt-4 text-lg font-semibold text-white">
            No analytics available
          </h2>
          <p className="mt-2 text-sm text-gray-400">
            Complete a code review and execute generated tests to start
            collecting analytics.
          </p>
          <Link
            href="/dashboard/reviews"
            className="mt-5 inline-flex items-center gap-2 text-sm text-blue-400 hover:text-blue-300"
          >
            Browse code reviews
            <ArrowRight className="h-4 w-4" />
          </Link>
        </section>
      ) : (
        <>
          {/* Review selector */}
          <section className="rounded-xl border border-white/10 bg-[#101827] p-5">
            <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
              <div className="min-w-0 flex-1">
                <label
                  htmlFor="analytics-review"
                  className="text-sm font-medium text-white"
                >
                  Select code review
                </label>

                <select
                  id="analytics-review"
                  value={selectedReviewId}
                  onChange={(event) =>
                    setManualReviewId(event.target.value)
                  }
                  className="mt-2 w-full rounded-lg border border-white/10 bg-[#0b1220] px-3 py-3 text-sm text-white outline-none transition focus:border-blue-500/50"
                >
                  {reviewHistory.map((review) => {
                    const pullRequest = pullRequests.find(
                      (item) => item.id === review.pull_request_id
                    );

                    const repository = pullRequest
                      ? repositories.find(
                          (item) => item.id === pullRequest.repository_id
                        )
                      : undefined;

                    return (
                      <option key={review.id} value={review.id}>
                        {repository?.full_name ?? "Unknown repository"}
                        {pullRequest
                          ? ` · PR #${pullRequest.pr_number}`
                          : ""}
                        {" · "}
                        {review.id.slice(0, 8)}
                      </option>
                    );
                  })}
                </select>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <select
                  value={limit}
                  onChange={(event) => {
                    if (!selectedReviewId) return;

                    setAnalyticsLimit(
                      selectedReviewId,
                      Number(event.target.value)
                    );
                  }}
                  aria-label="Execution history limit"
                  className="rounded-lg border border-white/10 bg-[#0b1220] px-3 py-3 text-sm text-gray-300 outline-none focus:border-blue-500/50"
                >
                  <option value={10}>Last 10 runs</option>
                  <option value={30}>Last 30 runs</option>
                  <option value={50}>Last 50 runs</option>
                  <option value={100}>Last 100 runs</option>
                </select>

                <button
                  type="button"
                  onClick={() => void handleLoadAnalytics(selectedReviewId)}
                  disabled={!selectedReviewId || isLoading}
                  className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-3 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <RefreshCw
                    className={`h-4 w-4 ${isLoading ? "animate-spin" : ""}`}
                  />
                  Refresh
                </button>
              </div>
            </div>

            {selectedReview && (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-4">
                <div className="min-w-0">
                  <p className="truncate text-sm text-gray-300">
                    {selectedRepository?.full_name ?? "Unknown repository"}
                    {selectedPullRequest
                      ? ` · ${selectedPullRequest.title}`
                      : ""}
                  </p>
                  <p className="mt-1 text-xs text-gray-500">
                    Review {selectedReview.id}
                  </p>
                </div>

                <Link
                  href={`/dashboard/reviews/${selectedReview.id}`}
                  className="inline-flex shrink-0 items-center gap-2 text-xs text-blue-400 hover:text-blue-300"
                >
                  View review details
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            )}
          </section>

          {/* Loading and errors */}
          {error && (
            <div className="flex items-start gap-3 rounded-xl border border-red-500/20 bg-red-500/5 p-4">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-400" />
              <div>
                <p className="text-sm font-medium text-red-300">
                  Unable to load analytics
                </p>
                <p className="mt-1 text-sm text-gray-400">{error}</p>
              </div>
            </div>
          )}

          {isLoading && !currentAnalytics && (
            <div className="rounded-xl border border-white/10 bg-[#101827] p-10 text-center">
              <RefreshCw className="mx-auto h-7 w-7 animate-spin text-blue-400" />
              <p className="mt-3 text-sm text-gray-400">
                Calculating execution analytics...
              </p>
            </div>
          )}

          {!isLoading && !currentAnalytics && !error && (
            <div className="rounded-xl border border-dashed border-white/10 p-8 text-center">
              <BarChart3 className="mx-auto h-8 w-8 text-gray-600" />
              <p className="mt-3 text-sm text-gray-400">
                No analytics data is available for this review yet.
              </p>
              <p className="mt-1 text-xs text-gray-500">
                Generate and execute tests to build an execution history.
              </p>
            </div>
          )}

          {/* Analytics content */}
          {currentAnalytics && statistics && (
            <>
              <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard
                  label="Executions"
                  value={statistics.total_executions}
                  description={`${statistics.executions_with_reports} with reports`}
                  icon={Activity}
                  color="text-blue-400"
                />

                <StatCard
                  label="Total tests"
                  value={statistics.total_tests}
                  description="Across available execution reports"
                  icon={BarChart3}
                  color="text-purple-400"
                />

                <StatCard
                  label="Passed tests"
                  value={statistics.passed}
                  description={`${statistics.pass_rate_percent.toFixed(1)}% pass rate`}
                  icon={CheckCircle2}
                  color="text-emerald-400"
                />

                <StatCard
                  label="Failed tests"
                  value={statistics.failed + statistics.errors}
                  description={`${statistics.failure_rate_percent.toFixed(1)}% failure rate`}
                  icon={XCircle}
                  color="text-red-400"
                />
              </section>

              {/* Pass/failure rates */}
              <section className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-white/10 bg-[#101827] p-5 lg:p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-gray-400">Pass rate</p>
                      <p className="mt-2 text-3xl font-semibold text-emerald-400">
                        {statistics.pass_rate_percent.toFixed(2)}%
                      </p>
                    </div>
                    <CheckCircle2 className="h-7 w-7 text-emerald-400" />
                  </div>

                  <div className="mt-5 h-3 overflow-hidden rounded-full bg-white/5">
                    <div
                      className="h-full rounded-full bg-emerald-500 transition-all"
                      style={{
                        width: `${Math.min(100, Math.max(0, statistics.pass_rate_percent))}%`,
                      }}
                    />
                  </div>
                  <p className="mt-3 text-xs text-gray-500">
                    {statistics.passed} tests passed
                  </p>
                </div>

                <div className="rounded-xl border border-white/10 bg-[#101827] p-5 lg:p-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-gray-400">Failure rate</p>
                      <p className="mt-2 text-3xl font-semibold text-red-400">
                        {statistics.failure_rate_percent.toFixed(2)}%
                      </p>
                    </div>
                    <ShieldAlert className="h-7 w-7 text-red-400" />
                  </div>

                  <div className="mt-5 h-3 overflow-hidden rounded-full bg-white/5">
                    <div
                      className="h-full rounded-full bg-red-500 transition-all"
                      style={{
                        width: `${Math.min(100, Math.max(0, statistics.failure_rate_percent))}%`,
                      }}
                    />
                  </div>
                  <p className="mt-3 text-xs text-gray-500">
                    {statistics.failed} failed · {statistics.errors} errors
                  </p>
                </div>
              </section>

              {/* Comparison */}
              <ComparisonCard analytics={currentAnalytics} />

              {/* Duration chart */}
              <ChartCard
                title="Execution duration trend"
                description="Track how long each test execution takes. Older runs appear first."
              >
                {durationChartData.length === 0 ? (
                  <EmptyChart message="No execution duration data available." />
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={durationChartData}
                      margin={{ top: 8, right: 12, left: 0, bottom: 4 }}
                    >
                      <CartesianGrid
                        stroke="#ffffff12"
                        strokeDasharray="4 4"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="run"
                        tick={{ fill: "#8491a5", fontSize: 11 }}
                        axisLine={{ stroke: "#ffffff20" }}
                        tickLine={false}
                      />
                      <YAxis
                        tick={{ fill: "#8491a5", fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                        width={48}
                        tickFormatter={(value: number) => `${value}s`}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#101827",
                          border: "1px solid #ffffff20",
                          borderRadius: "10px",
                          color: "#ffffff",
                          fontSize: "12px",
                        }}
                        labelStyle={{ color: "#cbd5e1" }}
                        formatter={(value) => [
                          `${Number(value).toFixed(2)}s`,
                          "Duration",
                        ]}
                        labelFormatter={(label, payload) =>
                          payload?.[0]?.payload?.date ?? label
                        }
                      />
                      <Line
                        type="monotone"
                        dataKey="duration_seconds"
                        name="Duration"
                        stroke="#60a5fa"
                        strokeWidth={3}
                        dot={{
                          r: 4,
                          fill: "#60a5fa",
                          stroke: "#101827",
                          strokeWidth: 2,
                        }}
                        activeDot={{ r: 6 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </ChartCard>

              {/* Test outcomes */}
              <ChartCard
                title="Test outcomes by execution"
                description="Compare passed, failed, skipped, and errored tests across runs."
              >
                {outcomeChartData.length === 0 ? (
                  <EmptyChart message="No test outcome data available." />
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={outcomeChartData}
                      margin={{ top: 8, right: 12, left: 0, bottom: 4 }}
                    >
                      <CartesianGrid
                        stroke="#ffffff12"
                        strokeDasharray="4 4"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="run"
                        tick={{ fill: "#8491a5", fontSize: 11 }}
                        axisLine={{ stroke: "#ffffff20" }}
                        tickLine={false}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fill: "#8491a5", fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                        width={35}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#101827",
                          border: "1px solid #ffffff20",
                          borderRadius: "10px",
                          color: "#ffffff",
                          fontSize: "12px",
                        }}
                        labelStyle={{ color: "#cbd5e1" }}
                      />
                      <Legend
                        wrapperStyle={{
                          fontSize: "12px",
                          color: "#94a3b8",
                        }}
                      />
                      <Bar
                        dataKey="passed"
                        name="Passed"
                        stackId="tests"
                        fill="#10b981"
                      />
                      <Bar
                        dataKey="failed"
                        name="Failed"
                        stackId="tests"
                        fill="#ef4444"
                      />
                      <Bar
                        dataKey="skipped"
                        name="Skipped"
                        stackId="tests"
                        fill="#f59e0b"
                      />
                      <Bar
                        dataKey="errors"
                        name="Errors"
                        stackId="tests"
                        fill="#f97316"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </ChartCard>

              {/* Recurring failures */}
              <section className="rounded-xl border border-white/10 bg-[#101827] p-5 lg:p-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <AlertCircle className="h-5 w-5 text-red-400" />
                      <h2 className="font-semibold text-white">
                        Recurring test failures
                      </h2>
                    </div>
                    <p className="mt-1 text-xs text-gray-500">
                      Tests that repeatedly fail across execution history.
                    </p>
                  </div>

                  <span className="text-xs text-gray-500">
                    {currentAnalytics.failure_trends.length} recurring failures
                  </span>
                </div>

                {currentAnalytics.failure_trends.length === 0 ? (
                  <div className="mt-5 rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-5">
                    <div className="flex items-center gap-3">
                      <CheckCircle2 className="h-5 w-5 text-emerald-400" />
                      <p className="text-sm text-emerald-300">
                        No recurring failures found in the available reports.
                      </p>
                    </div>
                  </div>
                ) : (
                  <div className="mt-5 space-y-3">
                    {currentAnalytics.failure_trends.map((failure) => (
                      <article
                        key={failure.node_id}
                        className="rounded-lg border border-red-500/10 bg-red-500/[0.04] p-4"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <p className="min-w-0 break-all text-sm font-medium text-gray-200">
                            {failure.node_id}
                          </p>

                          <span className="shrink-0 rounded-md border border-red-500/20 bg-red-500/10 px-2 py-1 text-xs text-red-400">
                            {failure.failure_count} failures
                          </span>
                        </div>

                        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-gray-500">
                          <span>
                            Affected runs: {failure.affected_runs}
                          </span>
                          <span>
                            Latest: {formatDate(failure.latest_failure_at)}
                          </span>
                        </div>

                        {failure.latest_failure_details && (
                          <pre className="mt-3 max-h-48 overflow-auto whitespace-pre-wrap rounded-lg bg-black/30 p-3 text-xs leading-5 text-red-300">
                            {failure.latest_failure_details}
                          </pre>
                        )}
                      </article>
                    ))}
                  </div>
                )}
              </section>

              {/* Report coverage */}
              <section className="rounded-xl border border-white/10 bg-[#101827] p-5">
                <div className="flex items-center gap-2">
                  <Clock3 className="h-5 w-5 text-gray-400" />
                  <h2 className="font-semibold text-white">
                    Report coverage
                  </h2>
                </div>

                <div className="mt-4 flex flex-wrap gap-x-8 gap-y-3">
                  <div>
                    <p className="text-xl font-semibold text-white">
                      {statistics.executions_with_reports}
                    </p>
                    <p className="mt-1 text-xs text-gray-500">
                      Executions with reports
                    </p>
                  </div>

                  <div>
                    <p className="text-xl font-semibold text-gray-400">
                      {statistics.executions_without_reports}
                    </p>
                    <p className="mt-1 text-xs text-gray-500">
                      Executions without reports
                    </p>
                  </div>

                  <div>
                    <p className="text-xl font-semibold text-white">
                      {statistics.total_executions}
                    </p>
                    <p className="mt-1 text-xs text-gray-500">
                      Total executions
                    </p>
                  </div>
                </div>
              </section>
            </>
          )}
        </>
      )}

      <div className="flex flex-wrap justify-between gap-3 border-t border-white/10 pt-6">
        <Link
          href="/dashboard"
          className="inline-flex items-center gap-2 text-sm text-gray-400 transition hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Dashboard overview
        </Link>

        <Link
          href="/dashboard/tests"
          className="inline-flex items-center gap-2 text-sm text-blue-400 transition hover:text-blue-300"
        >
          Test management
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    </main>
  );
}