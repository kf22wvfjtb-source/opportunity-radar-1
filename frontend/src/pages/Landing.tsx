import { useTranslation } from "react-i18next";
import LandingNav from "@/components/landing/landing-nav";
import HeroSection from "@/components/landing/hero-section";
import StatsBar from "@/components/landing/stats-bar";
import EraSection from "@/components/landing/era-section";
import ProblemSection from "@/components/landing/problem-section";
import FeatureSection from "@/components/landing/feature-section";
import {
  CollectMockup,
  AnalyzeMockup,
  PersonalizeMockup,
  DiscoverMockup,
} from "@/components/landing/feature-mockups";
import CTASection from "@/components/landing/cta-section";
import FooterSection from "@/components/landing/footer-section";

export default function Landing() {
  const { i18n } = useTranslation();
  const isZh = i18n.language === "zh" || i18n.language?.startsWith("zh");

  const title = isZh
    ? "OpportunityRadar — AI 驱动的创业机会发现平台"
    : "OpportunityRadar — AI-Powered Opportunity Discovery";
  const description = isZh
    ? "每天从 Reddit、Hacker News、V2EX 等 15+ 开发者社区采集真实用户痛点，AI 深度分析市场机会，为开发者、产品经理和创业者生成个性化机会报告。免费使用。"
    : "AI scans 15+ developer communities daily to find real pain points, analyze market opportunities, and deliver personalized opportunity reports for developers, PMs, and founders.";
  const url = "http://localhost:3000/";

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* SEO metadata — React 19 auto-hoists <title>, <meta>, <link> to <head> */}
      <title>{title}</title>
      <meta name="description" content={description} />
      <link rel="canonical" href={url} />

      {/* Open Graph */}
      <meta property="og:type" content="website" />
      <meta property="og:url" content={url} />
      <meta property="og:title" content={title} />
      <meta property="og:description" content={description} />
      <meta property="og:locale" content={isZh ? "zh_CN" : "en_US"} />

      {/* Twitter Card */}
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:title" content={title} />
      <meta name="twitter:description" content={description} />

      {/* JSON-LD structured data — renders in body, which is valid for structured data */}
      <script type="application/ld+json">
        {JSON.stringify({
          "@context": "https://schema.org",
          "@type": "SoftwareApplication",
          name: "OpportunityRadar",
          applicationCategory: "BusinessApplication",
          description: isZh
            ? "AI 驱动的创业机会发现平台，每天从 15+ 开发者社区采集痛点，智能分析市场机会"
            : "AI-powered opportunity discovery platform scanning 15+ developer communities for market opportunities",
          operatingSystem: "Web",
          offers: { "@type": "Offer", price: "0" },
        })}
      </script>

      <LandingNav />
      <HeroSection />
      <StatsBar />
      <ProblemSection />
      <EraSection />

      {/* Numbered feature sections */}
      <div id="features">
        <FeatureSection
          id="collect"
          number="01 — Collect"
          titleKey="landing.sections.collect.title"
          descKey="landing.sections.collect.desc"
          subFeatures={[
            { labelKey: "landing.sections.collect.sub1" },
            { labelKey: "landing.sections.collect.sub2" },
            { labelKey: "landing.sections.collect.sub3" },
          ]}
        >
          <CollectMockup />
        </FeatureSection>

        <FeatureSection
          id="analyze"
          number="02 — Analyze"
          titleKey="landing.sections.analyze.title"
          descKey="landing.sections.analyze.desc"
          subFeatures={[
            { labelKey: "landing.sections.analyze.sub1" },
            { labelKey: "landing.sections.analyze.sub2" },
            { labelKey: "landing.sections.analyze.sub3" },
          ]}
          reverse
        >
          <AnalyzeMockup />
        </FeatureSection>

        <FeatureSection
          id="personalize"
          number="03 — Personalize"
          titleKey="landing.sections.personalize.title"
          descKey="landing.sections.personalize.desc"
          subFeatures={[
            { labelKey: "landing.sections.personalize.sub1" },
            { labelKey: "landing.sections.personalize.sub2" },
            { labelKey: "landing.sections.personalize.sub3" },
          ]}
        >
          <PersonalizeMockup />
        </FeatureSection>

        <FeatureSection
          id="discover"
          number="04 — Discover"
          titleKey="landing.sections.discover.title"
          descKey="landing.sections.discover.desc"
          subFeatures={[
            { labelKey: "landing.sections.discover.sub1" },
            { labelKey: "landing.sections.discover.sub2" },
            { labelKey: "landing.sections.discover.sub3" },
          ]}
          reverse
        >
          <DiscoverMockup />
        </FeatureSection>
      </div>

      <CTASection />
      <FooterSection />
    </div>
  );
}
