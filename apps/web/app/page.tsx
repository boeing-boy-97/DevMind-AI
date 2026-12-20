import Link from "next/link";
import Icon, { type IconName } from "../components/ui/Icon";

const modules: { href: string; label: string; icon: IconName }[] = [
  { href: "/projects", label: "Workspace", icon: "projects" },
  { href: "/build", label: "Build Studio", icon: "build" },
  { href: "/engineering", label: "Engineering Studio", icon: "engineering" },
  { href: "/agents", label: "Agent Command", icon: "agents" },
  { href: "/debugging", label: "Code Intelligence", icon: "debug" },
  { href: "/testing", label: "Testing Lab", icon: "testing" },
  { href: "/security", label: "Security Center", icon: "security" },
  { href: "/performance", label: "Performance Lab", icon: "performance" },
  { href: "/devops", label: "DevOps Center", icon: "devops" },
  { href: "/monitoring", label: "Monitoring", icon: "monitoring" },
  { href: "/knowledge", label: "Knowledge Center", icon: "knowledge" },
  { href: "/settings", label: "Settings", icon: "settings" },
];

const stages = [
  { title: "Understand", detail: "Read the repository: languages, routes, tests, risk signals." },
  { title: "Plan", detail: "Orchestrator decomposes the objective into agent tasks with criteria." },
  { title: "Change", detail: "Agents edit an isolated worktree; every patch is applied, not hallucinated." },
  { title: "Verify", detail: "Tests, static analysis and security gates must pass before a PR exists." },
];

export default function Home() {
  return (
    <div>
      <section className="hero">
        <span className="eyebrow">Autonomous software engineering</span>
        <h1>Your engineering org, running continuously.</h1>
        <p>
          DevMind is not a prompt-to-website generator. It reads real repositories, plans work,
          edits code in isolated sandboxes, runs the tests, fixes what breaks, and only then
          opens a pull request — with a report of what changed and why.
        </p>
        <div className="hero-actions">
          <Link className="btn btn-lg" href="/build">
            Start a build
          </Link>
          <Link className="btn btn-secondary btn-lg" href="/engineering">
            Engineer an existing repo
          </Link>
        </div>
        <div className="pill-row">
          <span className="pill">19 agents + orchestrator</span>
          <span className="pill">Verified PRs only</span>
          <span className="pill">Isolated execution</span>
          <span className="pill">Encrypted secrets</span>
          <span className="pill">Cost + latency telemetry</span>
        </div>
      </section>

      <div className="grid-2">
        <Link className="mode-card" href="/build">
          <span className="mode-icon"><Icon name="build" size={18} /></span>
          <span className="badge badge-info">Mode A</span>
          <h3>Build something new</h3>
          <p>
            Describe a system. Get a structured spec, generated code, a passing test suite and a
            deployable artifact — not a single HTML file.
          </p>
          <span className="small mt-8">Open Build Studio →</span>
        </Link>

        <Link className="mode-card" href="/engineering">
          <span className="mode-icon"><Icon name="git" size={18} /></span>
          <span className="badge badge-violet">Mode B</span>
          <h3>Engineer an existing codebase</h3>
          <p>
            Connect a repository and an objective. Agents triage, patch, re-run the suite and
            open a branch with evidence attached.
          </p>
          <span className="small mt-8">Open Engineering Studio →</span>
        </Link>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>How a run works</h2>
          <span className="badge">bounded · auditable · cost-aware</span>
        </div>
        <div className="grid" style={{ marginBottom: 0 }}>
          {stages.map((stage, index) => (
            <div key={stage.title}>
              <div className="eyebrow">Step {index + 1}</div>
              <h3>{stage.title}</h3>
              <p className="muted mb-0">{stage.detail}</p>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Platform modules</h2>
          <span className="muted mb-0">Twelve surfaces, one shared runtime</span>
        </div>
        <div className="module-grid">
          {modules.map((module) => (
            <Link className="module" href={module.href} key={module.href}>
              <Icon name={module.icon} />
              {module.label}
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
