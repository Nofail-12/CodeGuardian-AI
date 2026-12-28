
"use client";

import { useCallback, useEffect, useState } from "react";
import TestAnalyticsPanel from "@/components/analytics/TestAnalyticsPanel";
import type { TestAnalyticsResponse } from "@/components/analytics/types";

interface User {
  id: string;
  github_username: string;
  email: string | null;
  avatar_url: string | null;
}

interface Repository {
  id: string;
  github_repo_id: number;
  full_name: string;
  default_branch: string;
  is_private: boolean;
}

interface PullRequest {
  id: string;
  github_pr_id: number;
  pr_number: number;
  title: string;
  state: string;
  head_sha: string;
  base_sha: string;
  repository_id: string;
}

interface ReviewFinding {
  id: string;
  category: "bug" | "security" | "performance" | "code_quality";
  severity: "critical" | "high" | "medium" | "low";
  title: string;
  description: string;
  file_path: string;
  start_line: number;
  end_line: number | null;
}

interface CodeReview {
  id: string;
  pull_request_id: string;
  status: "pending" | "in_progress" | "completed" | "failed";
  summary: string | null;
  model_name: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  findings: ReviewFinding[];
}

interface GeneratedTest {
  id: string;
  code_review_id: string;
  file_path: string;
  test_code: string;
  status: string;
}

interface TestCaseReport {
  node_id: string;
  outcome: "passed" | "failed" | "skipped" | "error";
  duration_seconds: number;
  failure_details: string | null;
}

interface TestCollectionError {
  node_id: string;
  details: string;
}

interface TestExecutionReport {
  total_tests: number;
  passed: number;
  failed: number;
  skipped: number;
  errors: number;
  duration_seconds: number;
  tests: TestCaseReport[];
  timed_out: boolean;
  output_truncated: boolean;
  collection_errors: TestCollectionError[];
}

interface TestRun {
  id: string;
  code_review_id: string;
  status: string;
  exit_code: number | null;
  execution_summary: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  report: TestExecutionReport | null;
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL;

export default function DashboardPage() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [repositoriesLoading, setRepositoriesLoading] = useState(false);
  const [repositoryError, setRepositoryError] = useState("");
  const [pullRequests, setPullRequests] = useState<PullRequest[]>([]);
  const [pullRequestsLoading, setPullRequestsLoading] = useState(false);
  const [pullRequestError, setPullRequestError] = useState("");
  const [reviews, setReviews] = useState<Record<string, CodeReview>>({});
  const [reviewHistoryLoading, setReviewHistoryLoading] = useState(false);
  const [reviewLoading, setReviewLoading] = useState<string | null>(null);
  const [reviewErrors, setReviewErrors] = useState<Record<string, string>>({});
  const [generatedTests, setGeneratedTests] = useState<
  Record<string, GeneratedTest[]>
  >({});
  const [generatingTests, setGeneratingTests] = useState<string | null>(null);
  const [generationErrors, setGenerationErrors] = useState<
  Record<string, string>
  >({});
  const [testRuns, setTestRuns] = useState<Record<string, TestRun[]>>({});
  const [executingTests, setExecutingTests] = useState<string | null>(null);
  const [executionErrors, setExecutionErrors] = useState<
    Record<string, string>
  >({});
  const [analytics, setAnalytics] = useState<
    Record<string, TestAnalyticsResponse>
  >({});
  const [analyticsLoading, setAnalyticsLoading] = useState<
    Record<string, boolean>
  >({});
  const [analyticsErrors, setAnalyticsErrors] = useState<
    Record<string, string>
  >({});
  const [analyticsLimits, setAnalyticsLimits] = useState<
    Record<string, number>
  >({});

  async function loadRepositories() {
  setRepositoriesLoading(true);
  setRepositoryError("");

  try {
    const response = await fetch(`${API_BASE_URL}/repositories`, {
      method: "GET",
      credentials: "include",
      cache: "no-store",
    });

    if (!response.ok) {
      throw new Error("Unable to load repositories.");
    }

    const data: { total: number; repositories: Repository[] } =
      await response.json();

    setRepositories(data.repositories);
  } catch {
    setRepositoryError(
      "Unable to load repositories. Please try again.",
    );
  } finally {
    setRepositoriesLoading(false);
  }
}

async function loadPullRequests() {
  setPullRequestsLoading(true);
  setPullRequestError("");

  try {
    const response = await fetch(`${API_BASE_URL}/pull-requests`, {
      method: "GET",
      credentials: "include",
      cache: "no-store",
    });

    if (!response.ok) {
      throw new Error("Unable to load pull requests.");
    }

    const data: {
      total: number;
      pull_requests: PullRequest[];
    } = await response.json();

    setPullRequests(data.pull_requests);
  } catch {
    setPullRequestError(
      "Unable to load pull requests. Please try again.",
    );
  } finally {
    setPullRequestsLoading(false);
  }
}

 const loadTestRunHistory = useCallback(async (reviewIds: string[]) => {
  const results = await Promise.all(
    reviewIds.map(async (reviewId) => {
      try {
        const response = await fetch(
          `${API_BASE_URL}/reviews/${reviewId}/test-runs`,
          {
            method: "GET",
            credentials: "include",
            cache: "no-store",
          }
        );

        if (!response.ok) {
          throw new Error(`Unable to load test runs for ${reviewId}`);
        }

        const data: TestRun[] = await response.json();

        return [reviewId, data] as const;
      } catch (error) {
        console.error("Test-run history loading failed:", error);
        return [reviewId, []] as const;
      }
    })
  );

    setTestRuns(Object.fromEntries(results));
}, []);

  const loadGeneratedTestHistory = useCallback(async (reviewIds: string[]) => {
  const results = await Promise.all(
    reviewIds.map(async (reviewId) => {
      try {
        const response = await fetch(
          `${API_BASE_URL}/reviews/${reviewId}/generated-tests`,
          {
            method: "GET",
            credentials: "include",
            cache: "no-store",
          }
        );

        if (!response.ok) {
          throw new Error(`Unable to load generated tests for ${reviewId}`);
        }

        const data: GeneratedTest[] = await response.json();

        return [reviewId, data] as const;
      } catch (error) {
        console.error("Generated-test history loading failed:", error);
        return [reviewId, []] as const;
      }
    })
  );

  setGeneratedTests(Object.fromEntries(results));
}, []);

  const loadReviewHistory = useCallback(async () => {
  setReviewHistoryLoading(true);

  try {
    const response = await fetch(`${API_BASE_URL}/reviews?limit=50`, {
      method: "GET",
      credentials: "include",
      cache: "no-store",
    });

    if (!response.ok) {
      throw new Error("Unable to load review history.");
    }

    const data: CodeReview[] = await response.json();

    const latestReviews: Record<string, CodeReview> = {};

    for (const review of data) {
      if (!latestReviews[review.pull_request_id]) {
        latestReviews[review.pull_request_id] = review;
      }
    }

    setReviews(latestReviews);
    const reviewIds = Object.values(latestReviews).map(
      (review) => review.id
    );

    await Promise.all([
      loadTestRunHistory(reviewIds),
      loadGeneratedTestHistory(reviewIds),
    ]);
  } catch (error) {
    console.error("Review history loading failed:", error);
  } finally {
    setReviewHistoryLoading(false);
  }
}, [loadGeneratedTestHistory, loadTestRunHistory]);


    async function handleSyncPullRequests() {
  setPullRequestsLoading(true);
  setPullRequestError("");

  try {
    const response = await fetch(
      `${API_BASE_URL}/pull-requests/sync`,
      {
        method: "POST",
        credentials: "include",
      },
    );

    if (!response.ok) {
      const data = await response.json();

      throw new Error(
        data.detail || "Unable to synchronize pull requests.",
      );
    }

    const data: {
      total: number;
      pull_requests: PullRequest[];
    } = await response.json();

    setPullRequests(data.pull_requests);
  } catch (error) {
    setPullRequestError(
      error instanceof Error
        ? error.message
        : "Pull request synchronization failed.",
    );
  } finally {
    setPullRequestsLoading(false);
  }
}

    async function handleStartReview(pullRequestId: string) {
  setReviewLoading(pullRequestId);

  setReviewErrors((previous) => ({
    ...previous,
    [pullRequestId]: "",
  }));

  try {
    const response = await fetch(
      `${API_BASE_URL}/pull-requests/${pullRequestId}/review`,
      {
        method: "POST",
        credentials: "include",
      },
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data.detail || "Unable to complete AI code review.",
      );
    }

    const review: CodeReview = data;

    setReviews((previous) => ({
      ...previous,
      [pullRequestId]: review,
    }));
  } catch (error) {
    setReviewErrors((previous) => ({
      ...previous,
      [pullRequestId]:
        error instanceof Error
          ? error.message
          : "AI code review failed.",
    }));
  } finally {
    setReviewLoading(null);
  }
}

    async function handleGenerateTests(reviewId: string) {
  setGeneratingTests(reviewId);

  setGenerationErrors((previous) => ({
    ...previous,
    [reviewId]: "",
  }));

  try {
    const response = await fetch(
      `${API_BASE_URL}/reviews/${reviewId}/generate-tests`,
      {
        method: "POST",
        credentials: "include",
      }
    );

    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new Error(
        data?.detail || "Unable to generate tests. Please try again."
      );
    }

    const data: GeneratedTest[] = await response.json();

    setGeneratedTests((previous) => ({
      ...previous,
      [reviewId]: data,
    }));
  } catch (error) {
    setGenerationErrors((previous) => ({
      ...previous,
      [reviewId]:
        error instanceof Error
          ? error.message
          : "An unexpected error occurred.",
    }));
  } finally {
    setGeneratingTests(null);
  }
}


    async function handleExecuteTests(reviewId: string) {
  setExecutingTests(reviewId);

  setExecutionErrors((previous) => ({
    ...previous,
    [reviewId]: "",
  }));

  try {
    const response = await fetch(
      `${API_BASE_URL}/reviews/${reviewId}/execute-tests`,
      {
        method: "POST",
        credentials: "include",
      }
    );

    if (!response.ok) {
      const data = await response.json().catch(() => null);

      throw new Error(
        data?.detail || "Unable to execute tests. Please try again."
      );
    }

    const data: TestRun = await response.json();

    setTestRuns((previous) => ({
      ...previous,
      [reviewId]: [
        data,
        ...(previous[reviewId] || []).filter(
          (run) => run.id !== data.id
        ),
      ],
    }));
  } catch (error) {
    setExecutionErrors((previous) => ({
      ...previous,
      [reviewId]:
        error instanceof Error
          ? error.message
          : "An unexpected error occurred.",
    }));
  } finally {
    setExecutingTests(null);
  }
}

    async function handleLoadAnalytics(reviewId: string) {
    const limit = analyticsLimits[reviewId] ?? 30;

    setAnalyticsLoading((previous) => ({
      ...previous,
      [reviewId]: true,
    }));

    setAnalyticsErrors((previous) => ({
      ...previous,
      [reviewId]: "",
    }));

    try {
      const response = await fetch(
        `${API_BASE_URL}/reviews/${reviewId}/analytics?limit=${limit}`,
        {
          method: "GET",
          credentials: "include",
          cache: "no-store",
        },
      );

      const data = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(
          data?.detail || "Unable to load test analytics.",
        );
      }

      setAnalytics((previous) => ({
        ...previous,
        [reviewId]: data as TestAnalyticsResponse,
      }));
    } catch (error) {
      setAnalyticsErrors((previous) => ({
        ...previous,
        [reviewId]:
          error instanceof Error
            ? error.message
            : "Unable to load test analytics.",
      }));
    } finally {
      setAnalyticsLoading((previous) => ({
        ...previous,
        [reviewId]: false,
      }));
    }
  }

    async function handleSyncRepositories() {
  setRepositoriesLoading(true);
  setRepositoryError("");

  try {
    const response = await fetch(
      `${API_BASE_URL}/repositories/sync`,
      {
        method: "POST",
        credentials: "include",
      },
    );

    if (!response.ok) {
      const data = await response.json();
      throw new Error(
        data.detail || "Unable to synchronize repositories.",
      );
    }

    const data: { total: number; repositories: Repository[] } =
      await response.json();

    setRepositories(data.repositories);
  } catch (error) {
    setRepositoryError(
      error instanceof Error
        ? error.message
        : "Repository synchronization failed.",
    );
  } finally {
    setRepositoriesLoading(false);
  }
}


  useEffect(() => {
    async function loadUser() {
      try {
        const response = await fetch(`${API_BASE_URL}/auth/me`, {
          method: "GET",
          credentials: "include",
          cache: "no-store",
        });

        if (response.status === 401) {
          window.location.replace("/");
          return;
        }

        if (!response.ok) {
          throw new Error("Unable to load your account.");
        }

        const data: User = await response.json();
        setUser(data);
        await loadRepositories();
        await loadPullRequests();
        await loadReviewHistory();
      } catch {
        setError("Could not connect to CodeGuardian AI. Please try again.");
      } finally {
        setLoading(false);
      }
    }

    loadUser();
    }, [loadReviewHistory]);

  async function handleLogout() {
    try {
      const response = await fetch(`${API_BASE_URL}/auth/logout`, {
        method: "POST",
        credentials: "include",
      });

      if (!response.ok) {
        throw new Error("Logout failed.");
      }

      window.location.replace("/");
    } catch {
      setError("Unable to log out. Please try again.");
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#080d18] text-slate-300">
        Loading your dashboard...
      </main>
    );
  }

  if (error || !user) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-[#080d18] px-6 text-center text-white">
        <p className="text-sm text-red-400">
          {error || "Unable to load your account."}
        </p>
        <button
          onClick={() => window.location.reload()}
          className="rounded-lg bg-blue-500 px-5 py-2 text-sm font-medium hover:bg-blue-400"
        >
          Try again
        </button>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-[#080d18] text-white">
      <header className="flex h-20 items-center justify-between border-b border-white/[0.08] px-6 sm:px-10">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-400/20 bg-blue-500/10 text-blue-400">
            <span className="text-lg font-bold">C</span>
          </div>
          <span className="text-lg font-semibold">
            CodeGuardian <span className="text-blue-400">AI</span>
          </span>
        </div>

        <button
          onClick={handleLogout}
          className="rounded-lg border border-white/10 px-4 py-2 text-sm text-slate-300 transition hover:bg-white/[0.06] hover:text-white"
        >
          Sign out
        </button>
      </header>

      <section className="mx-auto max-w-7xl px-6 py-12 sm:px-10">
        <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-center">
          <div>
            <p className="text-sm text-blue-400">Overview</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">
              Welcome, {user.github_username}
            </h1>
            <p className="mt-2 text-sm text-slate-400">
              Your AI-powered software quality workspace.
            </p>
          </div>

          <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-blue-500/15 font-semibold text-blue-300">
              {user.github_username.charAt(0).toUpperCase()}
            </div>
            <div>
              <p className="text-sm font-medium">{user.github_username}</p>
              <p className="text-xs text-slate-500">
                {user.email || "GitHub account"}
              </p>
            </div>
          </div>
        </div>

        <div className="mt-12 rounded-2xl border border-white/10 bg-[#101827] p-8">
          <p className="text-sm font-medium text-blue-400">
            Authentication successful
          </p>
          <h2 className="mt-3 text-2xl font-semibold">
            Your workspace is ready.
          </h2>
          <p className="mt-3 max-w-2xl text-sm leading-7 text-slate-400">
            Your GitHub account is connected. Next, you&apos;ll be able to
            synchronize repositories, analyze pull requests, generate tests,
            and inspect execution reports.
          </p>
        </div>
        <div className="mt-8 rounded-2xl border border-white/10 bg-[#101827] p-8">
  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
    <div>
      <p className="text-sm font-medium text-blue-400">
        GitHub Integration
      </p>
      <h2 className="mt-2 text-2xl font-semibold">
        Your repositories
      </h2>
      <p className="mt-2 text-sm text-slate-400">
        Synchronize and manage your connected GitHub repositories.
      </p>
    </div>

    <button
      onClick={handleSyncRepositories}
      disabled={repositoriesLoading}
      className="rounded-lg bg-blue-500 px-5 py-3 text-sm font-medium text-white transition hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-50"
    >
      {repositoriesLoading ? "Please wait..." : "Sync repositories"}
    </button>
  </div>

  {repositoryError && (
    <p className="mt-6 rounded-lg border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
      {repositoryError}
    </p>
  )}

  {repositoriesLoading ? (
    <p className="mt-8 text-sm text-slate-400">
      Loading repositories...
    </p>
  ) : repositories.length === 0 ? (
    <div className="mt-8 rounded-xl border border-dashed border-white/10 p-8 text-center">
      <h3 className="text-lg font-medium text-slate-200">
        No repositories found
      </h3>
      <p className="mt-2 text-sm text-slate-500">
        Click Sync repositories to import your GitHub repositories.
      </p>
    </div>
  ) : (
    <div className="mt-8 space-y-3">
      {repositories.map((repository) => (
        <div
          key={repository.id}
          className="flex flex-col justify-between gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-5 sm:flex-row sm:items-center"
        >
          <div>
            <h3 className="font-medium text-white">
              {repository.full_name}
            </h3>
            <p className="mt-2 text-xs text-slate-500">
              Default branch: {repository.default_branch}
            </p>
          </div>

          <span
            className={`w-fit rounded-full px-3 py-1 text-xs font-medium ${
              repository.is_private
                ? "bg-amber-500/10 text-amber-400"
                : "bg-emerald-500/10 text-emerald-400"
            }`}
          >
            {repository.is_private ? "Private" : "Public"}
          </span>
        </div>
      ))}
    </div>
  )}
</div>
            <div className="mt-8 rounded-2xl border border-white/10 bg-[#101827] p-8">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
            <div>
              <p className="text-sm font-medium text-blue-400">
                Code Review
              </p>
              <h2 className="mt-2 text-2xl font-semibold">
                Pull Requests
              </h2>
              <p className="mt-2 text-sm text-slate-400">
                Synchronize and prepare your GitHub pull requests for AI analysis.
              </p>
            </div>

            <button
              onClick={handleSyncPullRequests}
              disabled={pullRequestsLoading}
              className="rounded-lg bg-blue-500 px-5 py-3 text-sm font-medium text-white transition hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {pullRequestsLoading
                ? "Please wait..."
                : "Sync pull requests"}
            </button>
          </div>

          {pullRequestError && (
            <p className="mt-6 rounded-lg border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
              {pullRequestError}
            </p>
          )}

          {pullRequestsLoading || reviewHistoryLoading ? (
            <p className="mt-8 text-sm text-slate-400">
              Loading pull requests...
            </p>
          ) : pullRequests.length === 0 ? (
            <div className="mt-8 rounded-xl border border-dashed border-white/10 p-8 text-center">
              <h3 className="text-lg font-medium text-slate-200">
                No pull requests found
              </h3>
              <p className="mt-2 text-sm text-slate-500">
                Synchronize your pull requests to see them here.
              </p>
            </div>
          ) : (
            <div className="mt-8 space-y-3">
              {pullRequests.map((pullRequest) => {
                const repository = repositories.find(
                  (item) => item.id === pullRequest.repository_id,
                );

                const statusClasses =
                  pullRequest.state === "open"
                    ? "bg-emerald-500/10 text-emerald-400"
                    : pullRequest.state === "merged"
                      ? "bg-purple-500/10 text-purple-400"
                      : "bg-slate-500/10 text-slate-400";

                return (
                  <div
                    key={pullRequest.id}
                    className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-5"
                  >
                    <div>
                      <h3 className="font-medium text-white">
                        {pullRequest.title}
                      </h3>
                      <p className="mt-2 text-xs text-slate-500">
                        {repository?.full_name || "GitHub repository"}{" "}
                        · #{pullRequest.pr_number}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                    <span
                        className={`w-fit rounded-full px-3 py-1 text-xs font-medium capitalize ${statusClasses}`}
                    >
                        {pullRequest.state}
                    </span>

                    <button
                        onClick={() => handleStartReview(pullRequest.id)}
                        disabled={reviewLoading !== null}
                        className="rounded-lg bg-blue-500 px-4 py-2 text-sm font-medium text-white transition hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                        {reviewLoading === pullRequest.id
                        ? "Analyzing..."
                        : "Run AI Review"}
                    </button>
                    </div>
                            {reviewErrors[pullRequest.id] && (
  <p className="mt-4 rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-400">
    {reviewErrors[pullRequest.id]}
  </p>
)}

{reviews[pullRequest.id] && (
  <div className="mt-6 border-t border-white/10 pt-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h4 className="text-lg font-semibold">
        AI Review Results
      </h4>

      <span className="rounded-full bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-400">
        {reviews[pullRequest.id].status}
      </span>
    </div>

    {reviews[pullRequest.id].summary && (
      <p className="mt-4 text-sm leading-7 text-slate-300">
        {reviews[pullRequest.id].summary}
      </p>
    )}

    <div className="mt-5 space-y-3">
      {reviews[pullRequest.id].findings.map((finding) => {
        const severityClasses = {
          critical: "bg-red-500/10 text-red-400",
          high: "bg-orange-500/10 text-orange-400",
          medium: "bg-yellow-500/10 text-yellow-400",
          low: "bg-blue-500/10 text-blue-400",
        };

        return (
          <div
            key={finding.id}
            className="rounded-xl border border-white/10 bg-[#080d18] p-4"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full px-2.5 py-1 text-xs font-medium capitalize ${severityClasses[finding.severity]}`}
              >
                {finding.severity}
              </span>

              <span className="text-xs text-slate-500">
                {finding.category.replace("_", " ")}
              </span>
            </div>

            <h5 className="mt-3 font-medium text-white">
              {finding.title}
            </h5>

            <p className="mt-2 text-sm leading-6 text-slate-400">
              {finding.description}
            </p>

            <p className="mt-3 text-xs text-blue-400">
              {finding.file_path} : {finding.start_line}
              {finding.end_line
                ? `-${finding.end_line}`
                : ""}
            </p>
          </div>
        );
      })}

            {reviews[pullRequest.id].findings.length === 0 && (
        <p className="rounded-lg border border-white/10 p-4 text-sm text-emerald-400">
          No issues were identified in this review.
        </p>
      )}
    </div>

    {/* AI-Generated Unit Tests */}
    <div className="mt-6 border-t border-white/10 pt-5">
      <button
        onClick={() => handleGenerateTests(reviews[pullRequest.id].id)}
        disabled={generatingTests === reviews[pullRequest.id].id}
        className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {generatingTests === reviews[pullRequest.id].id
          ? "Generating Tests..."
          : "Generate Unit Tests"}
      </button>

      {generationErrors[reviews[pullRequest.id].id] && (
        <p className="mt-3 text-sm text-red-400">
          {generationErrors[reviews[pullRequest.id].id]}
        </p>
      )}

      {generatedTests[reviews[pullRequest.id].id]?.map((test) => (
        <div
          key={test.id}
          className="mt-4 rounded-lg border border-white/10 bg-[#080d18] p-4"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium text-slate-200">
              {test.file_path}
            </p>

            <span className="rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-300">
              {test.status}
            </span>
          </div>

          <pre className="max-h-96 overflow-auto rounded-md bg-slate-900 p-4 text-xs leading-6 text-slate-300">
            <code>{test.test_code}</code>
          </pre>
        </div>
      ))}

                  {/* Docker Test Execution */}
      <div className="mt-6 border-t border-white/10 pt-5">
        <button
          onClick={() => handleExecuteTests(reviews[pullRequest.id].id)}
          disabled={
            executingTests === reviews[pullRequest.id].id ||
            !generatedTests[reviews[pullRequest.id].id]?.length
          }
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {executingTests === reviews[pullRequest.id].id
            ? "Executing Tests in Docker..."
            : "Execute Tests"}
        </button>

        {executionErrors[reviews[pullRequest.id].id] && (
          <p className="mt-3 text-sm text-red-400">
            {executionErrors[reviews[pullRequest.id].id]}
          </p>
        )}

        {testRuns[reviews[pullRequest.id].id]?.map((run) => (
          <div
            key={run.id}
            className="mt-4 rounded-lg border border-white/10 bg-[#080d18] p-4"
          >
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h4 className="font-semibold text-white">
                Test Execution Report
              </h4>

              <span className="rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-300">
                {run.status}
              </span>
            </div>

            <p className="mb-3 text-sm text-slate-400">
              {run.execution_summary || "Execution completed."}
            </p>

            {run.report && (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  {[
                    { label: "Total", value: run.report.total_tests },
                    { label: "Passed", value: run.report.passed },
                    { label: "Failed", value: run.report.failed },
                    { label: "Skipped", value: run.report.skipped },
                    { label: "Errors", value: run.report.errors },
                  ].map((item) => (
                    <div
                      key={item.label}
                      className="rounded-lg bg-slate-900 p-3"
                    >
                      <p className="text-xs text-slate-400">
                        {item.label}
                      </p>
                      <p className="mt-1 text-xl font-semibold text-white">
                        {item.value}
                      </p>
                    </div>
                  ))}
                </div>

                <p className="mt-4 text-sm text-slate-400">
                  Duration: {run.report.duration_seconds.toFixed(2)} seconds
                </p>

                {run.report.timed_out && (
                  <p className="mt-3 text-sm text-amber-400">
                    Execution timed out.
                  </p>
                )}

                {run.report.output_truncated && (
                  <p className="mt-2 text-sm text-amber-400">
                    Test output was truncated.
                  </p>
                )}

                {run.report.tests.map((test, index) => (
                  <div
                    key={`${test.node_id}-${index}`}
                    className="mt-3 rounded-lg border border-white/10 bg-slate-900 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="break-all text-sm text-slate-200">
                        {test.node_id}
                      </p>

                      <span className="text-xs font-medium text-slate-300">
                        {test.outcome}
                      </span>
                    </div>

                    <p className="mt-1 text-xs text-slate-500">
                      {test.duration_seconds.toFixed(3)} seconds
                    </p>

                    {test.failure_details && (
                      <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-black/30 p-3 text-xs text-red-300">
                        {test.failure_details}
                      </pre>
                    )}
                  </div>
                ))}

                {run.report.collection_errors.map((error, index) => (
                  <div
                    key={`${error.node_id}-${index}`}
                    className="mt-3 rounded-lg border border-red-500/20 bg-red-500/5 p-3"
                  >
                    <p className="text-sm font-medium text-red-300">
                      Collection Error
                    </p>
                    <p className="mt-1 text-xs text-slate-300">
                      {error.node_id}
                    </p>
                    <pre className="mt-2 whitespace-pre-wrap text-xs text-red-300">
                      {error.details}
                    </pre>
                  </div>
                ))}
              </>
            )}
          </div>
        ))}
           </div>
    </div>

    {/* Test Analytics Dashboard */}
    <TestAnalyticsPanel
      analytics={analytics[reviews[pullRequest.id].id]}
      loading={
        analyticsLoading[reviews[pullRequest.id].id] ?? false
      }
      error={
        analyticsErrors[reviews[pullRequest.id].id] ?? ""
      }
      limit={analyticsLimits[reviews[pullRequest.id].id] ?? 30}
      onLoad={() =>
        handleLoadAnalytics(reviews[pullRequest.id].id)
      }
      onLimitChange={(limit) =>
        setAnalyticsLimits((previous) => ({
          ...previous,
          [reviews[pullRequest.id].id]: limit,
        }))
      }
    />
  </div>
)}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
