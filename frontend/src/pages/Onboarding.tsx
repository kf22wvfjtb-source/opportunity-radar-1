import { useState } from "react"
import OnboardingWizard from "@/components/onboarding/OnboardingWizard"
import AnalysisAnimation from "@/components/onboarding/AnalysisAnimation"

interface OnboardingProps {
  onComplete: () => void
}

/**
 * Full-screen onboarding page that renders WITHOUT AppLayout.
 * Flow: OnboardingWizard → AnalysisAnimation → onComplete (parent re-renders)
 */
export default function Onboarding({ onComplete }: OnboardingProps) {
  const [showAnimation, setShowAnimation] = useState(false)
  const [userFacts, setUserFacts] = useState<string[]>([])

  if (showAnimation) {
    return (
      <AnalysisAnimation
        userFacts={userFacts}
        onComplete={onComplete}
      />
    )
  }

  return (
    <OnboardingWizard
      onComplete={(facts) => {
        setUserFacts(facts)
        setShowAnimation(true)
      }}
    />
  )
}
