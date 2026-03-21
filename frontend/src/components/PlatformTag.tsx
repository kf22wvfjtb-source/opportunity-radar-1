const PLATFORM_CONFIG: Record<string, { label: string; color: string }> = {
  reddit: { label: "Reddit", color: "bg-orange-500/10 text-orange-500" },
  hn: { label: "HN", color: "bg-amber-500/10 text-amber-500" },
  v2ex: { label: "V2EX", color: "bg-teal-500/10 text-teal-500" },
};

export default function PlatformTag({ platform }: { platform: string }) {
  const config = PLATFORM_CONFIG[platform] || {
    label: platform,
    color: "bg-muted text-muted-foreground",
  };
  return (
    <span className={`px-1.5 py-0.5 rounded text-[11px] font-medium ${config.color}`}>
      {config.label}
    </span>
  );
}
