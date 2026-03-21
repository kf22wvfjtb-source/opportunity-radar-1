import { useState, useCallback } from "react";

const STORAGE_PREFIX = "tour_completed_";

export function useTourState(tourId: string) {
  const [isActive, setIsActive] = useState(() => {
    return !localStorage.getItem(STORAGE_PREFIX + tourId);
  });
  const [currentStep, setCurrentStep] = useState(0);

  const complete = useCallback(() => {
    localStorage.setItem(STORAGE_PREFIX + tourId, "true");
    setIsActive(false);
  }, [tourId]);

  const goTo = useCallback((step: number) => {
    setCurrentStep(step);
  }, []);

  const skip = useCallback(() => {
    complete();
  }, [complete]);

  const reset = useCallback(() => {
    localStorage.removeItem(STORAGE_PREFIX + tourId);
    setCurrentStep(0);
    setIsActive(true);
  }, [tourId]);

  return { isActive, currentStep, goTo, skip, complete, reset };
}

export function resetAllTours() {
  const keys = Object.keys(localStorage).filter((k) =>
    k.startsWith(STORAGE_PREFIX),
  );
  keys.forEach((k) => localStorage.removeItem(k));
}
