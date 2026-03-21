import type { TourStep } from "./GuidedTour";

export const dailyReportSteps: TourStep[] = [
  {
    target: "daily-briefing-header",
    titleKey: "guidedTour.dailyReport.step1Title",
    contentKey: "guidedTour.dailyReport.step1Content",
    placement: "bottom",
  },
  {
    target: "daily-highlight-card",
    titleKey: "guidedTour.dailyReport.step2Title",
    contentKey: "guidedTour.dailyReport.step2Content",
    placement: "bottom",
  },
  {
    target: "daily-action-buttons",
    titleKey: "guidedTour.dailyReport.step3Title",
    contentKey: "guidedTour.dailyReport.step3Content",
    placement: "bottom",
  },
  {
    target: "daily-opportunity-list",
    titleKey: "guidedTour.dailyReport.step4Title",
    contentKey: "guidedTour.dailyReport.step4Content",
    placement: "top",
  },
  {
    target: "sidebar-nav-links",
    titleKey: "guidedTour.dailyReport.step5Title",
    contentKey: "guidedTour.dailyReport.step5Content",
    placement: "right",
  },
];

export const myOpportunitiesSteps: TourStep[] = [
  {
    target: "my-opps-list",
    titleKey: "guidedTour.myOpportunities.step1Title",
    contentKey: "guidedTour.myOpportunities.step1Content",
    placement: "bottom",
  },
  {
    target: "my-opps-first-card",
    titleKey: "guidedTour.myOpportunities.step2Title",
    contentKey: "guidedTour.myOpportunities.step2Content",
    placement: "bottom",
  },
];

export const exploreSteps: TourStep[] = [
  {
    target: "explore-search",
    titleKey: "guidedTour.explore.step1Title",
    contentKey: "guidedTour.explore.step1Content",
    placement: "bottom",
  },
  {
    target: "explore-results",
    titleKey: "guidedTour.explore.step2Title",
    contentKey: "guidedTour.explore.step2Content",
    placement: "top",
  },
];
