
import Link from "next/link";

const features = [
  {
    number: "01",
    title: "AI-powered code reviews",
    description:
      "Identify potential bugs, security vulnerabilities, and code quality issues in your pull requests.",
  },
  {
    number: "02",
    title: "Automated test generation",
    description:
      "Generate meaningful pytest test cases to improve coverage and catch regressions.",
  },
  {
    number: "03",
    title: "Isolated test execution",
    description:
      "Execute generated tests inside secure Docker sandboxes and inspect structured reports.",
  },
];

function ShieldIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      className="h-6 w-6"
      aria-hidden="true"
    >
      <path
        d="M12 2.8 20 6v5.5c0 5-3.4 8.3-8 9.7-4.6-1.4-8-4.7-8-9.7V6l8-3.2Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path
        d="m8.7 12 2.1 2.1 4.6-4.7"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function GithubIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="currentColor"
      className="h-5 w-5"
      aria-hidden="true"
    >
      <path d="M12 .9a11.1 11.1 0 0 0-3.51 21.63c.55.1.76-.24.76-.53v-2.06c-3.1.68-3.75-1.32-3.75-1.32-.5-1.29-1.24-1.63-1.24-1.63-1.02-.7.08-.69.08-.69 1.13.08 1.72 1.16 1.72 1.16 1 .1.76 1.9 3.08 1.44.1-.73.4-1.22.7-1.5-2.48-.28-5.09-1.24-5.09-5.52 0-1.22.44-2.22 1.16-3-.12-.29-.5-1.43.11-2.98 0 0 .95-.3 3.05 1.14a10.6 10.6 0 0 1 5.55 0c2.1-1.43 3.05-1.14 3.05-1.14.61 1.55.23 2.69.11 2.98.72.78 1.16 1.78 1.16 3 0 4.29-2.62 5.23-5.11 5.51.4.35.75 1.03.75 2.08V22c0 .29.2.63.76.52A11.1 11.1 0 0 0 12 .9Z" />
    </svg>
  );
}

export default function Home() {
  const apiUrl = process.env.NEXT_PUBLIC_API_BASE_URL;

  return (
    <main className="relative min-h-screen overflow-hidden bg-[#080d18] text-white">
      <div className="pointer-events-none absolute -left-40 top-20 h-96 w-96 rounded-full bg-blue-600/10 blur-[120px]" />
      <div className="pointer-events-none absolute -right-40 bottom-0 h-96 w-96 rounded-full bg-violet-600/10 blur-[120px]" />

      <div className="relative mx-auto flex min-h-screen max-w-7xl flex-col px-6 sm:px-10">
        <header className="flex h-20 items-center justify-between border-b border-white/[0.08]">
          <Link href="/" className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-400/20 bg-blue-500/10 text-blue-400">
              <ShieldIcon />
            </div>
            <span className="text-lg font-semibold tracking-tight">
              CodeGuardian<span className="text-blue-400"> AI</span>
            </span>
          </Link>

          <span className="hidden text-sm text-slate-400 sm:block">
            Intelligent code quality platform
          </span>
        </header>

        <section className="grid flex-1 items-center gap-16 py-16 lg:grid-cols-[1.15fr_0.85fr] lg:gap-20">
          <div>
            <div className="mb-8 inline-flex items-center gap-2 rounded-full border border-blue-400/20 bg-blue-400/[0.07] px-4 py-2 text-xs font-medium tracking-wide text-blue-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              AI-POWERED SOFTWARE QUALITY
            </div>

            <h1 className="max-w-3xl text-5xl font-semibold leading-[1.12] tracking-tight sm:text-6xl lg:text-7xl">
              Ship better code.
              <span className="mt-2 block bg-gradient-to-r from-blue-400 to-violet-400 bg-clip-text text-transparent">
                With confidence.
              </span>
            </h1>

            <p className="mt-7 max-w-xl text-base leading-8 text-slate-400 sm:text-lg">
              Connect your GitHub repositories, review pull requests with AI,
              generate automated tests, and detect issues before they reach
              production.
            </p>

            <div className="mt-10 flex flex-col gap-4 sm:flex-row">
              <a
                href={`${apiUrl}/auth/github`}
                className="inline-flex h-13 items-center justify-center gap-3 rounded-xl bg-white px-7 text-sm font-semibold text-slate-950 transition hover:bg-blue-50"
              >
                <GithubIcon />
                Continue with GitHub
              </a>
              <a
                href="#features"
                className="inline-flex h-13 items-center justify-center rounded-xl border border-white/10 px-7 text-sm font-medium text-slate-300 transition hover:border-white/25 hover:bg-white/[0.04]"
              >
                Explore features
              </a>
            </div>

            <p className="mt-5 text-xs leading-6 text-slate-500">
              Secure authentication through GitHub OAuth. No separate password
              required.
            </p>
          </div>

          <div className="relative">
            <div className="rounded-2xl border border-white/10 bg-[#101827]/90 p-6 shadow-2xl shadow-black/30 sm:p-8">
              <div className="flex items-center justify-between border-b border-white/[0.08] pb-5">
                <div>
                  <p className="text-sm font-semibold">Code analysis</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Your development quality assistant
                  </p>
                </div>
                <span className="rounded-lg border border-emerald-400/20 bg-emerald-400/10 px-3 py-1.5 text-xs text-emerald-300">
                  Ready
                </span>
              </div>

              <div className="mt-7 space-y-5">
                <div className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-slate-400">
                      Pull request review
                    </span>
                    <span className="text-xs text-blue-300">AI Review</span>
                  </div>
                  <div className="mt-4 space-y-3">
                    <div className="h-2 w-4/5 rounded-full bg-slate-700" />
                    <div className="h-2 w-full rounded-full bg-slate-800" />
                    <div className="h-2 w-3/5 rounded-full bg-slate-800" />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-4">
                    <p className="text-xs text-slate-500">Code findings</p>
                    <p className="mt-2 text-2xl font-semibold">AI</p>
                    <p className="mt-1 text-xs text-slate-500">
                      Severity analysis
                    </p>
                  </div>
                  <div className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-4">
                    <p className="text-xs text-slate-500">Test generation</p>
                    <p className="mt-2 text-2xl font-semibold">Pytest</p>
                    <p className="mt-1 text-xs text-slate-500">
                      Automated testing
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-3 rounded-xl border border-emerald-400/10 bg-emerald-400/[0.05] p-4">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-400/10 text-emerald-300">
                    <ShieldIcon />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-emerald-200">
                      Security-first execution
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Isolated Docker test environments
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <p className="mt-4 text-center text-xs text-slate-600">
              Review · Test · Improve · Repeat
            </p>
          </div>
        </section>

        <section
          id="features"
          className="grid gap-5 border-t border-white/[0.08] py-12 md:grid-cols-3"
        >
          {features.map((feature) => (
            <article key={feature.number} className="py-3">
              <span className="text-xs font-semibold tracking-widest text-blue-400">
                {feature.number}
              </span>
              <h2 className="mt-3 text-base font-semibold">
                {feature.title}
              </h2>
              <p className="mt-2 max-w-sm text-sm leading-6 text-slate-400">
                {feature.description}
              </p>
            </article>
          ))}
        </section>

        <footer className="flex flex-col gap-2 border-t border-white/[0.08] py-6 text-xs text-slate-600 sm:flex-row sm:items-center sm:justify-between">
          <span>© 2026 CodeGuardian AI</span>
          <span>Built for developers who care about quality.</span>
        </footer>
      </div>
    </main>
  );
}
