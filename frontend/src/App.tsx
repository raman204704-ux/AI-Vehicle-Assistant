import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";

import { AuthProvider } from "./auth/AuthContext";
import { useAuth } from "./auth/authContextDef";
import { AppShell } from "./components/AppShell";
import { LoadingState } from "./components/Shared";
import { ToastProvider } from "./components/Toast";

const AdminPage = lazy(() =>
  import("./pages/AdminPage").then(({ AdminPage }) => ({
    default: AdminPage,
  })),
);
const AssistantPage = lazy(() =>
  import("./pages/AssistantPage").then(({ AssistantPage }) => ({
    default: AssistantPage,
  })),
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then(({ DashboardPage }) => ({
    default: DashboardPage,
  })),
);
const DocumentsPage = lazy(() =>
  import("./pages/DocumentsPage").then(({ DocumentsPage }) => ({
    default: DocumentsPage,
  })),
);
const LandingPage = lazy(() =>
  import("./pages/LandingPage").then(({ LandingPage }) => ({
    default: LandingPage,
  })),
);
const ExpensesPage = lazy(() =>
  import("./pages/ExpensesPage").then(({ ExpensesPage }) => ({
    default: ExpensesPage,
  })),
);
const LoginPage = lazy(() =>
  import("./pages/LoginPage").then(({ LoginPage }) => ({ default: LoginPage })),
);
const ResetPasswordPage = lazy(() =>
  import("./pages/ResetPasswordPage").then(({ ResetPasswordPage }) => ({
    default: ResetPasswordPage,
  })),
);
const MechanicPage = lazy(() =>
  import("./pages/MechanicPage").then(({ MechanicPage }) => ({
    default: MechanicPage,
  })),
);
const RemindersPage = lazy(() =>
  import("./pages/RemindersPage").then(({ RemindersPage }) => ({
    default: RemindersPage,
  })),
);
const ServiceHistoryPage = lazy(() =>
  import("./pages/ServiceHistoryPage").then(({ ServiceHistoryPage }) => ({
    default: ServiceHistoryPage,
  })),
);
const VehiclesPage = lazy(() =>
  import("./pages/VehiclesPage").then(({ VehiclesPage }) => ({
    default: VehiclesPage,
  })),
);

function ProtectedRoute() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Preparing your workspace..." />;
  return user ? <Outlet /> : <Navigate to="/login" replace />;
}

function PublicRoute() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Preparing your workspace..." />;
  return user ? <Navigate to="/" replace /> : <LoginPage />;
}

function AdminRoute() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Preparing your workspace..." />;
  if (!user) return <Navigate to="/login" replace />;
  return user.is_admin ? <AdminPage /> : <Navigate to="/" replace />;
}

function HomeGate() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Preparing your workspace..." />;
  return user ? <AppShell /> : <LandingPage />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ToastProvider>
          <Suspense fallback={<LoadingState label="Loading your workspace..." />}>
            <Routes>
              <Route path="/login" element={<PublicRoute />} />
              <Route path="/register" element={<PublicRoute />} />
              <Route path="/forgot-password" element={<ResetPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
              <Route path="/" element={<HomeGate />}>
                <Route index element={<DashboardPage />} />
              </Route>
              <Route element={<ProtectedRoute />}>
                <Route element={<AppShell />}>
                  <Route path="/vehicles" element={<VehiclesPage />} />
                  <Route path="/service-history" element={<ServiceHistoryPage />} />
                  <Route path="/expenses" element={<ExpensesPage />} />
                  <Route path="/assistant" element={<AssistantPage />} />
                  <Route path="/mechanic" element={<MechanicPage />} />
                  <Route path="/reminders" element={<RemindersPage />} />
                  <Route path="/documents" element={<DocumentsPage />} />
                  <Route path="/admin" element={<AdminRoute />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
