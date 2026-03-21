import { lazy, Suspense, useEffect, useState } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import RequireAuth from "./auth/RequireAuth";
import { ThemeProvider } from "./components/theme-provider";
import { TooltipProvider } from "@/components/ui/tooltip"
import { Toaster } from "@/components/ui/toaster";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { AppLayout } from "./components/app-layout";
import { Skeleton } from "@/components/ui/skeleton";
import { onboardingApi } from "./api/endpoints";

const Landing = lazy(() => import("./pages/Landing"));
const DailyReport = lazy(() => import("./pages/DailyReport"));
const Onboarding = lazy(() => import("./pages/Onboarding"));
const MyOpportunities = lazy(() => import("./pages/MyOpportunities"));
const OpportunityWorkspace = lazy(() => import("./pages/OpportunityWorkspace"));
const Explore = lazy(() => import("./pages/Explore"));
const Settings = lazy(() => import("./pages/Settings"));
const AdminSources = lazy(() => import("./pages/AdminSources"));
const AdminPipeline = lazy(() => import("./pages/AdminPipeline"));
const AdminPipelineDetail = lazy(() => import("./pages/AdminPipelineDetail"));
const AdminUsers = lazy(() => import("./pages/AdminUsers"));
const AdminInviteCodes = lazy(() => import("./pages/AdminInviteCodes"));
const AdminData = lazy(() => import("./pages/AdminData"));
const AdminDataTable = lazy(() => import("./pages/AdminDataTable"));
const Login = lazy(() => import("./pages/Login"));
const Register = lazy(() => import("./pages/Register"));
const AdminFeedback = lazy(() => import("./pages/AdminFeedback"));
const AdminArchitecture = lazy(() => import("./pages/AdminArchitecture"));

function PageSkeleton() {
  return (
    <div className="p-6 space-y-4">
      <Skeleton className="h-12 w-64 rounded-2xl" />
      <Skeleton className="h-8 w-48 rounded-xl" />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {[1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="h-28 rounded-2xl" />
        ))}
      </div>
    </div>
  );
}

/**
 * Smart home route: checks onboarding status and redirects to
 * full-screen onboarding if the user has no facts yet.
 */
function AuthenticatedHome() {
  const [onboardingDone, setOnboardingDone] = useState<boolean | null>(null);

  useEffect(() => {
    onboardingApi
      .status()
      .then((res) => {
        setOnboardingDone(res.data.completed || res.data.fact_count > 0);
      })
      .catch(() => {
        // If check fails, assume onboarding done to avoid blocking
        setOnboardingDone(true);
      });
  }, []);

  if (onboardingDone === null) {
    return <PageSkeleton />;
  }

  if (!onboardingDone) {
    return <Onboarding onComplete={() => setOnboardingDone(true)} />;
  }

  return (
    <AppLayout>
      <DailyReport />
    </AppLayout>
  );
}

function RequireAdmin({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  if (!user?.is_admin) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

function AppRoutes() {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <div className="text-muted-foreground">Loading...</div>
      </div>
    );
  }

  return (
    <Suspense fallback={<PageSkeleton />}>
      <Routes>
        <Route
          path="/login"
          element={isAuthenticated ? <Navigate to="/" replace /> : <Login />}
        />
        <Route
          path="/register"
          element={
            isAuthenticated ? <Navigate to="/" replace /> : <Register />
          }
        />
        <Route
          path="/"
          element={
            isAuthenticated ? (
              <RequireAuth>
                <AuthenticatedHome />
              </RequireAuth>
            ) : (
              <Landing />
            )
          }
        />
        <Route
          path="/my-opportunities"
          element={
            <RequireAuth>
              <AppLayout>
                <MyOpportunities />
              </AppLayout>
            </RequireAuth>
          }
        />
        <Route
          path="/my-opportunities/:id"
          element={
            <RequireAuth>
              <AppLayout>
                <OpportunityWorkspace />
              </AppLayout>
            </RequireAuth>
          }
        />
        <Route path="/tracking" element={<Navigate to="/my-opportunities" replace />} />
        <Route
          path="/explore"
          element={
            <RequireAuth>
              <AppLayout>
                <Explore />
              </AppLayout>
            </RequireAuth>
          }
        />
        <Route
          path="/settings"
          element={
            <RequireAuth>
              <AppLayout>
                <Settings />
              </AppLayout>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/sources"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminSources />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/pipeline"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminPipeline />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/pipeline/:runId"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminPipelineDetail />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/users"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminUsers />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/invite-codes"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminInviteCodes />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/data"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminData />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/data/:tableName"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminDataTable />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/feedback"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminFeedback />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        <Route
          path="/admin/architecture"
          element={
            <RequireAuth>
              <RequireAdmin>
                <AppLayout>
                  <AdminArchitecture />
                </AppLayout>
              </RequireAdmin>
            </RequireAuth>
          }
        />
        {/* Redirects for old URLs */}
        <Route path="/history" element={<Navigate to="/explore" replace />} />
        <Route path="/me" element={<Navigate to="/" replace />} />
        <Route path="/me/opportunities" element={<Navigate to="/my-opportunities" replace />} />
        <Route path="/me/reports" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <ThemeProvider attribute="class" defaultTheme="dark" enableSystem>
          <TooltipProvider>
            <AuthProvider>
              <AppRoutes />
            </AuthProvider>
            <Toaster />
          </TooltipProvider>
        </ThemeProvider>
      </BrowserRouter>
    </ErrorBoundary>
  );
}
