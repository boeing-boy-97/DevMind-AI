"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const titles: Record<string, { section: string; title: string }> = {
  "/dashboard": { section: "Workspace", title: "Overview" },
  "/projects": { section: "Workspace", title: "Projects" },
  "/build": { section: "Build", title: "Build Studio" },
  "/engineering": { section: "Build", title: "Engineering Studio" },
  "/agents": { section: "Build", title: "Agent Command Center" },
  "/debugging": { section: "Quality", title: "Debug Center" },
  "/testing": { section: "Quality", title: "Testing Lab" },
  "/security": { section: "Quality", title: "Security Center" },
  "/performance": { section: "Quality", title: "Performance Lab" },
  "/devops": { section: "Operate", title: "DevOps Center" },
  "/monitoring": { section: "Operate", title: "Monitoring Center" },
  "/knowledge": { section: "Operate", title: "Knowledge Center" },
  "/settings": { section: "Operate", title: "Settings" },
  "/login": { section: "Account", title: "Sign in" },
};

export default function Topbar() {
  const pathname = usePathname();
  const meta = titles[pathname] ?? { section: "Workspace", title: "DevMind AI" };
  const [mode, setMode] = useState<string | null>(null);
  const [reachable, setReachable] = useState(true);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/v1/system/status", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((s) => {
        if (cancelled) return;
        setMode(s?.auth?.mode ?? null);
        setReachable(true);
      })
      .catch(() => {
        if (cancelled) return;
        setMode(null);
        setReachable(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <header className="topbar">
      <div className="crumbs">
        <span className="crumb-parent">{meta.section}</span>
        <span className="sep">/</span>
        <strong>{meta.title}</strong>
      </div>
      <div className="topbar-actions">
        {reachable && mode && (
          <span className={mode === "enforced" ? "badge badge-success" : "badge badge-warn"}>
            <span className="dot" />
            {mode === "enforced" ? "Auth enforced" : "Auth: dev mode"}
          </span>
        )}
        {!reachable && (
          <span className="badge badge-danger" title="The API host is not reachable from this deployment">
            <span className="dot" />
            API offline
          </span>
        )}
        <Link className="btn btn-secondary btn-sm" href="/knowledge">
          Docs
        </Link>
        <Link className="btn btn-sm" href="/build">
          New build
        </Link>
      </div>
    </header>
  );
}
