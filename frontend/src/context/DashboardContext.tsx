"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import type {
  User,
  Repository,
  PullRequest,
  CodeReview,
  GeneratedTest,
  TestRun,
} from "@/types/dashboard";

import type { TestAnalyticsResponse } from "@/components/analytics/types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL;

interface DashboardContextValue {
  user: User | null;
  loading: boolean;
  error: string;

  repositories: Repository[];
  repositoriesLoading: boolean;
  repositoryError: string;
  loadRepositories: () => Promise<void>;
  handleSyncRepositories: () => Promise<void>;

  pullRequests: PullRequest[];
  pullRequestsLoading: boolean;
  pullRequestError: string;
  loadPullRequests: () => Promise<void>;
  handleSyncPullRequests: () => Promise<void>;

  reviews: Record<string, CodeReview>;
  reviewHistoryLoading: boolean;
  reviewLoading: string | null;
  reviewErrors: Record<string, string>;
  loadReviewHistory: () => Promise<void>;
  handleStartReview: (pullRequestId: string) => Promise<void>;

  reviewHistory: CodeReview[];

  generatedTests: Record<string, GeneratedTest[]>;
  generatingTests: string | null;
  generationErrors: Record<string, string>;
  handleGenerateTests: (reviewId: string) => Promise<void>;

  testRuns: Record<string, TestRun[]>;
  executingTests: string | null;
  executionErrors: Record<string, string>;
  handleExecuteTests: (reviewId: string) => Promise<void>;

  analytics: Record<string, TestAnalyticsResponse>;
  analyticsLoading: Record<string, boolean>;
  analyticsErrors: Record<string, string>;
  analyticsLimits: Record<string, number>;
  handleLoadAnalytics: (reviewId: string) => Promise<void>;
  setAnalyticsLimit: (reviewId: string, limit: number) => void;

  handleLogout: () => Promise<void>;
}

const DashboardContext = createContext<DashboardContextValue | undefined>(
  undefined,
);

export function DashboardProvider({ children }: { children: ReactNode }) {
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

  const [reviewHistory, setReviewHistory] = useState<CodeReview[]>([]);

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

  const loadRepositories = useCallback(async () => {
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
      setRepositoryError("Unable to load repositories. Please try again.");
    } finally {
      setRepositoriesLoading(false);
    }
  }, []);

  const loadPullRequests = useCallback(async () => {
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

      const data: { total: number; pull_requests: PullRequest[] } =
        await response.json();

      setPullRequests(data.pull_requests);
    } catch {
      setPullRequestError("Unable to load pull requests. Please try again.");
    } finally {
      setPullRequestsLoading(false);
    }
  }, []);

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
            },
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
      }),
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
            },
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
      }),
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
      setReviewHistory(data);
      const latestReviews: Record<string, CodeReview> = {};

      for (const review of data) {
        if (!latestReviews[review.pull_request_id]) {
          latestReviews[review.pull_request_id] = review;
        }
      }

      setReviews(latestReviews);

      const reviewIds = Object.values(latestReviews).map(
        (review) => review.id,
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

  const handleSyncRepositories = useCallback(async () => {
    setRepositoriesLoading(true);
    setRepositoryError("");

    try {
      const response = await fetch(`${API_BASE_URL}/repositories/sync`, {
        method: "POST",
        credentials: "include",
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || "Unable to synchronize repositories.");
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
  }, []);

  const handleSyncPullRequests = useCallback(async () => {
    setPullRequestsLoading(true);
    setPullRequestError("");

    try {
      const response = await fetch(`${API_BASE_URL}/pull-requests/sync`, {
        method: "POST",
        credentials: "include",
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(
          data.detail || "Unable to synchronize pull requests.",
        );
      }

      const data: { total: number; pull_requests: PullRequest[] } =
        await response.json();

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
  }, []);

  const handleStartReview = useCallback(async (pullRequestId: string) => {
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
        throw new Error(data.detail || "Unable to complete AI code review.");
      }

      const review: CodeReview = data;

      setReviews((previous) => ({
        ...previous,
        [pullRequestId]: review,
      }));

      setReviewHistory((previous) => [
        review,
        ...previous.filter((item) => item.id !== review.id),
      ]);
    } catch (error) {
      setReviewErrors((previous) => ({
        ...previous,
        [pullRequestId]:
          error instanceof Error ? error.message : "AI code review failed.",
      }));
    } finally {
      setReviewLoading(null);
    }
  }, []);

  const handleGenerateTests = useCallback(async (reviewId: string) => {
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
        },
      );

      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new Error(
          data?.detail || "Unable to generate tests. Please try again.",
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
  }, []);

  const handleExecuteTests = useCallback(async (reviewId: string) => {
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
        },
      );

      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new Error(
          data?.detail || "Unable to execute tests. Please try again.",
        );
      }

      const data: TestRun = await response.json();

      setTestRuns((previous) => ({
        ...previous,
        [reviewId]: [
          data,
          ...(previous[reviewId] || []).filter((run) => run.id !== data.id),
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
  }, []);

  const handleLoadAnalytics = useCallback(async (reviewId: string) => {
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
        throw new Error(data?.detail || "Unable to load test analytics.");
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
  }, [analyticsLimits]);

  const setAnalyticsLimit = useCallback((reviewId: string, limit: number) => {
    setAnalyticsLimits((previous) => ({
      ...previous,
      [reviewId]: limit,
    }));
  }, []);

  useEffect(() => {
    let active = true;

    async function initializeDashboard() {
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

        if (!active) return;

        setUser(data);

        await Promise.all([
          loadRepositories(),
          loadPullRequests(),
          loadReviewHistory(),
        ]);
      } catch {
        if (active) {
          setError("Could not connect to CodeGuardian AI. Please try again.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    initializeDashboard();

    return () => {
      active = false;
    };
  }, [loadRepositories, loadPullRequests, loadReviewHistory]);

  const handleLogout = useCallback(async () => {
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
  }, []);

  const value: DashboardContextValue = {
    user,
    loading,
    error,

    repositories,
    repositoriesLoading,
    repositoryError,
    loadRepositories,
    handleSyncRepositories,

    pullRequests,
    pullRequestsLoading,
    pullRequestError,
    loadPullRequests,
    handleSyncPullRequests,

    reviews,
    reviewHistory,
    reviewHistoryLoading,
    reviewLoading,
    reviewErrors,
    loadReviewHistory,
    handleStartReview,

    generatedTests,
    generatingTests,
    generationErrors,
    handleGenerateTests,

    testRuns,
    executingTests,
    executionErrors,
    handleExecuteTests,

    analytics,
    analyticsLoading,
    analyticsErrors,
    analyticsLimits,
    handleLoadAnalytics,
    setAnalyticsLimit,

    handleLogout,
  };

  return (
    <DashboardContext.Provider value={value}>
      {children}
    </DashboardContext.Provider>
  );
}

export function useDashboard() {
  const context = useContext(DashboardContext);

  if (!context) {
    throw new Error("useDashboard must be used within DashboardProvider.");
  }

  return context;
}
