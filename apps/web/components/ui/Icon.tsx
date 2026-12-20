type IconName =
  | "overview" | "projects" | "build" | "engineering" | "agents" | "debug"
  | "testing" | "security" | "performance" | "devops" | "monitoring"
  | "knowledge" | "settings" | "arrow" | "shield" | "bolt" | "git" | "spark";

const paths: Record<IconName, React.ReactNode> = {
  overview: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  projects: <><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2.5h7A1.5 1.5 0 0 1 19 10v7.5A1.5 1.5 0 0 1 17.5 19h-13A1.5 1.5 0 0 1 3 17.5z" /></>,
  build: <><path d="M4 6.5 12 3l8 3.5v11L12 21l-8-3.5z" /><path d="M4 6.5 12 10l8-3.5M12 10v11" /></>,
  engineering: <><circle cx="6" cy="6" r="2.5" /><circle cx="6" cy="18" r="2.5" /><circle cx="18" cy="12" r="2.5" /><path d="M8.5 6h4a3 3 0 0 1 3 3v.5M8.5 18h4a3 3 0 0 0 3-3v-.5" /></>,
  agents: <><rect x="4" y="7" width="16" height="12" rx="2.5" /><path d="M12 3v4M9 13h.01M15 13h.01M10 17h4" /></>,
  debug: <><path d="M8 4.5 10 6M16 4.5 14 6" /><path d="M12 7a5 5 0 0 1 5 5v2a5 5 0 0 1-10 0v-2a5 5 0 0 1 5-5z" /><path d="M3 11h2M19 11h2M3 16h2.5M18.5 16H21M7 20l1.5-1.5M17 20l-1.5-1.5" /></>,
  testing: <><path d="M9 3h6M10 3v7.5L5.5 18a2 2 0 0 0 1.7 3h9.6a2 2 0 0 0 1.7-3L14 10.5V3" /><path d="M7.5 14h9" /></>,
  security: <><path d="M12 3 5 6v6c0 4.2 2.9 7.5 7 9 4.1-1.5 7-4.8 7-9V6z" /><path d="m9.5 12 1.8 1.8L15 10" /></>,
  performance: <><path d="M4 18a9 9 0 1 1 16 0" /><path d="m12 14 4-4" /><circle cx="12" cy="14" r="1.6" /></>,
  devops: <><path d="M12 3c3.5 1.6 6 4.5 6 8 0 3.3-2.7 6-6 6s-6-2.7-6-6c0-3.5 2.5-6.4 6-8z" /><circle cx="12" cy="11" r="2.2" /><path d="M8.5 18.5 7 21M15.5 18.5 17 21" /></>,
  monitoring: <><path d="M3 12h3.5l2.5-6 3 12 2.5-6H21" /></>,
  knowledge: <><path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H10a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H4z" /><path d="M20 5.5A1.5 1.5 0 0 0 18.5 4H14a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h6z" /></>,
  settings: <><path d="M4 7h10M18 7h2M4 17h4M12 17h8" /><circle cx="16" cy="7" r="2" /><circle cx="10" cy="17" r="2" /></>,
  arrow: <><path d="M5 12h13M13 6l6 6-6 6" /></>,
  shield: <><path d="M12 3 5 6v6c0 4.2 2.9 7.5 7 9 4.1-1.5 7-4.8 7-9V6z" /></>,
  bolt: <><path d="M13 3 5 14h5l-1 7 8-11h-5z" /></>,
  git: <><circle cx="6" cy="6" r="2.5" /><circle cx="6" cy="18" r="2.5" /><circle cx="18" cy="10" r="2.5" /><path d="M8.5 6H13a3 3 0 0 1 3 3v.5M8.5 18H13a3 3 0 0 0 3-3v-.5" /></>,
  spark: <><path d="M12 3v5M12 16v5M3 12h5M16 12h5M6.5 6.5 9 9M15 15l2.5 2.5M17.5 6.5 15 9M9 15l-2.5 2.5" /></>,
};

export default function Icon({
  name, size = 16, className,
}: { name: IconName; size?: number; className?: string }) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {paths[name]}
    </svg>
  );
}

export type { IconName };
