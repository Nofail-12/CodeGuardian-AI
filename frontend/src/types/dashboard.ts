export interface User {
  id: string;
  github_username: string;
  email: string | null;
  avatar_url: string | null;
}

export interface Repository {
  id: string;
  github_repo_id: number;
  full_name: string;
  default_branch: string;
  is_private: boolean;
}

export interface PullRequest {
  id: string;
  github_pr_id: number;
  pr_number: number;
  title: string;
  state: string;
  head_sha: string;
  base_sha: string;
  repository_id: string;
}

export interface ReviewFinding {
  id: string;
  category: "bug" | "security" | "performance" | "code_quality";
  severity: "critical" | "high" | "medium" | "low";
  title: string;
  description: string;
  file_path: string;
  start_line: number;
  end_line: number | null;
}

export interface CodeReview {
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

export interface GeneratedTest {
  id: string;
  code_review_id: string;
  file_path: string;
  test_code: string;
  status: string;
}

export interface TestCaseReport {
  node_id: string;
  outcome: "passed" | "failed" | "skipped" | "error";
  duration_seconds: number;
  failure_details: string | null;
}

export interface TestCollectionError {
  node_id: string;
  details: string;
}

export interface TestExecutionReport {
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

export interface TestRun {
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
