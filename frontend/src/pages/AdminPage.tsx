import {
  Activity,
  AlertTriangle,
  BellRing,
  CarFront,
  Pencil,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Trash2,
  Users,
  Wrench,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import {
  api,
  type AdminActivityItem,
  type AdminDocumentIssue,
  type AdminStats,
  type AdminUserSummary,
  type MaintenanceRuleInput,
  type MaintenanceRuleRecord,
} from "../api";
import { useAuth } from "../auth/authContextDef";
import {
  ConfirmModal,
  DashboardSkeleton,
  EmptyState,
  ErrorBanner,
  Modal,
  PageHeader,
  Panel,
  SearchFilterBar,
  StatCard,
  StatusBadge,
} from "../components/Shared";
import { useToast } from "../components/toastContext";
import { formatDate, parseUtcDate } from "../utils/format";

type AdminTab = "overview" | "users" | "rules" | "documents";

interface RuleFormState {
  maintenance_type: string;
  service_type: string;
  manufacturer: string;
  model: string;
  fuel_type: string;
  model_year_min: string;
  model_year_max: string;
  interval_km: string;
  interval_months: string;
  source_title: string;
  source_url: string;
  verified_at: string;
  is_active: boolean;
}

function emptyRuleForm(): RuleFormState {
  return {
    maintenance_type: "",
    service_type: "",
    manufacturer: "",
    model: "",
    fuel_type: "",
    model_year_min: "",
    model_year_max: "",
    interval_km: "10000",
    interval_months: "12",
    source_title: "",
    source_url: "",
    verified_at: new Date().toISOString().slice(0, 10),
    is_active: true,
  };
}

function toRulePayload(form: RuleFormState): MaintenanceRuleInput {
  return {
    maintenance_type: form.maintenance_type.trim(),
    service_type: form.service_type.trim(),
    manufacturer: form.manufacturer.trim() || null,
    model: form.model.trim() || null,
    fuel_type: form.fuel_type.trim() || null,
    model_year_min: form.model_year_min ? Number(form.model_year_min) : null,
    model_year_max: form.model_year_max ? Number(form.model_year_max) : null,
    interval_km: form.interval_km ? Number(form.interval_km) : null,
    interval_months: form.interval_months ? Number(form.interval_months) : null,
    source_title: form.source_title.trim(),
    source_url: form.source_url.trim(),
    verified_at: form.verified_at,
    is_active: form.is_active,
  };
}

function isOnlineRecently(iso?: string | null): boolean {
  const ts = parseUtcDate(iso);
  if (!Number.isFinite(ts)) return false;
  const diffMs = Date.now() - ts;
  return diffMs >= 0 && diffMs <= 5 * 60 * 1000;
}

function formatRelativeTime(iso?: string | null): string {
  const ts = parseUtcDate(iso);
  if (!Number.isFinite(ts)) return "Never";
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return "Just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDays = Math.floor(diffHr / 24);
  if (diffDays < 7) return `${diffDays}d ago`;
  return formatDate(iso);
}

export function AdminPage() {
  const { user: currentUser } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<AdminTab>("overview");
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [users, setUsers] = useState<AdminUserSummary[]>([]);
  const [rules, setRules] = useState<MaintenanceRuleRecord[]>([]);
  const [docIssues, setDocIssues] = useState<AdminDocumentIssue[]>([]);
  const [activity, setActivity] = useState<AdminActivityItem[]>([]);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [dispatching, setDispatching] = useState(false);

  const [userSearch, setUserSearch] = useState("");
  const [userFilter, setUserFilter] = useState("all");
  const [ruleSearch, setRuleSearch] = useState("");
  const [ruleModalOpen, setRuleModalOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<MaintenanceRuleRecord | null>(
    null,
  );
  const [ruleForm, setRuleForm] = useState<RuleFormState>(emptyRuleForm());
  const [savingRule, setSavingRule] = useState(false);
  const [deletingRule, setDeletingRule] =
    useState<MaintenanceRuleRecord | null>(null);
  const [deletingBusy, setDeletingBusy] = useState(false);

  const loadAdminData = useCallback(async (silent = false) => {
    if (silent) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError("");
    try {
      const [nextStats, nextUsers, nextRules, nextIssues, nextActivity] =
        await Promise.all([
          api<AdminStats>("/admin/stats"),
          api<AdminUserSummary[]>("/admin/users"),
          api<MaintenanceRuleRecord[]>("/admin/maintenance-rules"),
          api<AdminDocumentIssue[]>("/admin/documents/issues"),
          api<AdminActivityItem[]>("/admin/activity?limit=25"),
        ]);
      setStats(nextStats);
      setUsers(nextUsers);
      setRules(nextRules);
      setDocIssues(nextIssues);
      setActivity(nextActivity);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not load admin data",
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void Promise.all([
      api<AdminStats>("/admin/stats"),
      api<AdminUserSummary[]>("/admin/users"),
      api<MaintenanceRuleRecord[]>("/admin/maintenance-rules"),
      api<AdminDocumentIssue[]>("/admin/documents/issues"),
      api<AdminActivityItem[]>("/admin/activity?limit=25"),
    ])
      .then(([nextStats, nextUsers, nextRules, nextIssues, nextActivity]) => {
        if (cancelled) return;
        setStats(nextStats);
        setUsers(nextUsers);
        setRules(nextRules);
        setDocIssues(nextIssues);
        setActivity(nextActivity);
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(
            reason instanceof Error ? reason.message : "Could not load admin data",
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
          setRefreshing(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = window.setInterval(() => {
      void loadAdminData(true);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [autoRefresh, loadAdminData]);

  const filteredUsers = useMemo(() => {
    const q = userSearch.trim().toLowerCase();
    return users.filter((item) => {
      if (userFilter === "active" && !item.is_active) return false;
      if (userFilter === "inactive" && item.is_active) return false;
      if (userFilter === "admins" && !item.is_admin) return false;
      if (!q) return true;
      return (
        item.email.toLowerCase().includes(q) ||
        (item.phone_number ?? "").toLowerCase().includes(q)
      );
    });
  }, [users, userSearch, userFilter]);

  const filteredRules = useMemo(() => {
    const q = ruleSearch.trim().toLowerCase();
    if (!q) return rules;
    return rules.filter(
      (rule) =>
        rule.maintenance_type.toLowerCase().includes(q) ||
        rule.service_type.toLowerCase().includes(q) ||
        (rule.manufacturer ?? "").toLowerCase().includes(q) ||
        (rule.model ?? "").toLowerCase().includes(q),
    );
  }, [rules, ruleSearch]);

  async function toggleUserField(
    target: AdminUserSummary,
    field: "is_active" | "is_admin",
  ) {
    setError("");
    try {
      const updated = await api<AdminUserSummary>(`/admin/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify({ [field]: !target[field] }),
      });
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      toast.success(
        field === "is_active"
          ? `${updated.email} ${updated.is_active ? "activated" : "deactivated"}.`
          : `${updated.email} ${updated.is_admin ? "granted admin" : "removed from admin"}.`,
      );
    } catch (reason) {
      const msg =
        reason instanceof Error ? reason.message : "Could not update user";
      setError(msg);
      toast.error(msg);
    }
  }

  async function runAlertsNow() {
    setDispatching(true);
    setError("");
    try {
      const res = await api<{
        notifications_created: number;
        document_alerts: number;
        emails_sent: number;
        whatsapps_sent: number;
      }>("/admin/alerts/dispatch", { method: "POST" });
      toast.success(
        `Alerts dispatched: ${res.emails_sent} email(s), ${res.whatsapps_sent} WhatsApp(s).`,
      );
      await loadAdminData();
    } catch (reason) {
      const msg =
        reason instanceof Error ? reason.message : "Could not dispatch alerts";
      setError(msg);
      toast.error(msg);
    } finally {
      setDispatching(false);
    }
  }

  function openNewRule() {
    setEditingRule(null);
    setRuleForm(emptyRuleForm());
    setRuleModalOpen(true);
  }

  function openEditRule(rule: MaintenanceRuleRecord) {
    setEditingRule(rule);
    setRuleForm({
      maintenance_type: rule.maintenance_type,
      service_type: rule.service_type,
      manufacturer: rule.manufacturer ?? "",
      model: rule.model ?? "",
      fuel_type: rule.fuel_type ?? "",
      model_year_min: rule.model_year_min ? String(rule.model_year_min) : "",
      model_year_max: rule.model_year_max ? String(rule.model_year_max) : "",
      interval_km: rule.interval_km ? String(rule.interval_km) : "",
      interval_months: rule.interval_months ? String(rule.interval_months) : "",
      source_title: rule.source_title,
      source_url: rule.source_url,
      verified_at: rule.verified_at.slice(0, 10),
      is_active: rule.is_active,
    });
    setRuleModalOpen(true);
  }

  async function saveRule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSavingRule(true);
    setError("");
    try {
      const payload = toRulePayload(ruleForm);
      if (editingRule) {
        await api<MaintenanceRuleRecord>(
          `/admin/maintenance-rules/${editingRule.id}`,
          { method: "PUT", body: JSON.stringify(payload) },
        );
        toast.success(`Updated rule "${payload.maintenance_type}".`);
      } else {
        await api<MaintenanceRuleRecord>("/admin/maintenance-rules", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        toast.success(`Created rule "${payload.maintenance_type}".`);
      }
      setRuleModalOpen(false);
      await loadAdminData();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not save rule",
      );
    } finally {
      setSavingRule(false);
    }
  }

  async function confirmDeleteRule() {
    if (!deletingRule) return;
    setDeletingBusy(true);
    setError("");
    try {
      await api<void>(`/admin/maintenance-rules/${deletingRule.id}`, {
        method: "DELETE",
      });
      toast.success(`Deleted rule "${deletingRule.maintenance_type}".`);
      setDeletingRule(null);
      await loadAdminData();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not delete rule",
      );
    } finally {
      setDeletingBusy(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="ADMINISTRATION"
        title="System control & rules."
        description="Monitor users, verified maintenance schedules, document OCR issues, and automated alerts."
        action={
          <button
            className="button primary"
            onClick={() => void runAlertsNow()}
            disabled={dispatching}
          >
            <Send size={16} />
            {dispatching ? "Dispatching..." : "Run alerts now"}
          </button>
        }
      />

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      <div className="quick-actions-bar" role="tablist" aria-label="Admin sections">
        {(
          [
            ["overview", "Overview"],
            ["users", `Users (${users.length})`],
            ["rules", `Maintenance rules (${rules.length})`],
            ["documents", `OCR issues (${docIssues.length})`],
          ] as [AdminTab, string][]
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`preset-pill ${tab === id ? "selected" : ""}`}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <DashboardSkeleton />
      ) : (
        <>
          {tab === "overview" && stats && (
            <>
              <section className="stat-grid">
                <StatCard
                  label="Online now (5m)"
                  value={String(stats.online_now)}
                  detail={`${stats.active_today} active in last 24h`}
                  icon={Activity}
                  tone="green"
                />
                <StatCard
                  label="Registered users"
                  value={String(stats.total_users)}
                  detail={`${stats.active_users} active · ${stats.admin_users} admin`}
                  icon={Users}
                  tone="blue"
                />
                <StatCard
                  label="Tracked vehicles"
                  value={String(stats.total_vehicles)}
                  detail={`${stats.total_service_records} service records · ${stats.diagnostic_sessions} AI chats`}
                  icon={CarFront}
                  tone="orange"
                />
                <StatCard
                  label="Reminders & OCR"
                  value={String(stats.active_reminders)}
                  detail={`${stats.unread_notifications} unread · ${stats.failed_documents} OCR issues`}
                  icon={BellRing}
                  tone="purple"
                />
              </section>

              <section className="dashboard-grid">
                <Panel
                  title="Live user activity"
                  subtitle="Recent actions across your workspace"
                  action={
                    <div className="live-feed-controls">
                      <button
                        type="button"
                        className={`preset-pill ${autoRefresh ? "selected" : ""}`}
                        onClick={() => setAutoRefresh((prev) => !prev)}
                      >
                        {autoRefresh ? "Live (15s)" : "Paused"}
                      </button>
                      <button
                        type="button"
                        className="icon-button"
                        aria-label="Refresh activity"
                        onClick={() => void loadAdminData(true)}
                      >
                        <RefreshCw
                          size={15}
                          className={refreshing ? "spin-icon" : ""}
                        />
                      </button>
                    </div>
                  }
                >
                  {activity.length ? (
                    <div className="activity-feed">
                      {activity.map((item) => (
                        <div className="activity-row" key={item.id}>
                          <StatusBadge status={item.event_type} />
                          <div className="activity-copy">
                            <strong>{item.user_email}</strong>
                            <small>{item.summary}</small>
                          </div>
                          <span className="activity-time">
                            {formatRelativeTime(item.timestamp)}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <EmptyState
                      icon={Activity}
                      title="No recent activity yet"
                      description="User actions will appear here as people use Motorly."
                    />
                  )}
                </Panel>

                <Panel
                  title="Integration health"
                  subtitle="Live backend service and provider configuration status"
                >
                  <div className="admin-integration-grid">
                    {Object.entries(stats.integrations).map(([key, enabled]) => (
                      <div className="admin-integration-item" key={key}>
                        <span>{key.replaceAll("_", " ")}</span>
                        <StatusBadge
                          status={enabled ? "configured" : "missing"}
                        />
                      </div>
                    ))}
                  </div>
                </Panel>
              </section>
            </>
          )}

          {tab === "users" && (
            <Panel
              title="Registered accounts"
              subtitle="Manage user activation and admin permissions"
            >
              <SearchFilterBar
                query={userSearch}
                onQueryChange={setUserSearch}
                placeholder="Search by email or phone..."
                filterValue={userFilter}
                onFilterChange={setUserFilter}
                filterLabel="Filter users"
                filterOptions={[
                  { value: "all", label: "All accounts" },
                  { value: "active", label: "Active only" },
                  { value: "inactive", label: "Inactive only" },
                  { value: "admins", label: "Admins only" },
                ]}
                resultCount={`${filteredUsers.length} of ${users.length}`}
              />
              {filteredUsers.length ? (
                <div className="table-scroll">
                  <table className="data-table wide-table">
                    <thead>
                      <tr>
                        <th>User</th>
                        <th>Vehicles</th>
                        <th>Docs</th>
                        <th>Status</th>
                        <th>Role</th>
                        <th>Last active</th>
                        <th>Joined</th>
                        <th aria-label="Actions" />
                      </tr>
                    </thead>
                    <tbody>
                      {filteredUsers.map((item) => {
                        const isSelf = item.id === currentUser?.id;
                        const online = isOnlineRecently(item.last_active_at);
                        return (
                          <tr key={item.id}>
                            <td>
                              <strong>{item.email}</strong>
                              {item.phone_number && (
                                <small>{item.phone_number}</small>
                              )}
                            </td>
                            <td>{item.vehicle_count}</td>
                            <td>{item.document_count}</td>
                            <td>
                              <StatusBadge
                                status={item.is_active ? "active" : "cancelled"}
                              />
                            </td>
                            <td>
                              <StatusBadge
                                status={item.is_admin ? "admin" : "member"}
                              />
                            </td>
                            <td>
                              <span className="last-active-cell">
                                {online && (
                                  <span
                                    className="online-dot"
                                    title="Online now"
                                  />
                                )}
                                {formatRelativeTime(item.last_active_at)}
                              </span>
                            </td>
                            <td>{formatDate(item.created_at)}</td>
                            <td>
                              <div className="table-actions">
                                <button
                                  type="button"
                                  className="button secondary"
                                  disabled={isSelf}
                                  onClick={() =>
                                    void toggleUserField(item, "is_active")
                                  }
                                >
                                  {item.is_active ? "Deactivate" : "Activate"}
                                </button>
                                <button
                                  type="button"
                                  className="button secondary"
                                  disabled={isSelf}
                                  onClick={() =>
                                    void toggleUserField(item, "is_admin")
                                  }
                                >
                                  <ShieldCheck size={14} />
                                  {item.is_admin ? "Revoke" : "Make admin"}
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  icon={Users}
                  title="No matching users"
                  description="Try clearing your search or status filter."
                />
              )}
            </Panel>
          )}

          {tab === "rules" && (
            <Panel
              title="Verified maintenance rules"
              subtitle="Manufacturer intervals used for Maintenance Outlook predictions"
              action={
                <button className="button primary" onClick={openNewRule}>
                  <Plus size={16} /> Add rule
                </button>
              }
            >
              <SearchFilterBar
                query={ruleSearch}
                onQueryChange={setRuleSearch}
                placeholder="Search type, manufacturer, or model..."
                resultCount={`${filteredRules.length} of ${rules.length}`}
              />
              {filteredRules.length ? (
                <div className="table-scroll">
                  <table className="data-table wide-table">
                    <thead>
                      <tr>
                        <th>Maintenance</th>
                        <th>Vehicle scope</th>
                        <th>Interval</th>
                        <th>Status</th>
                        <th aria-label="Actions" />
                      </tr>
                    </thead>
                    <tbody>
                      {filteredRules.map((rule) => (
                        <tr key={rule.id}>
                          <td>
                            <strong>{rule.maintenance_type}</strong>
                            <small>{rule.service_type}</small>
                          </td>
                          <td>
                            {[rule.manufacturer, rule.model, rule.fuel_type]
                              .filter(Boolean)
                              .join(" · ") || "All vehicles"}
                          </td>
                          <td>
                            {[
                              rule.interval_km
                                ? `${rule.interval_km.toLocaleString()} km`
                                : null,
                              rule.interval_months
                                ? `${rule.interval_months} mo`
                                : null,
                            ]
                              .filter(Boolean)
                              .join(" / ")}
                          </td>
                          <td>
                            <StatusBadge
                              status={rule.is_active ? "active" : "cancelled"}
                            />
                          </td>
                          <td>
                            <div className="table-actions">
                              <button
                                className="icon-button"
                                aria-label={`Edit ${rule.maintenance_type}`}
                                onClick={() => openEditRule(rule)}
                              >
                                <Pencil size={15} />
                              </button>
                              <button
                                className="icon-button danger-hover"
                                aria-label={`Delete ${rule.maintenance_type}`}
                                onClick={() => setDeletingRule(rule)}
                              >
                                <Trash2 size={15} />
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  icon={Wrench}
                  title="No maintenance rules found"
                  description="Add a verified schedule rule to power predictions."
                  action={
                    <button className="button primary" onClick={openNewRule}>
                      <Plus size={16} /> Add first rule
                    </button>
                  }
                />
              )}
            </Panel>
          )}

          {tab === "documents" && (
            <Panel
              title="Documents needing attention"
              subtitle="Uploads in failed or manual_review status"
            >
              {docIssues.length ? (
                <div className="table-scroll">
                  <table className="data-table wide-table">
                    <thead>
                      <tr>
                        <th>File</th>
                        <th>Vehicle</th>
                        <th>Owner</th>
                        <th>Type</th>
                        <th>Status</th>
                        <th>Uploaded</th>
                      </tr>
                    </thead>
                    <tbody>
                      {docIssues.map((doc) => (
                        <tr key={doc.id}>
                          <td>
                            <strong>{doc.file_name}</strong>
                          </td>
                          <td>{doc.vehicle_name}</td>
                          <td>{doc.user_email}</td>
                          <td>{doc.document_type || "Uncategorized"}</td>
                          <td>
                            <StatusBadge status={doc.processing_status} />
                          </td>
                          <td>{formatDate(doc.uploaded_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  icon={AlertTriangle}
                  title="No failed documents"
                  description="All uploaded documents are processing cleanly."
                />
              )}
            </Panel>
          )}
        </>
      )}

      {ruleModalOpen && (
        <Modal
          title={editingRule ? "Edit maintenance rule" : "Add maintenance rule"}
          onClose={() => setRuleModalOpen(false)}
        >
          <form className="form-stack" onSubmit={(e) => void saveRule(e)}>
            <div className="form-grid two">
              <label className="field">
                <span>Maintenance type</span>
                <input
                  required
                  value={ruleForm.maintenance_type}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, maintenance_type: e.target.value })
                  }
                  placeholder="e.g. Engine Oil Change"
                />
              </label>
              <label className="field">
                <span>Service type</span>
                <input
                  required
                  value={ruleForm.service_type}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, service_type: e.target.value })
                  }
                  placeholder="e.g. Periodic Service"
                />
              </label>
              <label className="field">
                <span>Manufacturer (optional)</span>
                <input
                  value={ruleForm.manufacturer}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, manufacturer: e.target.value })
                  }
                  placeholder="e.g. Honda"
                />
              </label>
              <label className="field">
                <span>Model (optional)</span>
                <input
                  value={ruleForm.model}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, model: e.target.value })
                  }
                  placeholder="e.g. City"
                />
              </label>
              <label className="field">
                <span>Interval (km)</span>
                <input
                  type="number"
                  min="1"
                  value={ruleForm.interval_km}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, interval_km: e.target.value })
                  }
                />
              </label>
              <label className="field">
                <span>Interval (months)</span>
                <input
                  type="number"
                  min="1"
                  value={ruleForm.interval_months}
                  onChange={(e) =>
                    setRuleForm({
                      ...ruleForm,
                      interval_months: e.target.value,
                    })
                  }
                />
              </label>
              <label className="field">
                <span>Source title</span>
                <input
                  required
                  value={ruleForm.source_title}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, source_title: e.target.value })
                  }
                  placeholder="Honda Owner Manual"
                />
              </label>
              <label className="field">
                <span>Source URL</span>
                <input
                  required
                  value={ruleForm.source_url}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, source_url: e.target.value })
                  }
                  placeholder="https://..."
                />
              </label>
              <label className="field">
                <span>Verified date</span>
                <input
                  type="date"
                  required
                  value={ruleForm.verified_at}
                  onChange={(e) =>
                    setRuleForm({ ...ruleForm, verified_at: e.target.value })
                  }
                />
              </label>
              <label className="field">
                <span>Status</span>
                <select
                  value={ruleForm.is_active ? "active" : "inactive"}
                  onChange={(e) =>
                    setRuleForm({
                      ...ruleForm,
                      is_active: e.target.value === "active",
                    })
                  }
                >
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
              </label>
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="button secondary"
                onClick={() => setRuleModalOpen(false)}
              >
                <X size={16} /> Cancel
              </button>
              <button className="button primary" disabled={savingRule}>
                {savingRule ? "Saving..." : "Save rule"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {deletingRule && (
        <ConfirmModal
          title={`Delete "${deletingRule.maintenance_type}"?`}
          message="This verified maintenance rule will be removed from future predictions."
          confirmLabel="Delete rule"
          busy={deletingBusy}
          onConfirm={() => void confirmDeleteRule()}
          onCancel={() => setDeletingRule(null)}
        />
      )}
    </div>
  );
}
