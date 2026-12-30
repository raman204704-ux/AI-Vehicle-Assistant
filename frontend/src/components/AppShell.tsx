import {
  Activity,
  Bell,
  Bot,
  CarFront,
  CircleHelp,
  Download,
  FileText,
  Gauge,
  LayoutDashboard,
  LogOut,
  Menu,
  ReceiptText,
  Settings,
  ShieldCheck,
  WifiOff,
  Wrench,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { api, type Vehicle } from "../api";
import { useAuth } from "../auth/authContextDef";
import { ErrorBanner, Modal } from "./Shared";
import { VehicleContext } from "./vehicleContext";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const navigation = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/vehicles", label: "My vehicles", icon: CarFront },
  { to: "/service-history", label: "Service history", icon: Wrench },
  { to: "/expenses", label: "Expenses", icon: ReceiptText },
  { to: "/assistant", label: "Maintenance AI", icon: Bot },
  { to: "/mechanic", label: "AI mechanic", icon: CircleHelp },
  { to: "/reminders", label: "Reminders", icon: Bell },
  { to: "/documents", label: "Documents", icon: FileText },
];

const routeTitles: Record<string, string> = {
  "/": "Overview",
  "/vehicles": "My vehicles",
  "/service-history": "Service history",
  "/expenses": "Expense insights",
  "/assistant": "Maintenance AI",
  "/mechanic": "AI mechanic",
  "/reminders": "Reminders & alerts",
  "/documents": "Documents",
  "/admin": "Admin console",
};

export function AppShell() {
  const { user, signOut, deleteAccount } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [activeVehicleId, updateActiveVehicleId] = useState<number | null>(
    () => {
      const saved = Number(window.localStorage.getItem("motorly_vehicle_id"));
      return Number.isFinite(saved) && saved > 0 ? saved : null;
    },
  );
  const [loadingVehicles, setLoadingVehicles] = useState(true);
  const [shellError, setShellError] = useState("");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [deleteEmail, setDeleteEmail] = useState("");
  const [deletePassword, setDeletePassword] = useState("");
  const [deleteError, setDeleteError] = useState("");
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [showDeleteForm, setShowDeleteForm] = useState(false);
  const [isOffline, setIsOffline] = useState(() => !navigator.onLine);
  const [unreadCount, setUnreadCount] = useState(0);
  const [installPrompt, setInstallPrompt] =
    useState<BeforeInstallPromptEvent | null>(null);

  useEffect(() => {
    function handleInstallPrompt(event: Event) {
      event.preventDefault();
      setInstallPrompt(event as BeforeInstallPromptEvent);
    }
    window.addEventListener("beforeinstallprompt", handleInstallPrompt);
    return () =>
      window.removeEventListener("beforeinstallprompt", handleInstallPrompt);
  }, []);

  const reloadVehicles = useCallback(async () => {
    setLoadingVehicles(true);
    try {
      const result = await api<Vehicle[]>("/vehicles");
      setVehicles(Array.isArray(result) ? result : []);
      setShellError("");
    } catch (reason) {
      const message =
        reason instanceof Error ? reason.message : "Could not load vehicles";
      setShellError(message);
      throw reason;
    } finally {
      setLoadingVehicles(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void api<Vehicle[]>("/vehicles")
      .then((result) => {
        if (cancelled) return;
        setVehicles(Array.isArray(result) ? result : []);
        setShellError("");
      })
      .catch((reason: unknown) => {
        if (cancelled) return;
        setShellError(
          reason instanceof Error ? reason.message : "Could not load vehicles",
        );
      })
      .finally(() => {
        if (!cancelled) setLoadingVehicles(false);
      });
    return () => {
      cancelled = true;
    };
  }, [user?.id]);

  const setActiveVehicleId = useCallback((id: number) => {
    updateActiveVehicleId(id);
    window.localStorage.setItem("motorly_vehicle_id", String(id));
  }, []);

  const activeVehicle =
    vehicles.find((vehicle) => vehicle.id === activeVehicleId) ??
    vehicles[0] ??
    null;
  const effectiveActiveVehicleId = activeVehicle?.id ?? null;

  const reloadUnread = useCallback(async () => {
    try {
      const notifications = await api<{ id: number }[]>(
        "/reminders/notifications?unread_only=true&limit=100",
      );
      setUnreadCount(notifications.length);
    } catch (reason) {
      if (reason instanceof Error) setShellError(reason.message);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void api<{ id: number }[]>(
      "/reminders/notifications?unread_only=true&limit=100",
    )
      .then((notifications) => {
        if (!cancelled) setUnreadCount(notifications.length);
      })
      .catch((reason: unknown) => {
        if (!cancelled && reason instanceof Error) setShellError(reason.message);
      });
    const onUpdated = () => {
      void reloadUnread();
    };
    window.addEventListener("motorly:notifications-updated", onUpdated);
    return () => {
      cancelled = true;
      window.removeEventListener("motorly:notifications-updated", onUpdated);
    };
  }, [reloadUnread, location.pathname]);

  useEffect(() => {
    const goOffline = () => setIsOffline(true);
    const goOnline = () => setIsOffline(false);
    window.addEventListener("offline", goOffline);
    window.addEventListener("online", goOnline);
    return () => {
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("online", goOnline);
    };
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setMobileOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  const vehicleContext = useMemo(
    () => ({
      vehicles,
      activeVehicle,
      activeVehicleId: effectiveActiveVehicleId,
      setActiveVehicleId,
      reloadVehicles,
      loadingVehicles,
    }),
    [
      vehicles,
      activeVehicle,
      effectiveActiveVehicleId,
      setActiveVehicleId,
      reloadVehicles,
      loadingVehicles,
    ],
  );

  const currentTitle =
    routeTitles[location.pathname] ??
    (location.pathname.startsWith("/service-history")
      ? "Service history"
      : "Vehicle care");

  return (
    <VehicleContext.Provider value={vehicleContext}>
      <div className="app-shell">
        {mobileOpen && (
          <button
            className="mobile-backdrop"
            aria-label="Close navigation"
            onClick={() => setMobileOpen(false)}
          />
        )}
        <aside className={`sidebar ${mobileOpen ? "open" : ""}`}>
          <div className="brand-lockup">
            <span className="brand-mark">
              <Gauge size={21} strokeWidth={2.2} />
            </span>
            <span>
              <strong>motorly</strong>
              <small>VEHICLE CARE</small>
            </span>
            <button
              className="icon-button sidebar-close"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
            >
              <X size={18} />
            </button>
          </div>

          <div className="sidebar-section-label">WORKSPACE</div>
          {activeVehicle && (
            <NavLink
              to="/vehicles"
              className="sidebar-vehicle-card"
              onClick={() => setMobileOpen(false)}
            >
              <span className="sidebar-vehicle-icon">
                <CarFront size={16} />
              </span>
              <span className="sidebar-vehicle-copy">
                <strong>{activeVehicle.vehicle_name}</strong>
                <small>
                  {activeVehicle.registration_number} ·{" "}
                  {activeVehicle.current_odometer.toLocaleString()} km
                </small>
              </span>
            </NavLink>
          )}
          <nav className="sidebar-nav" aria-label="Main navigation">
            {navigation.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `nav-link ${isActive ? "active" : ""}`
                }
                onClick={() => setMobileOpen(false)}
              >
                <Icon size={18} strokeWidth={1.9} />
                <span>{label}</span>
                {label === "Reminders" && unreadCount > 0 && (
                  <span className="nav-count">
                    {unreadCount > 9 ? "9+" : unreadCount}
                  </span>
                )}
              </NavLink>
            ))}
            {user?.is_admin && (
              <NavLink
                to="/admin"
                className={({ isActive }) =>
                  `nav-link ${isActive ? "active" : ""}`
                }
                onClick={() => setMobileOpen(false)}
              >
                <ShieldCheck size={18} strokeWidth={1.9} />
                <span>Admin</span>
              </NavLink>
            )}
          </nav>

          <div className="sidebar-bottom">
            {installPrompt && (
              <button
                type="button"
                className="install-app-button"
                onClick={() => {
                  void installPrompt.prompt().then(() => {
                    setInstallPrompt(null);
                  });
                }}
              >
                <Download size={16} />
                <span>Install Motorly app</span>
              </button>
            )}
            <div className="sidebar-help">
              <div className="help-mark">
                <Activity size={17} />
              </div>
              <div>
                <strong>Care, in one place</strong>
                <span>Keep every mile in mind.</span>
              </div>
            </div>
            <button
              className="profile-button"
              onClick={() => {
                setDeleteError("");
                setShowDeleteForm(false);
                setDeleteEmail("");
                setDeletePassword("");
                setAccountOpen(true);
              }}
            >
              <span className="avatar">{user?.email.slice(0, 1).toUpperCase()}</span>
              <span className="profile-text">
                <strong>{user?.email.split("@")[0]}</strong>
                <small>{user?.email}</small>
              </span>
              <Settings size={16} />
            </button>
          </div>
        </aside>

        <div className="main-shell">
          <header className="topbar">
            <button
              className="icon-button mobile-menu"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={21} />
            </button>
            <div className="topbar-title">
              <span className="breadcrumb">MOTORLY</span>
              <strong>{currentTitle}</strong>
            </div>
            <div className="topbar-actions">
              {activeVehicle && (
                <span className="topbar-vehicle-meta" title="Active vehicle odometer">
                  {activeVehicle.registration_number} ·{" "}
                  {activeVehicle.current_odometer.toLocaleString()} km
                </span>
              )}
              <label className="vehicle-switcher">
                <CarFront size={17} />
                <select
                  aria-label="Select active vehicle"
                  value={activeVehicleId ?? ""}
                  disabled={vehicles.length === 0 || loadingVehicles}
                  onChange={(event) =>
                    setActiveVehicleId(Number(event.target.value))
                  }
                >
                  {vehicles.length === 0 ? (
                    <option value="">Add a vehicle</option>
                  ) : (
                    vehicles.map((vehicle) => (
                      <option key={vehicle.id} value={vehicle.id}>
                        {vehicle.vehicle_name}
                      </option>
                    ))
                  )}
                </select>
              </label>
              <NavLink
                to="/reminders"
                className="icon-button notification-button"
                aria-label={`Notifications${unreadCount ? `, ${unreadCount} unread` : ""}`}
              >
                <Bell size={19} />
                {unreadCount > 0 && <span className="notification-dot" />}
              </NavLink>
            </div>
          </header>
          <main className="content-area">
            {isOffline && (
              <div className="offline-banner" role="status">
                <WifiOff size={15} />
                <span>
                  You&apos;re offline — showing last synced garage data. Editing and AI tools require an internet connection.
                </span>
              </div>
            )}
            {shellError && (
              <div className="shell-error">
                <span>{shellError}</span>
                <button
                  className="icon-button subtle"
                  aria-label="Dismiss error"
                  onClick={() => setShellError("")}
                >
                  <X size={16} />
                </button>
              </div>
            )}
            <Outlet />
          </main>
        </div>
      </div>

      {accountOpen && (
        <Modal
          title="Account"
          onClose={() => {
            setAccountOpen(false);
            setShowDeleteForm(false);
            setDeleteError("");
          }}
        >
          <div className="form-stack">
            <p className="confirm-copy">
              Signed in as <strong>{user?.email}</strong>
            </p>
            {deleteError && (
              <ErrorBanner
                message={deleteError}
                onDismiss={() => setDeleteError("")}
              />
            )}
            <div className="modal-actions">
              <button
                type="button"
                className="button secondary"
                onClick={() => setAccountOpen(false)}
              >
                Close
              </button>
              <button
                type="button"
                className="button primary"
                onClick={() => {
                  void signOut().then(() => {
                    setAccountOpen(false);
                    navigate("/login", { replace: true });
                  });
                }}
              >
                <LogOut size={15} /> Sign out
              </button>
            </div>

            <div className="account-danger-zone">
              {!showDeleteForm ? (
                <button
                  type="button"
                  className="button ghost danger-text"
                  onClick={() => setShowDeleteForm(true)}
                >
                  Delete account permanently
                </button>
              ) : (
                <form
                  className="form-stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    setDeleteError("");
                    setDeletingAccount(true);
                    void deleteAccount(deleteEmail, deletePassword)
                      .then(() => {
                        setAccountOpen(false);
                        navigate("/login", { replace: true });
                      })
                      .catch((reason: unknown) => {
                        setDeleteError(
                          reason instanceof Error
                            ? reason.message
                            : "Could not delete account",
                        );
                      })
                      .finally(() => {
                        setDeletingAccount(false);
                      });
                  }}
                >
                  <p className="confirm-copy">
                    Type <strong>{user?.email}</strong> to permanently delete your account, vehicles, documents, reminders, and history.
                  </p>
                  <label className="field" htmlFor="delete-confirm-email">
                    <span>Confirm email</span>
                    <input
                      id="delete-confirm-email"
                      name="confirm_email"
                      type="email"
                      required
                      value={deleteEmail}
                      onChange={(e) => setDeleteEmail(e.target.value)}
                      placeholder={user?.email ?? ""}
                    />
                  </label>
                  <label className="field" htmlFor="delete-confirm-password">
                    <span>Password (optional for Google accounts)</span>
                    <input
                      id="delete-confirm-password"
                      name="password"
                      type="password"
                      autoComplete="current-password"
                      value={deletePassword}
                      onChange={(e) => setDeletePassword(e.target.value)}
                      placeholder="Current password"
                    />
                  </label>
                  <div className="modal-actions">
                    <button
                      type="button"
                      className="button secondary"
                      onClick={() => setShowDeleteForm(false)}
                      disabled={deletingAccount}
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="button danger"
                      disabled={deletingAccount}
                    >
                      {deletingAccount ? "Deleting..." : "Confirm delete"}
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>
        </Modal>
      )}
    </VehicleContext.Provider>
  );
}
