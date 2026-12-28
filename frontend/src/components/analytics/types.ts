export interface TestStatistics {
  total_executions: number;
  executions_with_reports: number;
  executions_without_reports: number;
  total_tests: number;
  passed: number;
  failed: number;
  skipped: number;
  errors: number;
  pass_rate_percent: number;
  failure_rate_percent: number;
}

export interface TestRunComparison {
  latest_run_id: string;
  previous_run_id: string | null;
  latest_status: string;
  previous_status: string | null;
  latest_pass_rate_percent: number;
  previous_pass_rate_percent: number | null;
  pass_rate_change_percentage_points: number | null;
  latest_duration_seconds: number;
  previous_duration_seconds: number | null;
  duration_change_seconds: number | null;
}

export interface TestFailureTrend {
  node_id: string;
  failure_count: number;
  affected_runs: number;
  latest_failure_at: string;
  latest_failure_details: string | null;
}

export interface TestDurationTrend {
  test_run_id: string;
  created_at: string;
  status: string;
  duration_seconds: number;
  total_tests: number;
  passed: number;
  failed: number;
  skipped: number;
  errors: number;
}

export interface TestAnalyticsResponse {
  code_review_id: string;
  statistics: TestStatistics;
  comparison: TestRunComparison | null;
  failure_trends: TestFailureTrend[];
  duration_trends: TestDurationTrend[];
}