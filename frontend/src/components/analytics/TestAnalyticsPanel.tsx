"use client";

import type { TestAnalyticsResponse } from "./types";

interface TestAnalyticsPanelProps {
  analytics: TestAnalyticsResponse | undefined;
  loading: boolean;
  error: string;
  limit: number;
  onLoad: () => void;
  onLimitChange: (limit: number) => void;
}

function formatDate(value: string): string {
  return new Date(value).toLocaleString();
}

function formatDuration(value: number): string {
  return `${value.toFixed(2)}s`;
}

export default function TestAnalyticsPanel({
  analytics,
  loading,
  error,
  limit,
  onLoad,
  onLimitChange,
}: TestAnalyticsPanelProps) {
  const statistics = analytics?.statistics;
  const comparison = analytics?.comparison;
  const durationTrends = analytics?.duration_trends ?? [];
  const failureTrends = analytics?.failure_trends ?? [];

  const maximumDuration = Math.max(
    ...durationTrends.map((trend) => trend.duration_seconds),
    1,
  );

  const statisticCards = statistics
    ? [
        {
          label: "Executions",
          value: statistics.total_executions,
          color: "text-blue-400",
        },
        {
          label: "Total Tests",
          value: statistics.total_tests,
          color: "text-slate-200",
        },
        {
          label: "Passed",
          value: statistics.passed,
          color: "text-emerald-400",
        },
        {
          label: "Failed",
          value: statistics.failed,
          color: "text-red-400",
        },
        {
          label: "Skipped",
          value: statistics.skipped,
          color: "text-amber-400",
        },
        {
          label: "Errors",
          value: statistics.errors,
          color: "text-orange-400",
        },
      ]
    : [];

  return (
    <section className="mt-6 border-t border-white/10 pt-5">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h4 className="text-lg font-semibold text-white">
            Test Analytics
          </h4>
          <p className="mt-1 text-sm text-slate-400">
            Execution statistics, recurring failures, and performance trends.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            value={limit}
            onChange={(event) => onLimitChange(Number(event.target.value))}
            className="rounded-lg border border-white/10 bg-[#080d18] px-3 py-2 text-sm text-slate-300 outline-none focus:border-blue-400"
            aria-label="Number of executions to analyze"
          >
            <option value={10}>Last 10 runs</option>
            <option value={30}>Last 30 runs</option>
            <option value={50}>Last 50 runs</option>
            <option value={100}>Last 100 runs</option>
          </select>

          <button
            onClick={onLoad}
            disabled={loading}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading
              ? "Loading..."
              : analytics
                ? "Refresh Analytics"
                : "Load Analytics"}
          </button>
        </div>
      </div>

      {error && (
        <p className="mt-4 rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-400">
          {error}
        </p>
      )}

      {loading && !analytics && (
        <p className="mt-6 text-sm text-slate-400">
          Calculating test analytics...
        </p>
      )}

      {!loading && !analytics && !error && (
        <p className="mt-6 rounded-lg border border-dashed border-white/10 p-5 text-sm text-slate-400">
          Load analytics to inspect test execution performance.
        </p>
      )}

      {analytics && statistics && (
        <div className="mt-6 space-y-6">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {statisticCards.map((item) => (
              <div
                key={item.label}
                className="rounded-xl border border-white/[0.08] bg-[#080d18] p-4"
              >
                <p className="text-xs text-slate-400">{item.label}</p>
                <p className={`mt-2 text-2xl font-semibold ${item.color}`}>
                  {item.value}
                </p>
              </div>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-white/[0.08] bg-[#080d18] p-5">
              <p className="text-sm text-slate-400">Pass Rate</p>
              <p className="mt-2 text-3xl font-semibold text-emerald-400">
                {statistics.pass_rate_percent.toFixed(2)}%
              </p>
              <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-emerald-500 transition-all"
                  style={{
                    width: `${statistics.pass_rate_percent}%`,
                  }}
                />
              </div>
            </div>

            <div className="rounded-xl border border-white/[0.08] bg-[#080d18] p-5">
              <p className="text-sm text-slate-400">Failure Rate</p>
              <p className="mt-2 text-3xl font-semibold text-red-400">
                {statistics.failure_rate_percent.toFixed(2)}%
              </p>
              <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-red-500 transition-all"
                  style={{
                    width: `${statistics.failure_rate_percent}%`,
                  }}
                />
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-white/[0.08] bg-[#080d18] p-5">
            <h5 className="font-semibold text-white">
              Latest Run Comparison
            </h5>

            {comparison ? (
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <div>
                  <p className="text-xs text-slate-400">
                    Latest Pass Rate
                  </p>
                  <p className="mt-1 text-xl font-semibold text-white">
                    {comparison.latest_pass_rate_percent.toFixed(2)}%
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Status: {comparison.latest_status}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-400">
                    Previous Pass Rate
                  </p>
                  <p className="mt-1 text-xl font-semibold text-white">
                    {comparison.previous_pass_rate_percent === null
                      ? "N/A"
                      : `${comparison.previous_pass_rate_percent.toFixed(2)}%`}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Status: {comparison.previous_status ?? "N/A"}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-400">
                    Pass Rate Change
                  </p>
                  <p className="mt-1 text-lg font-semibold text-blue-400">
                    {comparison.pass_rate_change_percentage_points === null
                      ? "N/A"
                      : `${comparison.pass_rate_change_percentage_points > 0 ? "+" : ""}${comparison.pass_rate_change_percentage_points.toFixed(2)} percentage points`}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-400">
                    Duration Change
                  </p>
                  <p className="mt-1 text-lg font-semibold text-blue-400">
                    {comparison.duration_change_seconds === null
                      ? "N/A"
                      : `${comparison.duration_change_seconds > 0 ? "+" : ""}${comparison.duration_change_seconds.toFixed(2)}s`}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Latest: {formatDuration(comparison.latest_duration_seconds)}
                  </p>
                </div>
              </div>
            ) : (
              <p className="mt-3 text-sm text-slate-400">
                A second execution is needed to compare runs.
              </p>
            )}
          </div>

          <div className="rounded-xl border border-white/[0.08] bg-[#080d18] p-5">
            <h5 className="font-semibold text-white">
              Execution Duration Trend
            </h5>
            <p className="mt-1 text-xs text-slate-500">
              Each bar represents one test execution. Older runs appear first.
            </p>

            {durationTrends.length > 0 ? (
              <div className="mt-6 flex h-44 items-end gap-2 overflow-x-auto pb-2">
                {[...durationTrends].reverse().map((trend, index) => {
                  const height = Math.max(
                    (trend.duration_seconds / maximumDuration) * 100,
                    4,
                  );

                  return (
                    <div
                      key={trend.test_run_id}
                      className="flex h-full min-w-8 flex-1 flex-col items-center justify-end gap-2"
                      title={`${formatDate(trend.created_at)} — ${formatDuration(trend.duration_seconds)}`}
                    >
                      <div className="flex h-full w-full items-end">
                        <div
                          className="w-full rounded-t-md bg-blue-500/80 transition-all hover:bg-blue-400"
                          style={{ height: `${height}%` }}
                        />
                      </div>
                      <span className="text-[10px] text-slate-500">
                        {index + 1}
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="mt-4 text-sm text-slate-400">
                No execution reports available.
              </p>
            )}
          </div>

          <div className="rounded-xl border border-white/[0.08] bg-[#080d18] p-5">
            <h5 className="font-semibold text-white">
              Recurring Test Failures
            </h5>

            {failureTrends.length > 0 ? (
              <div className="mt-4 space-y-3">
                {failureTrends.map((failure) => (
                  <div
                    key={failure.node_id}
                    className="rounded-lg border border-red-500/10 bg-red-500/[0.04] p-4"
                  >
                    <p className="break-all text-sm font-medium text-slate-200">
                      {failure.node_id}
                    </p>

                    <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-400">
                      <span>
                        Failures: {failure.failure_count}
                      </span>
                      <span>
                        Affected runs: {failure.affected_runs}
                      </span>
                      <span>
                        Latest: {formatDate(failure.latest_failure_at)}
                      </span>
                    </div>

                    {failure.latest_failure_details && (
                      <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap rounded-md bg-black/30 p-3 text-xs text-red-300">
                        {failure.latest_failure_details}
                      </pre>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-sm text-emerald-400">
                No recurring failures found in the available reports.
              </p>
            )}
          </div>

          <p className="text-xs text-slate-500">
            Reports available: {statistics.executions_with_reports} of{" "}
            {statistics.total_executions} executions.
            {" "}Executions without reports:{" "}
            {statistics.executions_without_reports}.
          </p>
        </div>
      )}
    </section>
  );
}