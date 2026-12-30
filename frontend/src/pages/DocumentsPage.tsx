import {
  ArrowDownToLine,
  FileImage,
  FilePlus2,
  FileText,
  FileUp,
  Pencil,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import {
  api,
  downloadDocument,
  type DocumentOverview,
  type DocumentOverviewItem,
  type DocumentRecord,
} from "../api";
import { useVehicle } from "../components/vehicleContext";
import {
  CardListSkeleton,
  ConfirmModal,
  EmptyState,
  ErrorBanner,
  Modal,
  PageHeader,
  Panel,
  SearchFilterBar,
  StatusBadge,
} from "../components/Shared";
import { useToast } from "../components/toastContext";
import { formatAmount, formatDate } from "../utils/format";

function formatBytes(bytes: number | null): string {
  if (bytes === null) return "Size not available";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function safeDownloadName(name: string): string {
  return name.replace(/[\\/:*?"<>|]/g, "_");
}

export function DocumentsPage() {
  const { activeVehicle } = useVehicle();
  const toast = useToast();
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [overview, setOverview] = useState<DocumentOverview | null>(null);
  const [documentType, setDocumentType] = useState("");
  const [startDate, setStartDate] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [documentNumber, setDocumentNumber] = useState("");
  const [issuer, setIssuer] = useState("");
  const [cost, setCost] = useState("");
  const [notes, setNotes] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [editingDoc, setEditingDoc] = useState<DocumentRecord | null>(null);
  const [deletingDoc, setDeletingDoc] = useState<DocumentRecord | null>(null);
  const [deletingBusy, setDeletingBusy] = useState(false);
  const [savingMeta, setSavingMeta] = useState(false);
  const [editError, setEditError] = useState("");
  const [editType, setEditType] = useState("");
  const [editStartDate, setEditStartDate] = useState("");
  const [editExpiryDate, setEditExpiryDate] = useState("");
  const [editDocNumber, setEditDocNumber] = useState("");
  const [editIssuer, setEditIssuer] = useState("");
  const [editCost, setEditCost] = useState("");
  const [editNotes, setEditNotes] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  const filteredDocuments = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return documents.filter((doc) => {
      if (typeFilter !== "all" && (doc.document_type ?? "") !== typeFilter) {
        return false;
      }
      if (!q) return true;
      const docNum =
        typeof doc.extracted_data?.document_number === "string"
          ? doc.extracted_data.document_number
          : "";
      const docIssuer =
        typeof doc.extracted_data?.issuer === "string"
          ? doc.extracted_data.issuer
          : "";
      return (
        doc.file_name.toLowerCase().includes(q) ||
        (doc.document_type ?? "").toLowerCase().includes(q) ||
        docNum.toLowerCase().includes(q) ||
        docIssuer.toLowerCase().includes(q)
      );
    });
  }, [documents, searchQuery, typeFilter]);

  const loadDocuments = useCallback(async () => {
    const vehicleId = activeVehicle?.id;
    if (!vehicleId) {
      setDocuments([]);
      setOverview(null);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [docs, overviewData] = await Promise.all([
        api<DocumentRecord[]>(
          `/vehicles/${vehicleId}/documents?skip=0&limit=100`,
        ),
        api<DocumentOverview>(`/vehicles/${vehicleId}/documents/overview`),
      ]);
      setDocuments(docs);
      setOverview(overviewData);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not load documents",
      );
    } finally {
      setLoading(false);
    }
  }, [activeVehicle?.id]);

  useEffect(() => {
    let cancelled = false;
    const vehicleId = activeVehicle?.id;
    if (!vehicleId) return;
    void Promise.all([
      api<DocumentRecord[]>(
        `/vehicles/${vehicleId}/documents?skip=0&limit=100`,
      ),
      api<DocumentOverview>(`/vehicles/${vehicleId}/documents/overview`),
    ])
      .then(([docs, overviewData]) => {
        if (cancelled) return;
        setDocuments(docs);
        setOverview(overviewData);
        setError("");
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not load documents",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeVehicle?.id]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const hasDetails = Boolean(
      documentType ||
        startDate ||
        expiryDate ||
        documentNumber.trim() ||
        issuer.trim() ||
        cost.trim() ||
        notes.trim(),
    );
    if (!activeVehicle || (!file && !hasDetails)) {
      setError("Attach a file or enter at least one document detail.");
      return;
    }
    setUploading(true);
    setError("");
    try {
      const body = new FormData();
      if (file) body.append("file", file);
      if (documentType) body.append("document_type", documentType);
      if (startDate) body.append("start_date", startDate);
      if (expiryDate) body.append("expiry_date", expiryDate);
      if (documentNumber.trim()) body.append("document_number", documentNumber.trim());
      if (issuer.trim()) body.append("issuer", issuer.trim());
      if (cost.trim()) body.append("cost", cost.trim());
      if (notes.trim()) body.append("notes", notes.trim());
      await api<DocumentRecord>(
        `/vehicles/${activeVehicle.id}/documents`,
        { method: "POST", body },
      );
      setFile(null);
      setDocumentType("");
      setStartDate("");
      setExpiryDate("");
      setDocumentNumber("");
      setIssuer("");
      setCost("");
      setNotes("");
      if (fileInput.current) fileInput.current.value = "";
      toast.success(file ? `Uploaded ${file.name}.` : "Saved document details.");
      await loadDocuments();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not upload file");
    } finally {
      setUploading(false);
    }
  }

  function openEditMetadata(doc: DocumentRecord) {
    const data = doc.extracted_data ?? {};
    setEditError("");
    setEditingDoc(doc);
    setEditType(doc.document_type ?? "");
    setEditStartDate(typeof data.start_date === "string" ? data.start_date : "");
    setEditExpiryDate(typeof data.expiry_date === "string" ? data.expiry_date : "");
    setEditDocNumber(typeof data.document_number === "string" ? data.document_number : "");
    setEditIssuer(typeof data.issuer === "string" ? data.issuer : "");
    setEditCost(
      typeof data.cost === "number" || typeof data.cost === "string"
        ? String(data.cost)
        : "",
    );
    setEditNotes(typeof data.notes === "string" ? data.notes : "");
  }

  async function saveMetadata(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingDoc) return;
    setSavingMeta(true);
    setEditError("");
    try {
      await api<DocumentRecord>(`/documents/${editingDoc.id}/metadata`, {
        method: "PATCH",
        body: JSON.stringify({
          document_type: editType || null,
          start_date: editStartDate || null,
          expiry_date: editExpiryDate || null,
          document_number: editDocNumber.trim() || null,
          issuer: editIssuer.trim() || null,
          cost: editCost.trim() ? Number(editCost) : null,
          notes: editNotes.trim() || null,
        }),
      });
      setEditingDoc(null);
      setEditError("");
      toast.success("Updated document details.");
      await loadDocuments();
    } catch (reason) {
      setEditError(
        reason instanceof Error ? reason.message : "Could not update document details",
      );
    } finally {
      setSavingMeta(false);
    }
  }

  async function download(document: DocumentRecord) {
    setError("");
    try {
      const blob = await downloadDocument(document.id);
      const url = URL.createObjectURL(blob);
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = safeDownloadName(document.file_name);
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not download file",
      );
    }
  }

  async function confirmDeleteDocument() {
    if (!deletingDoc) return;
    setDeletingBusy(true);
    setError("");
    try {
      await api<void>(`/documents/${deletingDoc.id}`, { method: "DELETE" });
      toast.success(`Deleted ${deletingDoc.file_name}.`);
      setDeletingDoc(null);
      await loadDocuments();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete document");
    } finally {
      setDeletingBusy(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow={activeVehicle?.vehicle_name ?? "YOUR FILES"}
        title="The paperwork, without the pile."
        description="Keep invoices, receipts, and vehicle documents close to their vehicle. Invoice files may be processed in the background."
      />
      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      {activeVehicle && overview && (
        <Panel
          title="Vehicle documents & compliance overview"
          subtitle={`${overview.vehicle.manufacturer} ${overview.vehicle.model} (${overview.vehicle.year}) · Reg: ${overview.vehicle.registration_number} · Fuel: ${overview.vehicle.fuel_type} · ${overview.vehicle.current_odometer.toLocaleString()} km`}
          action={
            <span className="quiet-label">
              <ShieldCheck size={16} /> Total document spend:{" "}
              {formatAmount(overview.total_document_cost)}
            </span>
          }
        >
          <div className="stat-grid">
            {(
              [
                overview.registration,
                overview.pollution,
                overview.insurance,
                overview.warranty,
              ] as DocumentOverviewItem[]
            ).map((item) => (
              <article className="panel-inset" key={item.category} style={{ padding: "1rem", borderRadius: "12px", border: "1px solid var(--border)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", marginBottom: "0.5rem" }}>
                  <strong>{item.label}</strong>
                  <StatusBadge status={item.status} />
                </div>
                <div style={{ display: "grid", gap: "0.25rem", fontSize: "0.875rem" }}>
                  <span>
                    Start / Reg date:{" "}
                    <strong>{item.start_date ? formatDate(item.start_date) : "Not set"}</strong>
                  </span>
                  <span>
                    Expiry date:{" "}
                    <strong>{item.expiry_date ? formatDate(item.expiry_date) : "Not set"}</strong>
                  </span>
                  <span>
                    Doc / Policy no.:{" "}
                    <strong>{item.document_number || "Not set"}</strong>
                  </span>
                  {item.issuer && (
                    <span>
                      Issuer: <strong>{item.issuer}</strong>
                    </span>
                  )}
                  {item.cost !== null && (
                    <span>
                      Cost: <strong>{formatAmount(item.cost)}</strong>
                    </span>
                  )}
                  {item.notes && <small>{item.notes}</small>}
                </div>
              </article>
            ))}
          </div>
        </Panel>
      )}

      <section className="dashboard-grid document-grid">
        <Panel title="Add a document" subtitle="PDF, JPG, JPEG, or PNG · up to 10 MB">
          {!activeVehicle ? (
            <EmptyState
              icon={FileText}
              title="Select a vehicle first"
              description="Documents stay organized by vehicle."
            />
          ) : (
            <form className="form-stack" onSubmit={upload}>
              <button
                type="button"
                className={`upload-dropzone ${file ? "has-file" : ""}`}
                onClick={() => fileInput.current?.click()}
              >
                <span className="upload-icon"><FileUp size={21} /></span>
                <strong>
                  {file ? file.name : "Choose a file to upload (optional)"}
                </strong>
                <small>
                  {file
                    ? formatBytes(file.size)
                    : "Attach PDF/image, or save dates & details without a file"}
                </small>
              </button>
              <input
                ref={fileInput}
                className="visually-hidden"
                type="file"
                accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                onChange={(event) =>
                  setFile(event.target.files?.[0] ?? null)
                }
              />
              <label className="field">
                <span>Document type</span>
                <select
                  value={documentType}
                  onChange={(event) => setDocumentType(event.target.value)}
                >
                  <option value="">Choose a type (optional)</option>
                  <option value="registration">Registration / RC</option>
                  <option value="emission_certificate">Pollution / PUC</option>
                  <option value="insurance">Insurance</option>
                  <option value="warranty">Warranty</option>
                  <option value="invoice">Invoice</option>
                  <option value="receipt">Receipt</option>
                  <option value="bill">Bill</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <div className="form-grid two">
                <label className="field">
                  <span>Start / Reg. date</span>
                  <input
                    type="date"
                    value={startDate}
                    onChange={(event) => setStartDate(event.target.value)}
                  />
                </label>
                <label className="field">
                  <span>Expiry date</span>
                  <input
                    type="date"
                    value={expiryDate}
                    onChange={(event) => setExpiryDate(event.target.value)}
                  />
                </label>
              </div>
              <div className="form-grid two">
                <label className="field">
                  <span>Document / Policy no.</span>
                  <input
                    type="text"
                    maxLength={100}
                    value={documentNumber}
                    onChange={(event) => setDocumentNumber(event.target.value)}
                    placeholder="Optional"
                  />
                </label>
                <label className="field">
                  <span>Cost (added to expenses)</span>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={cost}
                    onChange={(event) => setCost(event.target.value)}
                    placeholder="Optional"
                  />
                </label>
              </div>
              <div className="form-grid two">
                <label className="field">
                  <span>Issuer / Provider</span>
                  <input
                    type="text"
                    maxLength={150}
                    value={issuer}
                    onChange={(event) => setIssuer(event.target.value)}
                    placeholder="e.g. RTO, Insurer"
                  />
                </label>
                <label className="field">
                  <span>Notes / Sensitive details</span>
                  <input
                    type="text"
                    maxLength={500}
                    value={notes}
                    onChange={(event) => setNotes(event.target.value)}
                    placeholder="Optional"
                  />
                </label>
              </div>
              <button
                className="button primary wide"
                disabled={
                  uploading ||
                  (!file &&
                    !documentType &&
                    !startDate &&
                    !expiryDate &&
                    !documentNumber.trim() &&
                    !issuer.trim() &&
                    !cost.trim() &&
                    !notes.trim())
                }
              >
                {uploading
                  ? "Saving..."
                  : file
                    ? "Upload document"
                    : "Save document details"}
                <FilePlus2 size={16} />
              </button>
              <p className="form-note">
                Invoice text may be sent to the configured AI provider for
                extraction. Avoid uploading documents you do not want processed.
              </p>
            </form>
          )}
        </Panel>

        <Panel
          title="Vehicle documents"
          subtitle={
            activeVehicle
              ? `Files for ${activeVehicle.vehicle_name}`
              : "Select a vehicle to view files"
          }
        >
          {loading ? (
            <CardListSkeleton rows={3} />
          ) : documents.length ? (
            <>
              <SearchFilterBar
                query={searchQuery}
                onQueryChange={setSearchQuery}
                placeholder="Search file, number, or issuer..."
                filterValue={typeFilter}
                onFilterChange={setTypeFilter}
                filterLabel="Filter by document type"
                filterOptions={[
                  { value: "all", label: "All types" },
                  { value: "invoice", label: "Invoice" },
                  { value: "registration", label: "Registration" },
                  { value: "pollution", label: "Pollution / PUC" },
                  { value: "insurance", label: "Insurance" },
                  { value: "warranty", label: "Warranty" },
                ]}
                resultCount={`${filteredDocuments.length} of ${documents.length}`}
              />
              {filteredDocuments.length ? (
                <div className="document-list">
                  {filteredDocuments.map((document) => {
                const isImage = document.file_type.startsWith("image/");
                return (
                  <article className="document-row" key={document.id}>
                    <span className="document-icon">
                      {isImage ? <FileImage size={20} /> : <FileText size={20} />}
                    </span>
                    <div className="document-copy">
                      <strong title={document.file_name}>{document.file_name}</strong>
                      <small>
                        {document.document_type || "Uncategorized"} ·{" "}
                        {formatBytes(document.file_size)} ·{" "}
                        {formatDate(document.uploaded_at)}
                      </small>
                      {document.extracted_data && (
                        <small>
                          {typeof document.extracted_data.start_date === "string"
                            ? `Start: ${formatDate(document.extracted_data.start_date)} `
                            : ""}
                          {typeof document.extracted_data.expiry_date === "string"
                            ? `· Exp: ${formatDate(document.extracted_data.expiry_date)} `
                            : ""}
                          {typeof document.extracted_data.cost === "number"
                            ? `· Cost: ${formatAmount(document.extracted_data.cost)}`
                            : ""}
                        </small>
                      )}
                      <div className="document-status">
                        <StatusBadge status={document.processing_status} />
                      </div>
                    </div>
                    <div className="document-actions">
                      <button
                        className="icon-button"
                        aria-label={`Edit details for ${document.file_name}`}
                        onClick={() => openEditMetadata(document)}
                      >
                        <Pencil size={16} />
                      </button>
                      {document.file_type !== "application/x-metadata" && (
                        <button
                          className="icon-button"
                          aria-label={`Download ${document.file_name}`}
                          onClick={() => void download(document)}
                        >
                          <ArrowDownToLine size={16} />
                        </button>
                      )}
                      <button
                        className="icon-button danger-hover"
                        aria-label={`Delete ${document.file_name}`}
                        onClick={() => setDeletingDoc(document)}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </article>
                );
              })}
                </div>
              ) : (
                <EmptyState
                  icon={FileText}
                  title="No matching documents"
                  description="Try clearing your search or type filter."
                  action={
                    <button
                      className="button secondary"
                      onClick={() => {
                        setSearchQuery("");
                        setTypeFilter("all");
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
              icon={FileText}
              title="Your document shelf is empty"
              description="Add an invoice or vehicle document to keep it connected to this vehicle."
            />
          )}
        </Panel>
      </section>

      {editingDoc && (
        <Modal
          title={`Edit details · ${editingDoc.file_name}`}
          onClose={() => {
            setEditError("");
            setEditingDoc(null);
          }}
        >
          <form className="form-stack" onSubmit={(e) => void saveMetadata(e)}>
            {editError && (
              <ErrorBanner
                message={editError}
                onDismiss={() => setEditError("")}
              />
            )}
            <label className="field">
              <span>Document type</span>
              <select
                value={editType}
                onChange={(event) => setEditType(event.target.value)}
              >
                <option value="">Uncategorized</option>
                <option value="registration">Registration / RC</option>
                <option value="emission_certificate">Pollution / PUC</option>
                <option value="insurance">Insurance</option>
                <option value="warranty">Warranty</option>
                <option value="invoice">Invoice</option>
                <option value="receipt">Receipt</option>
                <option value="bill">Bill</option>
                <option value="other">Other</option>
              </select>
            </label>
            <div className="form-grid two">
              <label className="field">
                <span>Start / Reg. date</span>
                <input
                  type="date"
                  value={editStartDate}
                  onChange={(event) => setEditStartDate(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Expiry date</span>
                <input
                  type="date"
                  value={editExpiryDate}
                  onChange={(event) => setEditExpiryDate(event.target.value)}
                />
              </label>
            </div>
            <div className="form-grid two">
              <label className="field">
                <span>Document / Policy no.</span>
                <input
                  type="text"
                  maxLength={100}
                  value={editDocNumber}
                  onChange={(event) => setEditDocNumber(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Cost (synced to expenses)</span>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={editCost}
                  onChange={(event) => setEditCost(event.target.value)}
                />
              </label>
            </div>
            <div className="form-grid two">
              <label className="field">
                <span>Issuer / Provider</span>
                <input
                  type="text"
                  maxLength={150}
                  value={editIssuer}
                  onChange={(event) => setEditIssuer(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Notes / Sensitive details</span>
                <input
                  type="text"
                  maxLength={500}
                  value={editNotes}
                  onChange={(event) => setEditNotes(event.target.value)}
                />
              </label>
            </div>
            <div className="form-actions">
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setEditError("");
                  setEditingDoc(null);
                }}
              >
                <X size={16} /> Cancel
              </button>
              <button className="button primary" disabled={savingMeta}>
                {savingMeta ? "Saving..." : "Save details"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {deletingDoc && (
        <ConfirmModal
          title={`Delete ${deletingDoc.file_name}?`}
          message="This will permanently remove this document and any linked document metadata."
          confirmLabel="Delete document"
          busy={deletingBusy}
          onConfirm={() => void confirmDeleteDocument()}
          onCancel={() => setDeletingDoc(null)}
        />
      )}
    </div>
  );
}
