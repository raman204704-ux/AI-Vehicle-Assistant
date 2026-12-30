import {
  ArrowUpRight,
  Check,
  CirclePlus,
  Gauge,
  Pencil,
  Trash2,
  X,
} from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";

import { api, type Vehicle, type VehicleInput } from "../api";
import { useVehicle } from "../components/vehicleContext";
import {
  ConfirmModal,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  SearchFilterBar,
  StatusBadge,
} from "../components/Shared";
import { useToast } from "../components/toastContext";
import { decodeIndianPlate } from "../utils/rtoDecoder";

const FUEL_TYPE_OPTIONS = [
  "Petrol",
  "Diesel",
  "Electric",
  "Hybrid",
  "CNG",
  "Other",
] as const;

interface VehicleFormState {
  vehicle_name: string;
  manufacturer: string;
  model: string;
  year: string;
  fuel_type: string;
  registration_number: string;
  current_odometer: string;
}

const emptyForm: VehicleFormState = {
  vehicle_name: "",
  manufacturer: "",
  model: "",
  year: String(new Date().getFullYear()),
  fuel_type: "Petrol",
  registration_number: "",
  current_odometer: "0",
};

function toVehicleInput(form: VehicleFormState): VehicleInput {
  return {
    vehicle_name: form.vehicle_name.trim(),
    manufacturer: form.manufacturer.trim(),
    model: form.model.trim(),
    year: Number(form.year),
    fuel_type: form.fuel_type.trim(),
    registration_number: form.registration_number.trim(),
    current_odometer: Number(form.current_odometer),
  };
}

export function VehiclesPage() {
  const {
    vehicles,
    activeVehicleId,
    setActiveVehicleId,
    reloadVehicles,
  } = useVehicle();
  const toast = useToast();
  const [editing, setEditing] = useState<Vehicle | null>(null);
  const [deleting, setDeleting] = useState<Vehicle | null>(null);
  const [deletingBusy, setDeletingBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<VehicleFormState>(emptyForm);
  const [searchQuery, setSearchQuery] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const filteredVehicles = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return vehicles;
    return vehicles.filter(
      (vehicle) =>
        vehicle.vehicle_name.toLowerCase().includes(q) ||
        vehicle.manufacturer.toLowerCase().includes(q) ||
        vehicle.model.toLowerCase().includes(q) ||
        vehicle.registration_number.toLowerCase().includes(q),
    );
  }, [vehicles, searchQuery]);

  const decodedPlate = useMemo(
    () => decodeIndianPlate(form.registration_number),
    [form.registration_number],
  );

  function openCreate() {
    setEditing(null);
    setForm(emptyForm);
    setError("");
    setFormOpen(true);
  }

  function openEdit(vehicle: Vehicle) {
    setEditing(vehicle);
    setForm({
      vehicle_name: vehicle.vehicle_name,
      manufacturer: vehicle.manufacturer,
      model: vehicle.model,
      year: String(vehicle.year),
      fuel_type: vehicle.fuel_type,
      registration_number: vehicle.registration_number,
      current_odometer: String(vehicle.current_odometer),
    });
    setError("");
    setFormOpen(true);
  }

  async function saveVehicle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const body = toVehicleInput(form);
      if (editing) {
        await api<Vehicle>(`/vehicles/${editing.id}`, {
          method: "PUT",
          body: JSON.stringify(body),
        });
        toast.success(`Updated ${body.vehicle_name}.`);
      } else {
        const created = await api<Vehicle>("/vehicles", {
          method: "POST",
          body: JSON.stringify(body),
        });
        setActiveVehicleId(created.id);
        toast.success(`Added ${created.vehicle_name} to your garage.`);
      }
      await reloadVehicles();
      setFormOpen(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save vehicle");
    } finally {
      setSaving(false);
    }
  }

  async function confirmDeleteVehicle() {
    if (!deleting) return;
    setDeletingBusy(true);
    setError("");
    try {
      await api<void>(`/vehicles/${deleting.id}`, { method: "DELETE" });
      toast.success(`Removed ${deleting.vehicle_name}.`);
      setDeleting(null);
      await reloadVehicles();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete vehicle");
    } finally {
      setDeletingBusy(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="YOUR GARAGE"
        title="Every vehicle, accounted for."
        description="Keep the details up to date so your records and reminders stay useful."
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
          >
            {formOpen ? <X size={17} /> : <CirclePlus size={17} />}{" "}
            {formOpen ? "Close form" : "Add vehicle"}
          </button>
        }
      />
      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      {formOpen && (
        <Panel
          title={editing ? `Update ${editing.vehicle_name}` : "Add a vehicle"}
          subtitle="Keep vehicle details and odometer accurate for Maintenance AI and reminders"
        >
          <form className="form-stack service-modal-form" onSubmit={saveVehicle}>
            <div className="field">
              <span>Fuel type</span>
              <div
                className="service-preset-grid"
                role="radiogroup"
                aria-label="Fuel type"
              >
                {FUEL_TYPE_OPTIONS.map((fuel) => {
                  const selected = form.fuel_type === fuel;
                  return (
                    <button
                      key={fuel}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      className={`preset-pill ${selected ? "selected" : ""}`}
                      onClick={() => setForm({ ...form, fuel_type: fuel })}
                    >
                      {fuel}
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="form-grid two">
              <label className="field">
                <span>Vehicle nickname</span>
                <input
                  value={form.vehicle_name}
                  onChange={(event) =>
                    setForm({ ...form, vehicle_name: event.target.value })
                  }
                  placeholder="e.g. Weekend drive"
                  required
                />
              </label>
              <label className="field">
                <span>Registration number</span>
                <input
                  value={form.registration_number}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      registration_number: event.target.value.toUpperCase(),
                    })
                  }
                  placeholder="e.g. HP34AB4821"
                  required
                />
                {decodedPlate.normalized && (
                  <span
                    className={`rto-decoder-badge ${
                      decodedPlate.isValidFormat ? "valid" : "hint"
                    }`}
                  >
                    {decodedPlate.isValidFormat
                      ? `✓ Valid plate · ${decodedPlate.label ?? decodedPlate.normalized}`
                      : decodedPlate.label
                        ? `Detected: ${decodedPlate.label} · Format: e.g. HP34AB4821`
                        : "Enter standard plate (e.g. HP34AB4821 or 22BH1234AA)"}
                  </span>
                )}
              </label>
              <label className="field">
                <span>Manufacturer</span>
                <input
                  value={form.manufacturer}
                  onChange={(event) =>
                    setForm({ ...form, manufacturer: event.target.value })
                  }
                  placeholder="e.g. Tata"
                  required
                />
              </label>
              <label className="field">
                <span>Model</span>
                <input
                  value={form.model}
                  onChange={(event) =>
                    setForm({ ...form, model: event.target.value })
                  }
                  placeholder="e.g. Nexon"
                  required
                />
              </label>
              <label className="field">
                <span>Model year</span>
                <input
                  type="number"
                  min="1900"
                  max="2100"
                  value={form.year}
                  onChange={(event) =>
                    setForm({ ...form, year: event.target.value })
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Current odometer (km)</span>
                <input
                  type="number"
                  min="0"
                  step="0.1"
                  value={form.current_odometer}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      current_odometer: event.target.value,
                    })
                  }
                  required
                />
              </label>
            </div>
            <div className="modal-tip-box">
              Your vehicle&apos;s model, fuel type, and odometer power{" "}
              <strong>Maintenance AI</strong>, <strong>AI Mechanic</strong>,
              and upcoming service reminders.
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setFormOpen(false);
                  setEditing(null);
                }}
              >
                <X size={16} /> Cancel
              </button>
              <button className="button primary" disabled={saving}>
                {saving
                  ? "Saving..."
                  : editing
                    ? "Save changes"
                    : "Save vehicle"}
              </button>
            </div>
          </form>
        </Panel>
      )}

      {vehicles.length === 0 ? (
        <Panel>
          <div className="empty-garage">
            <span className="empty-icon large"><Gauge size={26} /></span>
            <h2>Your garage is waiting</h2>
            <p>Add your first vehicle to start tracking its service history.</p>
            <button className="button primary" onClick={openCreate}>
              Add your first vehicle <ArrowUpRight size={16} />
            </button>
          </div>
        </Panel>
      ) : (
        <>
          <SearchFilterBar
            query={searchQuery}
            onQueryChange={setSearchQuery}
            placeholder="Search nickname, make, model, or registration..."
            resultCount={`${filteredVehicles.length} of ${vehicles.length}`}
          />
          {filteredVehicles.length ? (
            <section className="vehicle-card-grid">
              {filteredVehicles.map((vehicle) => {
            const active = vehicle.id === activeVehicleId;
            return (
              <article
                className={`vehicle-card ${active ? "selected" : ""}`}
                key={vehicle.id}
              >
                <div className="vehicle-card-top">
                  <div className="vehicle-card-icon">
                    <Gauge size={22} />
                  </div>
                  <div className="vehicle-card-actions">
                    {active && <StatusBadge status="active" />}
                    <button
                      className="icon-button"
                      onClick={() => openEdit(vehicle)}
                      aria-label={`Edit ${vehicle.vehicle_name}`}
                    >
                      <Pencil size={16} />
                    </button>
                    <button
                      className="icon-button danger-hover"
                      onClick={() => setDeleting(vehicle)}
                      aria-label={`Delete ${vehicle.vehicle_name}`}
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
                <div className="vehicle-card-title">
                  <h2>{vehicle.vehicle_name}</h2>
                  <p>
                    {vehicle.year} {vehicle.manufacturer} {vehicle.model}
                  </p>
                </div>
                <div className="vehicle-card-meta">
                  <span>
                    <small>ODOMETER</small>
                    <strong>{vehicle.current_odometer.toLocaleString()} km</strong>
                  </span>
                  <span>
                    <small>FUEL</small>
                    <strong>{vehicle.fuel_type}</strong>
                  </span>
                  <span>
                    <small>REGISTRATION</small>
                    <strong>{vehicle.registration_number}</strong>
                    {decodeIndianPlate(vehicle.registration_number).label && (
                      <small className="vehicle-rto-sub">
                        {decodeIndianPlate(vehicle.registration_number).label}
                      </small>
                    )}
                  </span>
                </div>
                {!active && (
                  <button
                    className="button secondary wide"
                    onClick={() => {
                      setActiveVehicleId(vehicle.id);
                      toast.info(`Switched active vehicle to ${vehicle.vehicle_name}.`);
                    }}
                  >
                    Set as active vehicle <Check size={16} />
                  </button>
                )}
              </article>
            );
          })}
        </section>
          ) : (
            <Panel>
              <EmptyState
                icon={Gauge}
                title="No matching vehicles"
                description="Try clearing your search to see all vehicles in your garage."
                action={
                  <button
                    className="button secondary"
                    onClick={() => setSearchQuery("")}
                  >
                    Reset search
                  </button>
                }
              />
            </Panel>
          )}
        </>
      )}

      {deleting && (
        <ConfirmModal
          title={`Delete ${deleting.vehicle_name}?`}
          message="This will remove the vehicle and its associated service history, expenses, documents, and reminders."
          confirmLabel="Delete vehicle"
          busy={deletingBusy}
          onConfirm={() => void confirmDeleteVehicle()}
          onCancel={() => setDeleting(null)}
        />
      )}
    </div>
  );
}
