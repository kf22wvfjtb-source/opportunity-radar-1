import { useEffect, useRef, useState, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { onboardingApi } from "@/api/endpoints";
import type { PublicReport, Opportunity } from "@/api/types";
import { Button } from "@/components/ui/button";
import { ArrowRight, Zap, Code, Palette } from "lucide-react";

/* ────────────────────────────────────────────────────────────────────────────
 * Types & Config
 * ────────────────────────────────────────────────────────────────────────── */

interface AnalysisAnimationProps {
  onComplete: () => void;
  userFacts?: string[];
}

const STAGES = [
  { key: "scanning", duration: 30, color: "#818cf8" },
  { key: "filtering", duration: 25, color: "#818cf8" },
  { key: "clustering", duration: 25, color: "#a78bfa" },
  { key: "researching", duration: 25, color: "#a78bfa" },
  { key: "analyzing", duration: 20, color: "#f59e0b" },
  { key: "report", duration: 15, color: "#f59e0b" },
] as const;

const TOTAL_DURATION = STAGES.reduce((s, st) => s + st.duration, 0);

const SIM = {
  sources: 15,
  posts: 1227,
  filtered: 476,
  clusters: 26,
  matched: 28,
  postTitles: [
    "r/SaaS · Need a better way to monitor APIs",
    "HN · Show HN: I built an AI code reviewer",
    "V2EX · 有人做过独立开发吗？分享下经验",
    "X · Just hit $50K MRR with a simple tool",
    "Reddit · Frustrated with slow PR reviews",
    "HN · Ask HN: Best no-code data pipeline?",
    "ProductHunt · New: AI-powered auth solution",
    "V2EX · 程序员副业有什么好的方向",
    "GitHub · Trending: Self-hosted Datadog alt",
    "r/startups · How to validate SaaS ideas",
    "HN · The rise of local-first applications",
    "X · Indie hackers need simpler billing",
    "Reddit · Open source CI/CD for small teams",
    "V2EX · 最近在研究 AI 写代码的效率",
    "DevTo · My journey building a browser ext",
    "HN · Why I left my job to build dev tools",
    "r/webdev · Best practices for webhooks",
    "X · Remote work is changing how we build",
    "ProductHunt · Launch: Visual DB designer",
    "V2EX · 大家怎么管理自己的 side project",
    "Reddit · Lightweight project mgmt needed",
    "HN · Edge computing is the next frontier",
    "GitHub · Starred: Feature flag comparison",
    "r/devops · Log aggregation without pain",
    "X · AI pair programming changed everything",
    "V2EX · 有什么好的 headless CMS 推荐",
    "HN · Testing strategies for LLM apps",
    "Reddit · Rate limiting library recs",
    "DevTo · Building for the creator economy",
    "r/entrepreneur · Status page alternatives",
    "HN · The future of micro-frontends",
    "X · Content creators need better analytics",
    "V2EX · 独立开发者如何找到好的 idea",
    "ProductHunt · New: AI writing assistant",
    "Reddit · Mental health app for developers",
    "HN · Serverless function monitoring gap",
    "GitHub · Trending: Cron job monitor tool",
    "r/SaaS · API versioning best practices",
    "X · Digital nomad tools are underserved",
    "V2EX · 做了一个帮程序员减压的小工具",
  ],
  clusterNames: [
    "AI Code Review",
    "Creator Economy Tools",
    "API Monitoring",
    "Digital Wellness Apps",
    "No-Code Platforms",
    "Remote Collaboration",
    "Auth & Security",
    "Side Project Tooling",
  ],
  researchDimensions: [
    { label: "Pain Intensity", weight: "25%" },
    { label: "Market Size", weight: "15%" },
    { label: "Competition", weight: "10%" },
    { label: "Feasibility", weight: "15%" },
    { label: "Timing", weight: "10%" },
    { label: "Monetization", weight: "10%" },
    { label: "Founder Fit", weight: "15%" },
  ],
  userFacts: [
    "Full-stack developer",
    "Interested in SaaS",
    "React + Python stack",
  ],
};

const CLUSTER_COLORS = [
  { r: 129, g: 140, b: 248 },
  { r: 245, g: 158, b: 11 },
  { r: 52, g: 211, b: 153 },
  { r: 244, g: 63, b: 94 },
  { r: 56, g: 189, b: 248 },
  { r: 251, g: 146, b: 60 },
  { r: 167, g: 139, b: 250 },
  { r: 163, g: 230, b: 53 },
];

const CATEGORY_ICONS: Record<string, typeof Zap> = {
  devtools: Code,
  SaaS: Zap,
  default: Palette,
};

/* ────────────────────────────────────────────────────────────────────────────
 * Helpers
 * ────────────────────────────────────────────────────────────────────────── */

function lerp(a: number, b: number, t: number) {
  return a + (b - a) * t;
}
function easeOut(t: number) {
  return 1 - Math.pow(1 - t, 3);
}
function animatedNum(target: number, progress: number) {
  return Math.round(target * easeOut(Math.min(1, progress)));
}
function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.arcTo(x + w, y, x + w, y + r, r);
  ctx.lineTo(x + w, y + h - r);
  ctx.arcTo(x + w, y + h, x + w - r, y + h, r);
  ctx.lineTo(x + r, y + h);
  ctx.arcTo(x, y + h, x, y + h - r, r);
  ctx.lineTo(x, y + r);
  ctx.arcTo(x, y, x + r, y, r);
}

/* ────────────────────────────────────────────────────────────────────────────
 * Per-stage mutable state (stored in refs, reset per stage)
 * ────────────────────────────────────────────────────────────────────────── */

interface StageState {
  radarPoints: { x: number; y: number; alpha: number; discovered: boolean; label: string }[];
  sweepAngle: number;
  lastPointTime: number;
  funnelParticles: { x: number; y: number; speed: number; passed: boolean | null; alpha: number; fadeOut: boolean; label: string }[];
  funnelInited: boolean;
  filterBeamY: number;
  clusterCenters: { x: number; y: number; label: string; dotCount: number; color: { r: number; g: number; b: number }; titles: string[] }[];
  clusterDots: { x: number; y: number; tx: number; ty: number; vx: number; vy: number; ci: number; alpha: number; size: number; titleIdx: number }[];
  clusterInited: boolean;
  researchNodes: { x: number; y: number; label: string; weight: string; angle: number; alpha: number; appearAt: number; scoreBar: number }[];
  researchParticles: { x: number; y: number; tx: number; ty: number; progress: number; speed: number; alpha: number }[];
  researchInited: boolean;
  matchCards: { x: number; y: number; w: number; h: number; label: string; score: number; pulse: number; alpha: number; appearAt: number }[];
  matchInited: boolean;
}

function createStageState(): StageState {
  return {
    radarPoints: [], sweepAngle: 0, lastPointTime: 0,
    funnelParticles: [], funnelInited: false, filterBeamY: 0,
    clusterCenters: [], clusterDots: [], clusterInited: false,
    researchNodes: [], researchParticles: [], researchInited: false,
    matchCards: [], matchInited: false,
  };
}

/* ────────────────────────────────────────────────────────────────────────────
 * Canvas drawing functions (ported from prototype)
 * ────────────────────────────────────────────────────────────────────────── */

function drawRadar(ctx: CanvasRenderingContext2D, _t: number, _elapsed: number, W: number, H: number, cx: number, cy: number, state: StageState) {
  const maxR = Math.min(W, H) * 0.34;
  state.sweepAngle += 0.025;

  for (let i = 1; i <= 5; i++) { ctx.beginPath(); ctx.arc(cx, cy, (maxR / 5) * i, 0, Math.PI * 2); ctx.strokeStyle = "#1e293b"; ctx.lineWidth = 1; ctx.stroke(); }
  ctx.strokeStyle = "#1e293b"; ctx.lineWidth = 0.5;
  ctx.beginPath(); ctx.moveTo(cx - maxR, cy); ctx.lineTo(cx + maxR, cy); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx, cy - maxR); ctx.lineTo(cx, cy + maxR); ctx.stroke();

  const trail = 0.6;
  const grad = ctx.createConicGradient(state.sweepAngle - trail, cx, cy);
  grad.addColorStop(0, "rgba(129,140,248,0)");
  grad.addColorStop(0.8, "rgba(129,140,248,0.12)");
  grad.addColorStop(1, "rgba(129,140,248,0.25)");
  ctx.beginPath(); ctx.moveTo(cx, cy);
  ctx.arc(cx, cy, maxR, state.sweepAngle - trail, state.sweepAngle);
  ctx.closePath(); ctx.fillStyle = grad; ctx.fill();

  ctx.beginPath(); ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.cos(state.sweepAngle) * maxR, cy + Math.sin(state.sweepAngle) * maxR);
  ctx.strokeStyle = "#818cf8"; ctx.lineWidth = 1.5; ctx.stroke();

  const now = Date.now();
  if (now - state.lastPointTime > 500 && state.radarPoints.length < 65) {
    const angle = Math.random() * Math.PI * 2;
    const dist = 0.2 + Math.random() * 0.75;
    state.radarPoints.push({
      x: cx + Math.cos(angle) * maxR * dist, y: cy + Math.sin(angle) * maxR * dist,
      alpha: 0, discovered: false,
      label: SIM.postTitles[state.radarPoints.length % SIM.postTitles.length],
    });
    state.lastPointTime = now;
  }

  for (const p of state.radarPoints) {
    if (!p.discovered) {
      const pa = ((Math.atan2(p.y - cy, p.x - cx) % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
      const sa = ((state.sweepAngle % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
      const diff = Math.abs(sa - pa);
      if (diff < 0.15 || diff > Math.PI * 2 - 0.15) p.discovered = true;
    }
    if (p.discovered && p.alpha < 1) p.alpha = Math.min(1, p.alpha + 0.04);
  }

  const drawnLabels: { x: number; y: number; w: number; h: number }[] = [];
  ctx.font = "10px ui-monospace, monospace";
  for (const p of state.radarPoints) {
    if (p.alpha <= 0) continue;
    ctx.beginPath(); ctx.arc(p.x, p.y, 3, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(129,140,248,${p.alpha})`; ctx.fill();
    ctx.beginPath(); ctx.arc(p.x, p.y, 6, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(129,140,248,${p.alpha * 0.3})`; ctx.lineWidth = 1; ctx.stroke();
    const labelText = p.label.slice(0, 26);
    const lx = p.x + 9, ly = p.y - 4, lw = labelText.length * 6, lh = 14;
    const overlaps = drawnLabels.some(r => lx < r.x + r.w && lx + lw > r.x && ly < r.y + r.h && ly + lh > r.y);
    if (!overlaps) {
      ctx.fillStyle = `rgba(163,163,163,${p.alpha * 0.7})`;
      ctx.fillText(labelText, lx, p.y + 3);
      drawnLabels.push({ x: lx, y: ly, w: lw, h: lh });
    }
  }

  ctx.beginPath(); ctx.arc(cx, cy, 4, 0, Math.PI * 2); ctx.fillStyle = "#818cf8"; ctx.fill();

}

function drawFunnel(ctx: CanvasRenderingContext2D, _t: number, elapsed: number, W: number, H: number, cx: number, _cy: number, state: StageState, nums: { posts: number; filtered: number }) {
  const topW = W * 0.65, botW = W * 0.14, topY = H * 0.08, botY = H * 0.82;

  if (!state.funnelInited) {
    state.filterBeamY = topY + 10;
    for (let i = 0; i < 50; i++) {
      state.funnelParticles.push({ x: cx + (Math.random() - 0.5) * W * 0.55, y: -20 - Math.random() * H * 0.3, speed: 0.3 + Math.random() * 0.5, passed: null, alpha: 0.8, fadeOut: false, label: SIM.postTitles[i % SIM.postTitles.length] });
    }
    state.funnelInited = true;
  }

  ctx.strokeStyle = "#1e293b"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(cx - topW / 2, topY); ctx.lineTo(cx - botW / 2, botY); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx + topW / 2, topY); ctx.lineTo(cx + botW / 2, botY); ctx.stroke();
  for (let i = 0; i < 5; i++) { const fy = topY + ((botY - topY) / 5) * i; const pr = (fy - topY) / (botY - topY); const hw = lerp(topW / 2, botW / 2, pr); ctx.beginPath(); ctx.moveTo(cx - hw, fy); ctx.lineTo(cx + hw, fy); ctx.strokeStyle = "rgba(30,41,59,0.5)"; ctx.stroke(); }

  state.filterBeamY += 0.15;
  if (state.filterBeamY > botY) state.filterBeamY = topY;
  const bp = (state.filterBeamY - topY) / (botY - topY);
  const bhw = lerp(topW / 2, botW / 2, bp);
  ctx.beginPath(); ctx.moveTo(cx - bhw, state.filterBeamY); ctx.lineTo(cx + bhw, state.filterBeamY);
  ctx.strokeStyle = "rgba(129,140,248,0.7)"; ctx.lineWidth = 2; ctx.stroke();

  const funnelLabelRects: { x: number; y: number; w: number; h: number }[] = [];
  for (const p of state.funnelParticles) {
    p.y += p.speed;
    if (p.passed === null && p.y > state.filterBeamY - 5 && p.y < state.filterBeamY + 5) { p.passed = Math.random() > 0.6; if (!p.passed) p.fadeOut = true; }
    if (p.fadeOut) { p.alpha -= 0.02; if (p.alpha < 0) p.alpha = 0; }
    const pp = Math.max(0, Math.min(1, (p.y - topY) / (botY - topY)));
    const mhw = lerp(topW / 2, botW / 2, pp);
    if (p.x < cx - mhw) p.x = cx - mhw + 5;
    if (p.x > cx + mhw) p.x = cx + mhw - 5;
    p.x = lerp(p.x, cx, 0.002);
    if (p.y > H + 20 || p.alpha <= 0) { p.y = -20 - Math.random() * 50; p.x = cx + (Math.random() - 0.5) * topW * 0.9; p.alpha = 0.8; p.passed = null; p.fadeOut = false; p.speed = 0.3 + Math.random() * 0.5; p.label = SIM.postTitles[Math.floor(Math.random() * SIM.postTitles.length)]; }
    if (p.alpha <= 0) continue;
    const dc = p.passed === true ? `rgba(129,140,248,${p.alpha})` : p.passed === false ? `rgba(100,100,100,${p.alpha})` : `rgba(163,163,163,${p.alpha * 0.6})`;
    ctx.beginPath(); ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2); ctx.fillStyle = dc; ctx.fill();
    if (p.alpha > 0.3 && p.label) {
      const lt = p.label.slice(0, 22); const flx = p.x + 7, fly = p.y - 4, flw = lt.length * 5.5, flh = 13;
      const foverlaps = funnelLabelRects.some(r => flx < r.x + r.w && flx + flw > r.x && fly < r.y + r.h && fly + flh > r.y);
      if (!foverlaps) { ctx.font = "9px ui-monospace, monospace"; ctx.fillStyle = `rgba(163,163,163,${p.alpha * 0.45})`; ctx.fillText(lt, flx, p.y + 3); funnelLabelRects.push({ x: flx, y: fly, w: flw, h: flh }); }
    }
  }

  const filteredNow = animatedNum(nums.filtered, elapsed / 18);
  ctx.font = "bold 12px system-ui"; ctx.fillStyle = "rgba(129,140,248,0.7)";
  ctx.fillText(`${nums.posts} in`, cx + topW / 2 + 12, topY + 20);
  ctx.fillText(`${filteredNow} out`, cx + botW / 2 + 12, botY - 10);
  return { filteredNow };
}

function drawClusters(ctx: CanvasRenderingContext2D, _t: number, elapsed: number, W: number, H: number, cx: number, cy: number, state: StageState, clusterTarget: number) {
  if (!state.clusterInited) {
    const n = SIM.clusterNames.length;
    const positions = [{ x: cx - W * 0.24, y: cy - H * 0.24 }, { x: cx + W * 0.22, y: cy - H * 0.22 }, { x: cx - W * 0.28, y: cy + H * 0.08 }, { x: cx + W * 0.26, y: cy + H * 0.04 }, { x: cx - W * 0.08, y: cy + H * 0.26 }, { x: cx + W * 0.12, y: cy + H * 0.24 }, { x: cx + W * 0.02, y: cy - H * 0.06 }, { x: cx + W * 0.34, y: cy + H * 0.22 }];
    for (let i = 0; i < n; i++) {
      const dotCount = 8 + Math.floor(Math.random() * 8);
      state.clusterCenters.push({ ...positions[i % positions.length], label: SIM.clusterNames[i], dotCount, color: CLUSTER_COLORS[i % CLUSTER_COLORS.length], titles: SIM.postTitles.slice(i * 5, i * 5 + Math.min(dotCount, 5)) });
    }
    for (let i = 0; i < 100; i++) {
      const ci = i % n; const spread = 35 + Math.sqrt(state.clusterCenters[ci].dotCount) * 14; const angle = Math.random() * Math.PI * 2; const dist = Math.random() * spread;
      state.clusterDots.push({ x: cx + (Math.random() - 0.5) * W * 0.9, y: cy + (Math.random() - 0.5) * H * 0.8, tx: state.clusterCenters[ci].x + Math.cos(angle) * dist, ty: state.clusterCenters[ci].y + Math.sin(angle) * dist, vx: (Math.random() - 0.5) * 2, vy: (Math.random() - 0.5) * 2, ci, alpha: 0.4 + Math.random() * 0.5, size: 2 + Math.random() * 3, titleIdx: i < n * 5 ? Math.floor(i / n) : -1 });
    }
    state.clusterInited = true;
  }

  const chaos = Math.max(0, 1 - elapsed / 10);
  const settle = Math.max(0, Math.min(1, (elapsed - 5) / 13));
  const labelAlpha = Math.max(0, Math.min(1, (elapsed - 10) / 3));
  const titleAlpha = Math.max(0, Math.min(1, (elapsed - 13) / 4));
  const ringAlpha = Math.max(0, Math.min(1, (elapsed - 12) / 5));

  for (const d of state.clusterDots) {
    d.vx += (Math.random() - 0.5) * 0.35 * chaos; d.vy += (Math.random() - 0.5) * 0.35 * chaos;
    d.vx *= 0.97; d.vy *= 0.97;
    const pullStrength = 0.002 + settle * 0.045;
    d.vx += (d.tx - d.x) * pullStrength; d.vy += (d.ty - d.y) * pullStrength;
    const damping = 0.95 - settle * 0.12; d.vx *= damping; d.vy *= damping;
    d.x += d.vx; d.y += d.vy;
    if (d.x < 20 || d.x > W - 20) d.vx *= -0.5;
    if (d.y < 20 || d.y > H - 20) d.vy *= -0.5;
  }

  const byCluster: Record<number, typeof state.clusterDots> = {};
  for (const d of state.clusterDots) { if (!byCluster[d.ci]) byCluster[d.ci] = []; byCluster[d.ci].push(d); }

  if (settle > 0.25) {
    const connBase = (settle - 0.25) * 0.18;
    for (const [ci, group] of Object.entries(byCluster)) {
      const col = state.clusterCenters[Number(ci)].color;
      for (let i = 0; i < group.length; i++) for (let j = i + 1; j < Math.min(group.length, i + 4); j++) {
        const dx = group[i].x - group[j].x, dy = group[i].y - group[j].y, dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < 90) { ctx.beginPath(); ctx.moveTo(group[i].x, group[i].y); ctx.lineTo(group[j].x, group[j].y); ctx.strokeStyle = `rgba(${col.r},${col.g},${col.b},${connBase * (1 - dist / 90)})`; ctx.lineWidth = 0.6; ctx.stroke(); }
      }
    }
  }

  if (settle > 0.35) {
    for (const c of state.clusterCenters) {
      const col = c.color; const r = 50 + Math.sqrt(c.dotCount) * 14; const ha = Math.min(1, (settle - 0.35) * 1.8);
      const g = ctx.createRadialGradient(c.x, c.y, 8, c.x, c.y, r * 1.2);
      g.addColorStop(0, `rgba(${col.r},${col.g},${col.b},${0.12 * ha})`); g.addColorStop(0.5, `rgba(${col.r},${col.g},${col.b},${0.04 * ha})`); g.addColorStop(1, `rgba(${col.r},${col.g},${col.b},0)`);
      ctx.beginPath(); ctx.arc(c.x, c.y, r * 1.2, 0, Math.PI * 2); ctx.fillStyle = g; ctx.fill();
      if (ringAlpha > 0) { ctx.globalAlpha = ringAlpha * 0.35; ctx.setLineDash([4, 6]); ctx.beginPath(); ctx.arc(c.x, c.y, r, 0, Math.PI * 2); ctx.strokeStyle = `rgb(${col.r},${col.g},${col.b})`; ctx.lineWidth = 1; ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1; }
    }
  }

  for (const d of state.clusterDots) {
    const col = state.clusterCenters[d.ci].color;
    if (settle > 0.5) { ctx.beginPath(); ctx.arc(d.x, d.y, d.size + 2, 0, Math.PI * 2); ctx.fillStyle = `rgba(${col.r},${col.g},${col.b},${(settle - 0.5) * 0.1})`; ctx.fill(); }
    ctx.beginPath(); ctx.arc(d.x, d.y, d.size, 0, Math.PI * 2); ctx.fillStyle = `rgba(${col.r},${col.g},${col.b},${d.alpha})`; ctx.fill();
  }

  if (labelAlpha > 0) {
    ctx.globalAlpha = labelAlpha;
    for (const c of state.clusterCenters) {
      const col = c.color; const r = 50 + Math.sqrt(c.dotCount) * 14;
      ctx.font = "bold 16px system-ui"; ctx.textAlign = "center"; ctx.fillStyle = `rgb(${col.r},${col.g},${col.b})`; ctx.fillText(c.label, c.x, c.y - r - 8);
      const countText = `${c.dotCount} posts`; ctx.font = "12px system-ui"; const badgeW = ctx.measureText(countText).width + 14;
      ctx.fillStyle = `rgba(${col.r},${col.g},${col.b},0.12)`; ctx.beginPath(); roundRect(ctx, c.x - badgeW / 2, c.y - r + 2, badgeW, 18, 9); ctx.fill();
      ctx.fillStyle = `rgba(${col.r},${col.g},${col.b},0.7)`; ctx.font = "11px system-ui"; ctx.fillText(countText, c.x, c.y - r + 14);
      ctx.textAlign = "start";
    }
    ctx.globalAlpha = 1;
  }

  if (titleAlpha > 0) {
    ctx.globalAlpha = titleAlpha * 0.8;
    const drawnTitleRects: { x: number; y: number; w: number; h: number }[] = [];
    for (const d of state.clusterDots) {
      if (d.titleIdx < 0) continue; const c = state.clusterCenters[d.ci]; const title = c.titles[d.titleIdx]; if (!title) continue;
      const col = c.color; const lt = title.slice(0, 24); ctx.font = "11px system-ui"; const tw = ctx.measureText(lt).width;
      const lx = d.x + 8, ly = d.y - 6, lw = tw + 4, lh = 15;
      const overlaps = drawnTitleRects.some(r => lx < r.x + r.w + 4 && lx + lw > r.x - 4 && ly < r.y + r.h + 2 && ly + lh > r.y - 2);
      if (!overlaps && lx > 10 && lx + lw < W - 10 && ly > 10 && ly + lh < H - 10) { ctx.fillStyle = `rgba(${col.r},${col.g},${col.b},0.5)`; ctx.fillText(lt, lx, d.y + 4); drawnTitleRects.push({ x: lx, y: ly, w: lw, h: lh }); }
    }
    ctx.globalAlpha = 1;
  }

  return { clsNow: animatedNum(clusterTarget, settle) };
}

function drawResearch(ctx: CanvasRenderingContext2D, t: number, elapsed: number, W: number, H: number, cx: number, cy: number, state: StageState) {
  const maxR = Math.min(W, H) * 0.32;
  if (!state.researchInited) {
    for (let i = 0; i < SIM.researchDimensions.length; i++) {
      const angle = (Math.PI * 2 * i) / SIM.researchDimensions.length - Math.PI / 2;
      state.researchNodes.push({ x: cx + Math.cos(angle) * maxR, y: cy + Math.sin(angle) * maxR, label: SIM.researchDimensions[i].label, weight: SIM.researchDimensions[i].weight, angle, alpha: 0, appearAt: i * 3, scoreBar: 0 });
    }
    state.researchInited = true;
  }

  const analyzedRatio = Math.min(1, elapsed / 22); const hubSize = 18 + analyzedRatio * 18;
  const glowR = hubSize + 35 + Math.sin(t * 0.002) * 5;
  const hubGrad = ctx.createRadialGradient(cx, cy, hubSize * 0.5, cx, cy, glowR);
  hubGrad.addColorStop(0, `rgba(167,139,250,${0.15 + analyzedRatio * 0.1})`); hubGrad.addColorStop(0.5, "rgba(167,139,250,0.04)"); hubGrad.addColorStop(1, "rgba(167,139,250,0)");
  ctx.beginPath(); ctx.arc(cx, cy, glowR, 0, Math.PI * 2); ctx.fillStyle = hubGrad; ctx.fill();

  ctx.beginPath(); ctx.arc(cx, cy, hubSize, 0, Math.PI * 2); ctx.fillStyle = `rgba(167,139,250,${0.12 + Math.sin(t * 0.003) * 0.04})`; ctx.fill();
  ctx.strokeStyle = `rgba(167,139,250,${0.3 + analyzedRatio * 0.2})`; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(cx, cy, hubSize, 0, Math.PI * 2); ctx.stroke();
  ctx.strokeStyle = `rgba(167,139,250,${0.5 + analyzedRatio * 0.3})`; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.arc(cx - 3, cy - 3, 7, 0, Math.PI * 2); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx + 2, cy + 2); ctx.lineTo(cx + 8, cy + 8); ctx.stroke();
  if (analyzedRatio > 0) { ctx.beginPath(); ctx.arc(cx, cy, hubSize + 6, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * analyzedRatio); ctx.strokeStyle = "rgba(167,139,250,0.4)"; ctx.lineWidth = 2; ctx.stroke(); }

  let visibleCount = 0;
  for (const node of state.researchNodes) {
    if (elapsed > node.appearAt) { node.alpha = Math.min(1, node.alpha + 0.035); node.scoreBar = Math.min(1, node.scoreBar + 0.02); visibleCount++; }
    if (node.alpha <= 0) continue;
    const a = node.alpha;
    ctx.strokeStyle = `rgba(167,139,250,${a * 0.12})`; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(node.x, node.y); ctx.stroke();
    if (Math.random() < 0.1 && node.alpha > 0.5) state.researchParticles.push({ x: node.x, y: node.y, tx: cx, ty: cy, progress: 0, speed: 0.006 + Math.random() * 0.014, alpha: 0.7 });
    const cardW = 140, cardH = 44, nx = node.x - cardW / 2, ny = node.y - cardH / 2;
    ctx.globalAlpha = a;
    ctx.fillStyle = "#111"; ctx.beginPath(); roundRect(ctx, nx, ny, cardW, cardH, 10); ctx.fill();
    ctx.strokeStyle = `rgba(167,139,250,${0.25 + node.scoreBar * 0.15})`; ctx.lineWidth = 1; ctx.beginPath(); roundRect(ctx, nx, ny, cardW, cardH, 10); ctx.stroke();
    ctx.font = "bold 10px system-ui"; ctx.fillStyle = "rgba(167,139,250,0.9)"; ctx.textAlign = "center"; ctx.fillText(node.label, node.x, node.y - 5); ctx.textAlign = "start";
    ctx.font = "9px monospace"; ctx.fillStyle = "rgba(167,139,250,0.5)"; ctx.textAlign = "center"; ctx.fillText(node.weight, node.x, node.y + 8); ctx.textAlign = "start";
    const barW = cardW - 20, barH = 3, barX = nx + 10, barY = ny + cardH - 10;
    ctx.fillStyle = "rgba(167,139,250,0.1)"; ctx.fillRect(barX, barY, barW, barH);
    ctx.fillStyle = `rgba(167,139,250,${0.4 + node.scoreBar * 0.3})`; ctx.fillRect(barX, barY, barW * node.scoreBar, barH);
    if (node.alpha > 0.6 && node.scoreBar < 0.95) { const pr = 3 + Math.sin(t * 0.006 + node.angle * 2) * 1.5; ctx.beginPath(); ctx.arc(nx + cardW - 12, ny + 12, pr, 0, Math.PI * 2); ctx.fillStyle = "rgba(245,158,11,0.7)"; ctx.fill(); }
    else if (node.scoreBar >= 0.95) { ctx.beginPath(); ctx.arc(nx + cardW - 12, ny + 12, 4, 0, Math.PI * 2); ctx.fillStyle = "rgba(34,197,94,0.7)"; ctx.fill(); }
    ctx.globalAlpha = 1;
  }

  for (let i = state.researchParticles.length - 1; i >= 0; i--) {
    const p = state.researchParticles[i]; p.progress += p.speed;
    if (p.progress >= 1) { state.researchParticles.splice(i, 1); continue; }
    const px = lerp(p.x, p.tx, easeOut(p.progress)), py = lerp(p.y, p.ty, easeOut(p.progress)), pa = p.alpha * (1 - p.progress * 0.7);
    ctx.beginPath(); ctx.arc(px, py, 1.5 + (1 - p.progress) * 1, 0, Math.PI * 2); ctx.fillStyle = `rgba(167,139,250,${pa})`; ctx.fill();
  }
  return { visibleCount };
}

function drawMatching(ctx: CanvasRenderingContext2D, _t: number, elapsed: number, W: number, _H: number, cx: number, cy: number, state: StageState, userFacts: string[]) {
  if (!state.matchInited) {
    const cardW = Math.min(200, W * 0.22), cardH = 72;
    const matchNames = ["AI Code Review", "Creator Economy Tools", "Digital Wellness Apps", "Smart Home Automation", "Pet Care Community"];
    const matchScores = [9.2, 8.7, 8.4, 7.9, 7.5];
    const startY = cy - (matchNames.length * (cardH + 14)) / 2;
    for (let i = 0; i < matchNames.length; i++) state.matchCards.push({ x: cx + W * 0.08, y: startY + i * (cardH + 14), w: cardW, h: cardH, label: matchNames[i], score: matchScores[i], pulse: Math.random() * Math.PI * 2, alpha: 0, appearAt: i * 3.5 });
    state.matchInited = true;
  }

  const facts = userFacts.length > 0 ? userFacts : SIM.userFacts;
  const pX = cx - W * 0.28, pY = cy - 70, pW = Math.min(220, W * 0.24), pH = 30 + facts.length * 18 + 36;
  ctx.fillStyle = "#1a1a1a"; ctx.beginPath(); roundRect(ctx, pX, pY, pW, pH, 14); ctx.fill();
  ctx.strokeStyle = "#333"; ctx.lineWidth = 1; ctx.beginPath(); roundRect(ctx, pX, pY, pW, pH, 14); ctx.stroke();
  ctx.fillStyle = "#a3a3a3"; ctx.font = "bold 13px system-ui"; ctx.fillText("Your Profile", pX + 16, pY + 26);
  ctx.font = "11px system-ui"; ctx.fillStyle = "#888";
  facts.forEach((f, i) => ctx.fillText(f.length > 28 ? f.slice(0, 26) + "..." : f, pX + 16, pY + 48 + i * 18));
  ctx.fillStyle = "rgba(245,158,11,0.15)"; ctx.beginPath(); roundRect(ctx, pX + 12, pY + pH - 30, pW - 24, 22, 6); ctx.fill();
  ctx.fillStyle = "#f59e0b"; ctx.font = "bold 10px system-ui"; ctx.fillText("Matching...", pX + 16, pY + pH - 14);

  let visibleCards = 0;
  for (const card of state.matchCards) {
    if (elapsed > card.appearAt) card.alpha = Math.min(1, card.alpha + 0.04);
    if (card.alpha <= 0) continue;
    visibleCards++; card.pulse += 0.03; const glow = 0.3 + Math.sin(card.pulse) * 0.15;
    ctx.globalAlpha = card.alpha;
    ctx.fillStyle = "#1a1a1a"; ctx.beginPath(); roundRect(ctx, card.x, card.y, card.w, card.h, 10); ctx.fill();
    ctx.strokeStyle = card.score > 8.5 ? `rgba(245,158,11,${glow})` : "#333"; ctx.lineWidth = card.score > 8.5 ? 1.5 : 1;
    ctx.beginPath(); roundRect(ctx, card.x, card.y, card.w, card.h, 10); ctx.stroke();
    ctx.fillStyle = card.score > 8.5 ? "rgba(245,158,11,0.2)" : "rgba(100,100,100,0.2)"; ctx.beginPath(); roundRect(ctx, card.x + card.w - 38, card.y + 8, 30, 18, 6); ctx.fill();
    ctx.fillStyle = card.score > 8.5 ? "#f59e0b" : "#666"; ctx.font = "bold 10px monospace"; ctx.fillText(card.score.toFixed(1), card.x + card.w - 34, card.y + 21);
    ctx.fillStyle = "#e5e5e5"; ctx.font = "bold 10px system-ui"; ctx.fillText(card.label.slice(0, 18), card.x + 10, card.y + 22);
    ctx.fillStyle = "#666"; ctx.font = "9px system-ui"; ctx.fillText("Opportunity", card.x + 10, card.y + 38);
    const fromX = pX + pW, fromY = pY + pH / 2, toX = card.x, toY = card.y + card.h / 2;
    const lineA = card.score > 8.5 ? glow : 0.1;
    ctx.beginPath(); ctx.moveTo(fromX, fromY); ctx.bezierCurveTo(fromX + (toX - fromX) * 0.4, fromY, fromX + (toX - fromX) * 0.6, toY, toX, toY);
    ctx.strokeStyle = `rgba(245,158,11,${lineA})`; ctx.lineWidth = card.score > 8.5 ? 1.5 : 0.5; ctx.stroke();
    ctx.globalAlpha = 1;
  }
  return { visibleCards };
}

function drawReport(ctx: CanvasRenderingContext2D, t: number, elapsed: number, W: number, H: number, cx: number, cy: number) {
  const docW = Math.min(360, W * 0.4), docH = Math.min(400, H * 0.6), docX = cx - docW / 2, docY = cy - docH / 2 - 10;
  ctx.fillStyle = "rgba(245,158,11,0.03)"; ctx.beginPath(); roundRect(ctx, docX + 4, docY + 4, docW, docH, 16); ctx.fill();
  ctx.fillStyle = "#111"; ctx.beginPath(); roundRect(ctx, docX, docY, docW, docH, 16); ctx.fill();
  ctx.strokeStyle = "rgba(245,158,11,0.15)"; ctx.lineWidth = 1; ctx.beginPath(); roundRect(ctx, docX, docY, docW, docH, 16); ctx.stroke();
  const headerH = 40;
  ctx.fillStyle = "rgba(245,158,11,0.08)"; ctx.beginPath(); roundRect(ctx, docX, docY, docW, headerH, 16); ctx.fill();
  ctx.fillStyle = "rgba(245,158,11,0.08)"; ctx.fillRect(docX, docY + headerH - 16, docW, 16);
  ctx.font = "bold 13px system-ui"; ctx.fillStyle = "rgba(245,158,11,0.8)"; ctx.fillText("Daily Opportunity Report", docX + 16, docY + 25);
  ctx.font = "10px system-ui"; ctx.fillStyle = "#555";
  const today = new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
  ctx.fillText(today, docX + docW - 110, docY + 25);
  const lineH = 10, lineGap = 8, contentTop = docY + headerH + 20;
  const maxLines = Math.floor((docH - headerH - 40) / (lineH + lineGap));
  const linesVisible = Math.min(maxLines, Math.floor(elapsed / 1.2));
  const sections = [0, 5, 10, 15];
  for (let i = 0; i < linesVisible; i++) {
    const ly = contentTop + i * (lineH + lineGap); if (ly > docY + docH - 20) break;
    const isSection = sections.includes(i); const lineW = isSection ? 60 + Math.random() * 40 : 80 + Math.random() * (docW - 120);
    const lineAlpha = Math.min(1, (elapsed - i * 1.2) * 0.15);
    if (isSection) { ctx.fillStyle = `rgba(245,158,11,${lineAlpha * 0.5})`; ctx.beginPath(); roundRect(ctx, docX + 16, ly, lineW, lineH + 2, 3); ctx.fill(); }
    else { ctx.fillStyle = `rgba(255,255,255,${lineAlpha * 0.08})`; ctx.beginPath(); roundRect(ctx, docX + 16, ly, lineW, lineH - 2, 2); ctx.fill(); }
  }
  if (linesVisible > 0 && linesVisible < maxLines) {
    const cursorY = contentTop + (linesVisible - 1) * (lineH + lineGap);
    const cursorAlpha = Math.sin(t * 0.008) > 0 ? 0.8 : 0;
    ctx.fillStyle = `rgba(245,158,11,${cursorAlpha})`; ctx.fillRect(docX + 16 + 80 + Math.random() * 60, cursorY, 2, lineH);
  }
  if (elapsed > 12) {
    const checkAlpha = Math.min(1, (elapsed - 12) * 0.4); ctx.globalAlpha = checkAlpha;
    ctx.beginPath(); ctx.arc(cx, docY + docH + 24, 14, 0, Math.PI * 2); ctx.fillStyle = "rgba(34,197,94,0.15)"; ctx.fill();
    ctx.strokeStyle = "rgba(34,197,94,0.6)"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(cx - 5, docY + docH + 24); ctx.lineTo(cx - 1, docY + docH + 28); ctx.lineTo(cx + 7, docY + docH + 18); ctx.stroke();
    ctx.globalAlpha = 1;
  }
  return { pct: Math.min(100, Math.round((linesVisible / maxLines) * 100)) };
}

/* ────────────────────────────────────────────────────────────────────────────
 * Results Page
 * ────────────────────────────────────────────────────────────────────────── */

function ResultsPage({ report, error, onComplete }: { report: PublicReport | null; error: boolean; onComplete: () => void }) {
  const { t } = useTranslation();

  if (error || !report) {
    return (
      <div className="fixed inset-0 bg-[#0a0a0a] flex flex-col items-center justify-center p-6 z-50">
        <h1 className="text-4xl font-extrabold tracking-tight mb-3">{t("onboarding.animation.results.fallback_title")}</h1>
        <p className="text-sm text-neutral-400 mb-10">{t("onboarding.animation.results.fallback_subtitle")}</p>
        <Button onClick={onComplete} variant="outline" className="border-amber-500 text-amber-500 hover:bg-amber-500/10 px-10 py-3 text-base rounded-2xl">
          {t("onboarding.animation.results.fallback_cta")} <ArrowRight className="ml-2 h-4 w-4" />
        </Button>
      </div>
    );
  }

  const allOpps = [...(report.high_priority || []), ...(report.notable || []), ...(report.low_priority || [])];
  const topOpps = allOpps.slice(0, 3);
  const oppCount = allOpps.length;
  const sourceCount = report.source_breakdown ? Object.keys(report.source_breakdown).length : SIM.sources;

  return (
    <div className="fixed inset-0 bg-[#0a0a0a] flex flex-col items-center justify-center p-6 z-50">
      <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight mb-3">
        {t("onboarding.animation.results.title").split("online")[0]}<span className="text-amber-500">online</span>
      </h1>
      <p className="text-sm text-neutral-400 mb-8">{t("onboarding.animation.results.subtitle", { count: oppCount, sources: sourceCount })}</p>
      {topOpps.length > 0 && (
        <div className="flex gap-5 mb-6 max-w-[800px] w-full">
          {topOpps.map((opp: Opportunity) => {
            const Icon = CATEGORY_ICONS[opp.category] || CATEGORY_ICONS.default;
            return (
              <div key={opp.id} className="flex-1 border border-neutral-800 rounded-2xl p-5 text-left bg-gradient-to-b from-neutral-900 to-neutral-950">
                <div className="flex justify-between items-start mb-3">
                  <div className="w-9 h-9 rounded-[10px] bg-neutral-800 flex items-center justify-center text-neutral-400"><Icon className="h-4 w-4" /></div>
                  <span className="bg-amber-500/15 text-amber-500 text-[13px] font-bold px-2.5 py-1 rounded-lg">{opp.overall_score?.toFixed(1) ?? "—"}</span>
                </div>
                <h3 className="text-sm font-semibold mb-1.5 line-clamp-1">{opp.title}</h3>
                <p className="text-xs text-neutral-500 leading-relaxed line-clamp-2">{opp.one_liner}</p>
              </div>
            );
          })}
        </div>
      )}
      <p className="text-[13px] text-neutral-600 mb-8">{t("onboarding.animation.results.note")}</p>
      <Button onClick={onComplete} variant="outline" className="border-2 border-amber-500 text-amber-500 hover:bg-amber-500/10 px-10 py-3.5 text-[15px] font-semibold rounded-2xl">
        {t("onboarding.animation.results.cta")} <ArrowRight className="ml-2 h-4 w-4" />
      </Button>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────────────────
 * Main Component
 * ────────────────────────────────────────────────────────────────────────── */

export default function AnalysisAnimation({ onComplete, userFacts = [] }: AnalysisAnimationProps) {
  const { t } = useTranslation();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [currentStage, setCurrentStage] = useState(0);
  const [showResults, setShowResults] = useState(false);
  const [publicReport, setPublicReport] = useState<PublicReport | null>(null);
  const [reportError, setReportError] = useState(false);
  const stageStartRef = useRef(Date.now());
  const animFrameRef = useRef(0);
  const stageStateRef = useRef(createStageState());
  const currentStageRef = useRef(0);

  const [headline, setHeadline] = useState("");
  const [headlineColor, setHeadlineColor] = useState("#818cf8");
  const [actionText, setActionText] = useState("");
  const [overallPct, setOverallPct] = useState(0);

  // Real pipeline numbers from public report, fallback to SIM
  const realNumsRef = useRef({ sources: SIM.sources, posts: SIM.posts, filtered: SIM.filtered, clusters: SIM.clusters, opportunities: SIM.matched });

  // Prefetch public report in parallel with animation
  useEffect(() => {
    onboardingApi.publicReport().then(res => {
      setPublicReport(res.data);
      const f = res.data.funnel_stats;
      const s = res.data.stats;
      const allOpps = (res.data.high_priority?.length || 0) + (res.data.notable?.length || 0) + (res.data.low_priority?.length || 0);
      realNumsRef.current = {
        sources: f?.platform_count || (res.data.source_breakdown ? Object.keys(res.data.source_breakdown).length : SIM.sources),
        posts: f?.total_posts || s?.posts_scanned || SIM.posts,
        filtered: f?.stage1_passed || SIM.filtered,
        clusters: f?.clusters_formed || SIM.clusters,
        opportunities: f?.opportunities || allOpps || SIM.matched,
      };
    }).catch(() => setReportError(true));
  }, []);

  useEffect(() => { currentStageRef.current = currentStage; }, [currentStage]);

  const advanceStage = useCallback(() => {
    setCurrentStage(prev => {
      const next = prev + 1;
      if (next >= STAGES.length) { setShowResults(true); return prev; }
      stageStartRef.current = Date.now();
      stageStateRef.current = createStageState();
      return next;
    });
  }, []);

  // Canvas animation loop
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || showResults) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let W: number, H: number, cx: number, cy: number;
    function resize() {
      if (!canvas) return;
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      W = rect.width; H = rect.height;
      canvas.width = W * dpr; canvas.height = H * dpr;
      ctx!.scale(dpr, dpr);
      cx = W / 2; cy = H / 2;
    }
    resize();
    window.addEventListener("resize", resize);

    function animate(frame: number) {
      animFrameRef.current = requestAnimationFrame(animate);
      const stage = currentStageRef.current;
      if (stage >= STAGES.length) return;
      ctx!.clearRect(0, 0, W, H);
      const elapsed = (Date.now() - stageStartRef.current) / 1000;
      const state = stageStateRef.current;

      let priorDuration = 0;
      for (let i = 0; i < stage; i++) priorDuration += STAGES[i].duration;
      const pct = Math.min(100, ((priorDuration + elapsed) / TOTAL_DURATION) * 100);
      setOverallPct(Math.round(pct));

      const nums = realNumsRef.current;
      if (stage === 0) {
        drawRadar(ctx!, frame, elapsed, W, H, cx, cy, state);
        setHeadline(t("onboarding.animation.headlines.scanning", { sources: animatedNum(nums.sources, elapsed / 20), posts: animatedNum(nums.posts, elapsed / 25) }));
        setHeadlineColor("#818cf8"); setActionText(t("onboarding.animation.actions.scanning"));
      } else if (stage === 1) {
        const r = drawFunnel(ctx!, frame, elapsed, W, H, cx, cy, state, nums);
        setHeadline(t("onboarding.animation.headlines.filtering", { total: nums.posts, filtered: r.filteredNow }));
        setHeadlineColor("#818cf8"); setActionText(t("onboarding.animation.actions.filtering"));
      } else if (stage === 2) {
        const r = drawClusters(ctx!, frame, elapsed, W, H, cx, cy, state, nums.clusters);
        setHeadline(t("onboarding.animation.headlines.clustering", { filtered: nums.filtered, clusters: r.clsNow }));
        setHeadlineColor("#a78bfa");
        setActionText(elapsed < 8 ? t("onboarding.animation.actions.clustering_early") : elapsed < 16 ? t("onboarding.animation.actions.clustering_mid") : t("onboarding.animation.actions.clustering_late"));
      } else if (stage === 3) {
        const r = drawResearch(ctx!, frame, elapsed, W, H, cx, cy, state);
        setHeadline(r.visibleCount < 7 ? t("onboarding.animation.headlines.researching_active", { done: r.visibleCount }) : t("onboarding.animation.headlines.researching", { count: 7, done: r.visibleCount }));
        setHeadlineColor("#a78bfa");
        setActionText(r.visibleCount < 7 ? t("onboarding.animation.actions.researching") : t("onboarding.animation.actions.researching_done"));
      } else if (stage === 4) {
        const r = drawMatching(ctx!, frame, elapsed, W, H, cx, cy, state, userFacts ?? []);
        setHeadline(t("onboarding.animation.headlines.analyzing", { clusters: nums.clusters, scored: r.visibleCards }));
        setHeadlineColor("#f59e0b"); setActionText(t("onboarding.animation.actions.analyzing"));
      } else if (stage === 5) {
        const r = drawReport(ctx!, frame, elapsed, W, H, cx, cy);
        setHeadline(t("onboarding.animation.headlines.report", { pct: r.pct }));
        setHeadlineColor("#f59e0b"); setActionText(t("onboarding.animation.actions.report"));
      }

      if (elapsed >= STAGES[stage].duration) advanceStage();
    }

    animFrameRef.current = requestAnimationFrame(animate);
    return () => { cancelAnimationFrame(animFrameRef.current); window.removeEventListener("resize", resize); };
  }, [showResults, advanceStage, t]);

  if (showResults) return <ResultsPage report={publicReport} error={reportError} onComplete={onComplete} />;

  return (
    <div className="fixed inset-0 bg-[#0a0a0a] flex flex-col z-50">
      {/* Top bar */}
      <div className="px-6 py-4 flex items-center gap-2 z-10">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-6 h-6 text-white">
          <circle cx="12" cy="12" r="10" /><line x1="12" y1="2" x2="12" y2="6" /><line x1="12" y1="18" x2="12" y2="22" /><line x1="2" y1="12" x2="6" y2="12" /><line x1="18" y1="12" x2="22" y2="12" />
        </svg>
        <span className="text-sm font-semibold tracking-tight">OpportunityRadar</span>
      </div>

      {/* Progress section */}
      <div className="px-6 pb-6 z-10">
        <div className="max-w-[720px] mx-auto">
          <div className="flex justify-between mb-2">
            <span className="text-xs font-medium text-amber-500">
              {currentStage < STAGES.length ? t(`onboarding.animation.stages.${STAGES[currentStage].key}`) + "..." : "Complete"}
            </span>
            <span className="text-xs text-neutral-400 tabular-nums">{overallPct}%</span>
          </div>
          <div className="h-[3px] bg-slate-800 rounded overflow-hidden mb-4">
            <div className="h-full rounded bg-gradient-to-r from-indigo-400 to-amber-500 transition-[width] duration-1000 ease-out" style={{ width: `${overallPct}%` }} />
          </div>
          <div className="flex justify-between">
            {STAGES.map((s, i) => (
              <div key={s.key} className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full shrink-0 transition-all duration-500" style={{
                  background: i < currentStage ? "#22c55e" : i === currentStage ? s.color : "#333",
                  boxShadow: i === currentStage ? `0 0 6px 2px ${s.color}40` : "none",
                }} />
                <span className="text-[11px] whitespace-nowrap transition-all duration-500" style={{
                  color: i < currentStage ? "#22c55e" : i === currentStage ? "#f59e0b" : "#555",
                  fontWeight: i === currentStage ? 600 : 400,
                }}>
                  {t(`onboarding.animation.stages.${s.key}`)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Canvas area */}
      <div className="flex-1 relative flex items-center justify-center">
        <canvas ref={canvasRef} className="w-full h-full absolute inset-0" />
        <div className="absolute bottom-16 left-0 right-0 text-center z-10 pointer-events-none px-6">
          <h2 className="text-[22px] font-bold transition-opacity duration-700" style={{ color: headlineColor }} dangerouslySetInnerHTML={{ __html: headline.replace(/\d+/g, '<span style="color:#fff;font-weight:800">$&</span>') }} />
        </div>
      </div>

      {/* Bottom bar */}
      <div className="px-6 py-3 flex justify-between z-10">
        <span className="text-xs text-neutral-400">{actionText}</span>
      </div>
    </div>
  );
}
