
"use client";

import { useEffect, useState } from "react";

interface User {
  id: string;
  github_username: string;
  email: string | null;
  avatar_url: string | null;
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL;

export default function DashboardPage() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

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
      } catch {
        setError("Could not connect to CodeGuardian AI. Please try again.");
      } finally {
        setLoading(false);
      }
    }

    loadUser();
  }, []);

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
      </section>
    </main>
  );
}
