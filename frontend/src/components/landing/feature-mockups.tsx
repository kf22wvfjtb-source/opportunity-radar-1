import { useTranslation } from "react-i18next";

/** 01 Collect — shows a sources configuration panel */
export function CollectMockup() {
  const { t } = useTranslation();
  const sources = [
    { name: "Reddit", subsKey: "reddit" },
    { name: "Hacker News", subsKey: "hn" },
    { name: "X (Twitter)", subsKey: "x" },
    { name: "GitHub", subsKey: "github" },
    { name: "ProductHunt", subsKey: "ph" },
    { name: "TechCrunch", subsKey: "techcrunch" },
    { name: "V2EX", subsKey: "v2ex" },
  ];

  return (
    <div className="rounded-xl border border-border/40 bg-card/30 p-4 mask-fade-edges">
      <div className="text-xs font-medium text-muted-foreground mb-3">
        {t("settings.channels.title")}
      </div>
      <div className="space-y-2">
        {sources.map((s, i) => (
          <div
            key={i}
            className="flex items-center justify-between p-3 rounded-lg bg-muted/30 border border-border/20"
          >
            <div>
              <div className="text-sm font-medium text-foreground">{s.name}</div>
              <div className="text-[10px] text-muted-foreground mt-0.5">{t(`landing.mockups.collect.${s.subsKey}`)}</div>
            </div>
            <div
              className="w-8 h-4 rounded-full bg-green-500 relative"
            >
              <div
                className="absolute top-0.5 left-4 w-3 h-3 rounded-full bg-white"
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** 02 Analyze — clean product-style analysis card, unified color scheme */
export function AnalyzeMockup() {
  const { t } = useTranslation();
  const m = "landing.mockups.analyze";
  const scores = [
    { key: "painIntensity", value: 9.2, pct: 92, color: "from-orange-500 to-orange-400", shadow: "rgba(249,115,22,0.3)" },
    { key: "marketSize", value: 7.8, pct: 78, color: "from-blue-500 to-blue-400", shadow: "rgba(59,130,246,0.3)" },
    { key: "feasibility", value: 8.5, pct: 85, color: "from-green-500 to-green-400", shadow: "rgba(34,197,94,0.3)" },
    { key: "monetization", value: 8.1, pct: 81, color: "from-emerald-500 to-teal-400", shadow: "rgba(16,185,129,0.3)" },
    { key: "timing", value: 7.0, pct: 70, color: "from-yellow-500 to-amber-400", shadow: "rgba(234,179,8,0.3)" },
    { key: "competition", value: 3.2, pct: 32, color: "from-rose-500/70 to-red-400/70", shadow: "rgba(244,63,94,0.2)" },
    { key: "founderFit", value: 9.0, pct: 90, color: "from-violet-500 to-purple-400", shadow: "rgba(139,92,246,0.3)" },
  ];

  return (
    <div className="rounded-xl border border-border/40 bg-card/30 overflow-hidden mask-fade-edges">
      {/* Header bar */}
      <div className="px-4 py-3.5 border-b border-border/20 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
            <span className="text-xs font-bold tabular-nums text-primary">87</span>
          </div>
          <div>
            <div className="text-sm font-medium text-foreground">{t(`${m}.title`)}</div>
            <div className="text-[10px] text-muted-foreground">{t(`${m}.subtitle`)}</div>
          </div>
        </div>
        <span className="text-[9px] px-2 py-0.5 rounded-full bg-primary/10 text-primary font-medium">{t(`${m}.badge`)}</span>
      </div>

      {/* 7-dimension scores — soft glowing bars */}
      <div className="px-4 py-4 space-y-3">
        {scores.map((s) => (
          <div key={s.key} className="flex items-center gap-3">
            <span className="text-[10px] text-muted-foreground w-[88px] shrink-0">{t(`${m}.${s.key}`)}</span>
            <div className="flex-1">
              <div className="h-[5px] rounded-full bg-white/[0.04] overflow-hidden">
                <div
                  className={`h-full rounded-full bg-gradient-to-r ${s.color}`}
                  style={{ width: `${s.pct}%`, opacity: 0.85, boxShadow: `0 0 8px 1px ${s.shadow}` }}
                />
              </div>
            </div>
            <span className="text-[11px] font-semibold tabular-nums text-foreground w-7 text-right">{s.value}</span>
          </div>
        ))}
      </div>

      {/* Evidence section */}
      <div className="px-4 pb-4 space-y-3">
        <div className="rounded-lg bg-muted/10 border border-border/10 px-3 py-2.5">
          <div className="text-[9px] text-muted-foreground/50 uppercase tracking-wider mb-1.5">{t(`${m}.userVoice`)}</div>
          <p className="text-[11px] text-muted-foreground leading-relaxed italic">
            &ldquo;{t(`${m}.quote`)}&rdquo;
          </p>
          <div className="text-[9px] text-muted-foreground/40 mt-1.5">{t(`${m}.quoteSource`)}</div>
        </div>
      </div>
    </div>
  );
}

/** 03 Personalize — circular ring scores, same opportunity reframed for two people */
export function PersonalizeMockup() {
  const { t } = useTranslation();
  const m = "landing.mockups.personalize";
  const ringSize = 110;
  const stroke = 5;
  const radius = (ringSize - stroke * 2) / 2;
  const circumference = 2 * Math.PI * radius;

  const profiles = [
    {
      key: "profileA" as const,
      score: 8.7,
      color: "#6366f1",
      glowColor: "rgba(99,102,241,0.35)",
    },
    {
      key: "profileB" as const,
      score: 7.9,
      color: "#8b5cf6",
      glowColor: "rgba(139,92,246,0.25)",
    },
  ];

  return (
    <div className="rounded-xl border border-border/40 bg-card/30 overflow-hidden mask-fade-edges">
      {/* Header */}
      <div className="px-5 py-4 border-b border-border/20">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-primary/10">
            <span className="text-xs font-bold tabular-nums text-primary">87</span>
          </div>
          <div>
            <div className="text-sm font-medium text-foreground">{t(`${m}.opportunity`)}</div>
            <div className="text-[10px] text-muted-foreground">{t(`${m}.subtitle`)}</div>
          </div>
        </div>
      </div>

      {/* Two profiles with circular rings */}
      <div className="grid grid-cols-2 divide-x divide-border/15">
        {profiles.map((p, i) => {
          const progress = (p.score / 10) * circumference;
          return (
            <div key={i} className="px-5 py-6 flex flex-col items-center text-center space-y-4">
              <div className="relative" style={{ width: ringSize, height: ringSize }}>
                <svg width={ringSize} height={ringSize} className="-rotate-90">
                  <defs>
                    <filter id={`ring-glow-${i}`} x="-50%" y="-50%" width="200%" height="200%">
                      <feGaussianBlur stdDeviation="3" />
                    </filter>
                  </defs>
                  <circle
                    cx={ringSize / 2} cy={ringSize / 2} r={radius}
                    fill="none" stroke="rgba(255,255,255,0.04)" strokeWidth={stroke}
                  />
                  <circle
                    cx={ringSize / 2} cy={ringSize / 2} r={radius}
                    fill="none" stroke={p.glowColor} strokeWidth={stroke + 6}
                    strokeDasharray={`${progress} ${circumference}`}
                    strokeLinecap="round"
                    filter={`url(#ring-glow-${i})`}
                  />
                  <circle
                    cx={ringSize / 2} cy={ringSize / 2} r={radius}
                    fill="none" stroke={p.color} strokeWidth={stroke}
                    strokeDasharray={`${progress} ${circumference}`}
                    strokeLinecap="round" opacity={0.85}
                  />
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-2xl font-bold tabular-nums text-foreground">{p.score}</span>
                  <span className="text-[8px] text-muted-foreground/50">{t(`${m}.score10`)}</span>
                </div>
              </div>

              <div>
                <div className="text-sm font-medium text-foreground">{t(`${m}.${p.key}.name`)}</div>
                <div className="text-[10px] text-muted-foreground mt-0.5">{t(`${m}.${p.key}.desc`)}</div>
              </div>

              <div className="pt-3 border-t border-border/15 w-full text-left">
                <div
                  className="text-[9px] uppercase tracking-wider mb-1"
                  style={{ color: p.color, opacity: 0.6 }}
                >
                  {t(`${m}.yourPath`)}
                </div>
                <div className="text-[10px] text-foreground/80 leading-relaxed">{t(`${m}.${p.key}.path`)}</div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** 04 Discover — vivid daily briefing with featured pick + supporting list */
export function DiscoverMockup() {
  const { t } = useTranslation();
  const m = "landing.mockups.discover";

  const items = [
    { score: 87, key: "item1", fit: 8.7 },
    { score: 85, key: "item2", fit: 8.2 },
    { score: 81, key: "item3", fit: 7.6 },
  ];

  return (
    <div className="rounded-xl border border-border/40 bg-card/30 overflow-hidden mask-fade-edges">
      {/* Briefing header */}
      <div className="px-5 py-4 border-b border-border/20">
        <div className="flex items-center justify-between mb-3">
          <span className="text-[10px] font-medium text-muted-foreground">{t(`${m}.header`)}</span>
          <span className="text-[10px] text-muted-foreground/50">{t(`${m}.count`)}</span>
        </div>
        <div className="text-sm text-foreground leading-relaxed">
          {t(`${m}.greetingSimple`)}
        </div>
      </div>

      {/* Featured #1 pick */}
      <div className="mx-4 my-4 rounded-xl border border-primary/20 bg-gradient-to-br from-blue-500/8 to-violet-500/5 p-4 relative overflow-hidden">
        <div className="absolute -top-10 -right-10 w-32 h-32 rounded-full bg-blue-500/10 blur-2xl" />
        <div className="relative">
          <div className="flex items-center gap-2 mb-3">
            <span className="text-[8px] px-1.5 py-0.5 rounded-full bg-primary/15 text-primary font-semibold uppercase tracking-wider">{t(`${m}.pick`)}</span>
            <span className="text-[9px] text-muted-foreground">{t(`${m}.pickMeta`)}</span>
          </div>
          <div className="flex items-center justify-between mb-2">
            <div className="text-base font-semibold text-foreground">{t(`${m}.pickTitle`)}</div>
            <div className="flex items-center justify-center w-10 h-10 rounded-xl bg-primary/10">
              <span className="text-sm font-bold tabular-nums text-primary">93</span>
            </div>
          </div>
          <p className="text-[10px] text-muted-foreground leading-relaxed italic mb-3">
            &ldquo;{t(`${m}.pickQuote`)}&rdquo;
          </p>
          <div className="flex items-center gap-2">
            <span className="text-[9px] text-primary">→</span>
            <span className="text-[10px] text-foreground/80">{t(`${m}.pickAction`)}</span>
          </div>
        </div>
      </div>

      {/* Other opportunities */}
      <div className="px-5 pb-4 space-y-1.5">
        <div className="text-[9px] text-muted-foreground/60 uppercase tracking-wider mb-2">{t(`${m}.trending`)}</div>
        {items.map((item, i) => (
          <div key={i} className="flex items-center gap-3 py-2 border-b border-border/10 last:border-0">
            <div className="flex items-center justify-center w-7 h-7 rounded-lg bg-primary/10 shrink-0">
              <span className="text-[10px] font-bold tabular-nums text-primary">{item.score}</span>
            </div>
            <span className="text-[11px] text-foreground flex-1">{t(`${m}.${item.key}`)}</span>
            <span className="text-[9px] text-muted-foreground/50 tabular-nums">Fit: {item.fit}</span>
          </div>
        ))}
        <div className="text-[10px] text-primary/70 pt-1">{t(`${m}.more`)}</div>
      </div>
    </div>
  );
}
