"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Icon, { type IconName } from "../ui/Icon";

type Item = { label: string; href: string; icon: IconName };

const groups: { label: string; items: Item[] }[] = [
  {
    label: "Workspace",
    items: [
      { label: "Overview", href: "/dashboard", icon: "overview" },
      { label: "Projects", href: "/projects", icon: "projects" },
    ],
  },
  {
    label: "Build",
    items: [
      { label: "Build Studio", href: "/build", icon: "build" },
      { label: "Engineering Studio", href: "/engineering", icon: "engineering" },
      { label: "Agent Command", href: "/agents", icon: "agents" },
    ],
  },
  {
    label: "Quality",
    items: [
      { label: "Debug Center", href: "/debugging", icon: "debug" },
      { label: "Testing Lab", href: "/testing", icon: "testing" },
      { label: "Security Center", href: "/security", icon: "security" },
      { label: "Performance Lab", href: "/performance", icon: "performance" },
    ],
  },
  {
    label: "Operate",
    items: [
      { label: "DevOps Center", href: "/devops", icon: "devops" },
      { label: "Monitoring", href: "/monitoring", icon: "monitoring" },
      { label: "Knowledge Center", href: "/knowledge", icon: "knowledge" },
      { label: "Settings", href: "/settings", icon: "settings" },
    ],
  },
];

export default function Sidebar() {
  const pathname = usePathname();
  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`);

  return (
    <aside className="sidebar">
      <Link className="brand" href="/dashboard">
        <span className="brand-mark">DM</span>
        <span className="brand-text">
          <span className="brand-name">DevMind AI</span>
          <span className="brand-sub">Engineering OS</span>
        </span>
      </Link>

      {groups.map((group) => (
        <nav className="nav-group" key={group.label} aria-label={group.label}>
          <div className="nav-label">{group.label}</div>
          {group.items.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={isActive(item.href) ? "nav-link active" : "nav-link"}
              aria-current={isActive(item.href) ? "page" : undefined}
            >
              <Icon name={item.icon} />
              <span>{item.label}</span>
            </Link>
          ))}
        </nav>
      ))}

      <div className="sidebar-foot">
        <span className="dot" /> Mode A: build new · Mode B: engineer existing
      </div>
    </aside>
  );
}
