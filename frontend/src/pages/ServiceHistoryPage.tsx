import {
  ArrowUpRight,
  FilePlus2,
  Pencil,
  Plus,
  Trash2,
  Wrench,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import {
  api,
  type ServiceRecord,
  type ServiceRecordInput,
} from "../api";
import { useVehicle } from "../components/vehicleContext";
import {
  CardListSkeleton,
  ConfirmModal,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  SearchFilterBar,
  StatusBadge,
} from "../components/Shared";
import { useToast } from "../components/toastContext";
import { formatAmount, formatDate } from "../utils/format";

const SERVICE_TYPE_PRESETS = [
  "1st Service",
  "2nd Service",
  "3rd Service",
  "4th Service",
  "5th Service",
] as const;

const CUSTOM_SERVICE_TYPE = "__custom__";

interface ServiceFormState {
  service_date: string;
  odometer_reading: string;
  service_type_choice: string;
  custom_service_type: string;
  description: string;
  workshop_name: string;
  total_cost: string;
}

function initialForm(odometer = 0): ServiceFormState {
  return {
    service_date: new Date().toISOString().slice(0, 10),
    odometer_reading: String(odometer),
    service_type_choice: SERVICE_TYPE_PRESETS[0],
    custom_service_type: "",
    description: "",
    workshop_name: "",
    total_cost: "0",
  };
}

function toInput(form: ServiceFormState): ServiceRecordInput {
  const serviceType =
    form.service_type_choice === CUSTOM_SERVICE_TYPE
      ? form.custom_service_type.trim()
      : form.service_type_choice;
  return {
    service_date: form.service_date,
    odometer_reading: Number(form.odometer_reading),
    service_type: serviceType,
    description: form.description.trim() || null,
    workshop_name: form.workshop_name.trim() || null,
    total_cost: Number(form.total_cost),
  };
}

export function ServiceHistoryPage() {
  const { activeVehicle } = useVehicle();
  const toast = useToast();
  const [records, setRecords] = useState<ServiceRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState<ServiceRecord | null>(null);
  const [deleting, setDeleting] = useState<ServiceRecord | null>(null);
  const [deletingBusy, setDeletingBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<ServiceFormState>(initialForm());
  const [searchQuery, setSearchQuery] = useState("");
  const [sourceFilter, setSourceFilter] = useState("all");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const filteredRecords = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return records.filter((record) => {
      if (sourceFilter !== "all" && record.source_type !== sourceFilter) {
        return false;
      }
      if (!q) return true;
      return (
        record.service_type.toLowerCase().includes(q) ||
        (record.workshop_name ?? "").toLowerCase().includes(q) ||
        (record.description ?? "").toLowerCase().includes(q)
      );
    });
  }, [records, searchQuery, sourceFilter]);

  async function loadRecords() {
    if (!activeVehicle) {
      setRecords([]);
      return;
    }
    setLoading(true);
    setError("");
    try {
      setRecords(
        await api<ServiceRecord[]>(
          `/vehicles/${activeVehicle.id}/service-records`,
        ),
      );
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not load service history",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadRecords();
    // Load once per selected vehicle; the callback uses the active vehicle id.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeVehicle?.id]);

  function openCreate() {
    setEditing(null);
    setForm(initialForm(activeVehicle?.current_odometer ?? 0));
    setError("");
    setFormOpen(true);
  }

  function openEdit(record: ServiceRecord) {
    setEditing(record);
    const isPreset = SERVICE_TYPE_PRESETS.includes(
      record.service_type as (typeof SERVICE_TYPE_PRESETS)[number],
    );
    setForm({
      service_date: record.service_date,
      odometer_reading: String(record.odometer_reading),
      service_type_choice: isPreset
        ? record.service_type
        : CUSTOM_SERVICE_TYPE,
      custom_service_type: isPreset ? "" : record.service_type,
      description: record.description ?? "",
      workshop_name: record.workshop_name ?? "",
      total_cost: String(record.total_cost),
    });
    setError("");
    setFormOpen(true);
  }

  async function saveRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!activeVehicle) return;
    setSaving(true);
    setError("");
    try {
      const body = toInput(form);
      if (editing) {
        await api<ServiceRecord>(`/service-records/${editing.id}`, {
          method: "PUT",
          body: JSON.stringify(body),
        });
        toast.success(`Updated ${body.service_type}.`);
      } else {
        await api<ServiceRecord>(
          `/vehicles/${activeVehicle.id}/service-records`,
          { method: "POST", body: JSON.stringify(body) },
        );
        toast.success(`Added ${body.service_type} to service history.`);
      }
      setFormOpen(false);
      await loadRecords();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not save service record",
      );
    } finally {
      setSaving(false);
    }
  }

  async function confirmDeleteRecord() {
    if (!deleting) return;
    setDeletingBusy(true);
    setError("");
    try {
      await api<void>(`/service-records/${deleting.id}`, { method: "DELETE" });
      toast.success(`Deleted ${deleting.service_type}.`);
      setDeleting(null);
      await loadRecords();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not delete service record",
      );
    } finally {
      setDeletingBusy(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow={activeVehicle?.vehicle_name ?? "SERVICE HISTORY"}
        title="A clear record of every visit."
        description="Keep maintenance dates, mileage, and costs together — whether you added the record or it came from an invoice."
        action={
          <button
            className="button primary"
            onClick={() => {
              if (formOpen) {
                setFormOpen(false);
                setEditing(null);
              } else {
                openCreate();
              }
            }}
            disabled={!activeVehicle}
          >
            {formOpen ? <X size={17} /> : <Plus size={17} />}{" "}
            {formOpen ? "Close form" : "Add service"}
          </button>
        }
      />
      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      {formOpen && (
        <Panel
          title={editing ? "Edit service record" : "Add a service record"}
          subtitle={
            activeVehicle
              ? `${activeVehicle.vehicle_name} · ${activeVehicle.registration_number} · ${activeVehicle.current_odometer.toLocaleString()} km`
              : undefined
          }
        >
          <form className="form-stack service-modal-form" onSubmit={saveRecord}>
            <div className="field">
              <span>Service type</span>
              <div className="service-preset-grid" role="radiogroup" aria-label="Service type">
                {SERVICE_TYPE_PRESETS.map((preset) => {
                  const selected = form.service_type_choice === preset;
                  return (
                    <button
                      key={preset}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      className={`preset-pill ${selected ? "selected" : ""}`}
                      onClick={() =>
                        setForm({ ...form, service_type_choice: preset })
                      }
                    >
                      {preset}
                    </button>
                  );
                })}
                <button
                  type="button"
                  role="radio"
                  aria-checked={form.service_type_choice === CUSTOM_SERVICE_TYPE}
                  className={`preset-pill ${
                    form.service_type_choice === CUSTOM_SERVICE_TYPE
                      ? "selected"
                      : ""
                  }`}
                  onClick={() =>
                    setForm({
                      ...form,
                      service_type_choice: CUSTOM_SERVICE_TYPE,
                    })
                  }
                >
                  Custom
                </button>
              </div>
            </div>
            {form.service_type_choice === CUSTOM_SERVICE_TYPE && (
              <label className="field">
                <span>Custom service type</span>
                <input
                  value={form.custom_service_type}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      custom_service_type: event.target.value,
                    })
                  }
                  placeholder="e.g. Engine oil & filter change"
                  required
                  minLength={2}
                  maxLength={100}
                />
              </label>
            )}
            <div className="form-grid two">
              <label className="field">
                <span>Service date</span>
                <input
                  type="date"
                  value={form.service_date}
                  onChange={(event) =>
                    setForm({ ...form, service_date: event.target.value })
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Odometer (km)</span>
                <input
                  type="number"
                  min="0.1"
                  step="0.1"
                  value={form.odometer_reading}
                  onChange={(event) =>
                    setForm({ ...form, odometer_reading: event.target.value })
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Total cost</span>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={form.total_cost}
                  onChange={(event) =>
                    setForm({ ...form, total_cost: event.target.value })
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Workshop</span>
                <input
                  value={form.workshop_name}
                  onChange={(event) =>
                    setForm({ ...form, workshop_name: event.target.value })
                  }
                  placeholder="Authorized Service Center (optional)"
                  maxLength={150}
                />
              </label>
            </div>
            <label className="field">
              <span>Description / Work done</span>
              <textarea
                rows={3}
                value={form.description}
                onChange={(event) =>
                  setForm({ ...form, description: event.target.value })
                }
                placeholder="Parts replaced, oil grade, inspection notes (optional)"
              />
            </label>
            <div className="modal-tip-box">
              Service costs greater than 0 are automatically synced with your
              vehicle&apos;s <strong>Expenses</strong> analytics.
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="button secondary"
                onClick={() => setFormOpen(false)}
              >
                <X size={16} /> Cancel
              </button>
              <button className="button primary" disabled={saving}>
                {saving ? "Saving..." : editing ? "Save changes" : "Save record"}
              </button>
            </div>
          </form>
        </Panel>
      )}

      <Panel
        title="Service timeline"
        subtitle={
          activeVehicle
            ? `${records.length} ${records.length === 1 ? "record" : "records"} for ${activeVehicle.vehicle_name}`
            : "Select or add a vehicle to get started"
        }
      >
        {loading ? (
          <CardListSkeleton rows={3} />
        ) : records.length ? (
          <>
            <SearchFilterBar
              query={searchQuery}
              onQueryChange={setSearchQuery}
              placeholder="Search service, workshop, or notes..."
              filterValue={sourceFilter}
              onFilterChange={setSourceFilter}
              filterLabel="Filter by source"
              filterOptions={[
                { value: "all", label: "All sources" },
                { value: "manual", label: "Manual" },
                { value: "document_extracted", label: "From invoice" },
              ]}
              resultCount={`${filteredRecords.length} of ${records.length}`}
            />
            {filteredRecords.length ? (
              <div className="table-scroll">
                <table className="data-table wide-table">
                  <thead>
                    <tr>
                      <th>Service</th>
                      <th>Date</th>
                      <th>Odometer</th>
                      <th>Workshop</th>
                      <th>Cost</th>
                      <th>Source</th>
                      <th aria-label="Actions" />
                    </tr>
                  </thead>
                  <tbody>
                    {filteredRecords.map((record) => (
                      <tr key={record.id}>
                        <td>
                          <strong>{record.service_type}</strong>
                          {record.description && <small>{record.description}</small>}
                        </td>
                        <td>{formatDate(record.service_date)}</td>
                        <td>{record.odometer_reading.toLocaleString()} km</td>
                        <td>{record.workshop_name || "—"}</td>
                        <td>{formatAmount(record.total_cost)}</td>
                        <td>
                          <StatusBadge status={record.source_type} />
                        </td>
                        <td>
                      <div className="table-actions">
                        <button
                          className="icon-button"
                          aria-label={`Edit ${record.service_type}`}
                          onClick={() => openEdit(record)}
                        >
                          <Pencil size={15} />
                        </button>
                        <button
                          className="icon-button danger-hover"
                          aria-label={`Delete ${record.service_type}`}
                          onClick={() => setDeleting(record)}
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
                title="No matching service records"
                description="Try clearing your search or source filter."
                action={
                  <button
                    className="button secondary"
                    onClick={() => {
                      setSearchQuery("");
                      setSourceFilter("all");
                    }}
                  >
                    Reset filters
                  </button>
                }
              />
            )}
          </>
        ) : (
          <EmptyState
            icon={Wrench}
            title="The first entry is the hardest"
            description="Add a service record to start a dependable maintenance timeline."
            action={
              activeVehicle ? (
                <button className="button secondary" onClick={openCreate}>
                  <FilePlus2 size={16} /> Add the first record
                </button>
              ) : (
                <a className="text-link" href="/vehicles">
                  Add a vehicle <ArrowUpRight size={15} />
                </a>
              )
            }
          />
        )}
      </Panel>

      {deleting && (
        <ConfirmModal
          title={`Delete ${deleting.service_type}?`}
          message="This will remove this service record and any linked service expense."
          confirmLabel="Delete record"
          busy={deletingBusy}
          onConfirm={() => void confirmDeleteRecord()}
          onCancel={() => setDeleting(null)}
        />
      )}
    </div>
  );
}
