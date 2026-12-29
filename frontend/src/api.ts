const CONFIGURED_API_BASE = (import.meta.env.VITE_API_URL ?? "http://localhost:8000")
  .replace(/\/+$/, "");

// Route hosted Vercel traffic through the same-origin /api rewrite in vercel.json
// so HttpOnly session cookies stay first-party in all browsers (including Safari ITP)
// even when VITE_API_URL still points directly at Render.
const API_BASE =
  typeof window !== "undefined" &&
  window.location.hostname.endsWith(".vercel.app") &&
  CONFIGURED_API_BASE.startsWith("https://ai-vehicle-assistant.onrender.com")
    ? "/api"
    : CONFIGURED_API_BASE;

const LEGACY_TOKEN_KEY = "motorly_access_token";

export interface User {
  id: number;
  email: string;
  phone_number?: string | null;
  is_active: boolean;
  is_admin?: boolean;
  email_alerts_enabled?: boolean;
}

export interface AdminStats {
  total_users: number;
  active_users: number;
  admin_users: number;
  online_now: number;
  active_today: number;
  total_vehicles: number;
  total_service_records: number;
  total_expenses: number;
  total_documents: number;
  failed_documents: number;
  active_reminders: number;
  unread_notifications: number;
  total_maintenance_rules: number;
  diagnostic_sessions: number;
  integrations: {
    brevo_email: boolean;
    resend_email: boolean;
    twilio_whatsapp: boolean;
    gemini_ocr: boolean;
    ocr_space: boolean;
    groq_ai: boolean;
    tavily_search: boolean;
    supabase_storage: boolean;
  };
}

export interface AdminUserSummary {
  id: number;
  email: string;
  phone_number?: string | null;
  is_active: boolean;
  is_admin: boolean;
  vehicle_count: number;
  document_count: number;
  last_active_at?: string | null;
  created_at?: string | null;
}

export interface AdminActivityItem {
  id: string;
  event_type: string;
  user_email: string;
  summary: string;
  timestamp: string;
}

export interface MaintenanceRuleRecord {
  id: number;
  maintenance_type: string;
  service_type: string;
  manufacturer?: string | null;
  model?: string | null;
  fuel_type?: string | null;
  model_year_min?: number | null;
  model_year_max?: number | null;
  interval_km?: number | null;
  interval_months?: number | null;
  source_title: string;
  source_url: string;
  effective_date?: string | null;
  verified_at: string;
  is_active: boolean;
  created_at?: string | null;
}

export interface MaintenanceRuleInput {
  maintenance_type: string;
  service_type: string;
  manufacturer?: string | null;
  model?: string | null;
  fuel_type?: string | null;
  model_year_min?: number | null;
  model_year_max?: number | null;
  interval_km?: number | null;
  interval_months?: number | null;
  source_title: string;
  source_url: string;
  effective_date?: string | null;
  verified_at: string;
  is_active: boolean;
}

export interface AdminDocumentIssue {
  id: number;
  vehicle_id: number;
  vehicle_name: string;
  user_email: string;
  file_name: string;
  document_type?: string | null;
  processing_status: string;
  uploaded_at?: string | null;
}

export interface Vehicle {
  id: number;
  vehicle_name: string;
  manufacturer: string;
  model: string;
  year: number;
  fuel_type: string;
  registration_number: string;
  current_odometer: number;
  created_at: string;
}

export interface VehicleInput {
  vehicle_name: string;
  manufacturer: string;
  model: string;
  year: number;
  fuel_type: string;
  registration_number: string;
  current_odometer: number;
}

export interface ServiceRecord {
  id: number;
  vehicle_id: number;
  source_document_id: number | null;
  service_date: string;
  odometer_reading: number;
  service_type: string;
  description: string | null;
  workshop_name: string | null;
  total_cost: number;
  source_type: string;
  created_at: string | null;
}

export interface ServiceRecordInput {
  service_date: string;
  odometer_reading: number;
  service_type: string;
  description: string | null;
  workshop_name: string | null;
  total_cost: number;
}

export interface ExpenseSummary {
  vehicle_id: number;
  total_expenses: number;
  total_transactions: number;
  average_expense: number;
}

export interface CategoryExpense {
  category: string;
  total_amount: number;
  transaction_count: number;
}

export interface MonthlyExpense {
  year: number;
  month: number;
  total_amount: number;
}

export interface YearlyExpense {
  year: number;
  total_amount: number;
}

export interface ServiceTypeExpense {
  service_type: string;
  total_amount: number;
  transaction_count: number;
}

export interface VehicleExpenseComparison {
  vehicle_id: number;
  vehicle_name: string;
  total_expenses: number;
}

export interface ExpenseRecord {
  id: number;
  vehicle_id: number;
  service_record_id: number | null;
  document_id?: number | null;
  category: string;
  amount: number;
  expense_date: string;
  description: string | null;
  created_at: string | null;
}

export interface ExpenseInput {
  category: string;
  amount: number;
  expense_date: string;
  description: string | null;
}

export interface ExpenseUpdateInput {
  category?: string;
  amount?: number;
  expense_date?: string;
  description?: string | null;
}

export interface Reminder {
  id: number;
  vehicle_id: number;
  title: string;
  description: string | null;
  category: string;
  due_date: string | null;
  due_odometer: number | null;
  repeat_interval_months: number | null;
  repeat_interval_km: number | null;
  reminder_days_before: number;
  status: "active" | "completed" | "cancelled";
  is_enabled: boolean;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReminderInput {
  title: string;
  description: string | null;
  category: string;
  due_date: string | null;
  due_odometer: number | null;
  repeat_interval_months: number | null;
  repeat_interval_km: number | null;
  reminder_days_before: number;
}

export interface AppNotification {
  id: number;
  vehicle_id: number;
  reminder_id: number;
  title: string;
  message: string;
  notification_type: "upcoming" | "overdue";
  is_read: boolean;
  created_at: string;
}

export interface DocumentRecord {
  id: number;
  vehicle_id: number;
  file_name: string;
  file_type: string;
  file_size: number | null;
  document_type: string | null;
  processing_status: string;
  extracted_data?: Record<string, unknown> | null;
  uploaded_at: string;
}

export interface DocumentOverviewItem {
  category: string;
  label: string;
  status: string;
  document_id: number | null;
  file_name: string | null;
  start_date: string | null;
  expiry_date: string | null;
  document_number: string | null;
  issuer: string | null;
  cost: number | null;
  notes: string | null;
  sensitive_details: Record<string, unknown>;
}

export interface DocumentOverview {
  vehicle: {
    id: number;
    vehicle_name: string;
    manufacturer: string;
    model: string;
    year: number;
    fuel_type: string;
    registration_number: string;
    current_odometer: number;
  };
  registration: DocumentOverviewItem;
  pollution: DocumentOverviewItem;
  insurance: DocumentOverviewItem;
  warranty: DocumentOverviewItem;
  total_documents: number;
  total_document_cost: number;
}

export interface Source {
  source_id: string;
  title: string;
  url: string;
  source_type: string;
  retrieved_at: string;
}

export interface AssistantResponse {
  question: string;
  answer: string;
  sources: Source[];
  documents_retrieved: number;
  documents_indexed: number;
  cached?: boolean;
  generated_at: string;
}

export interface StreamStatusEvent {
  stage: string;
  message: string;
}

export interface StreamSourcesEvent {
  sources: Source[];
  documents_retrieved: number;
  documents_indexed: number;
  cached?: boolean;
}

export interface SseHandlers<TDone = Record<string, unknown>> {
  onStatus?: (event: StreamStatusEvent) => void;
  onSources?: (event: StreamSourcesEvent) => void;
  onDelta?: (text: string) => void;
  onDone?: (payload: TDone) => void;
  onError?: (message: string) => void;
}

export interface MechanicResponse {
  session_id: number;
  answer: string;
  sources: Source[];
  created_at: string;
}

export interface DiagnosticSession {
  id: number;
  vehicle_id: number;
  title: string | null;
  status: "active" | "closed";
  created_at: string;
  updated_at: string;
}

export interface DiagnosticMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface MaintenancePrediction {
  rule_id: number;
  maintenance_type: string;
  status: "overdue" | "due_soon" | "not_due" | "unknown";
  last_service_date: string | null;
  last_service_odometer: number | null;
  current_odometer: number;
  next_due_odometer: number | null;
  remaining_km: number | null;
  next_due_date: string | null;
  remaining_days: number | null;
  source_title: string;
  source_url: string;
}

export interface MaintenancePredictionResponse {
  vehicle_id: number;
  vehicle_name: string;
  current_odometer: number;
  predictions: MaintenancePrediction[];
  generated_at: string;
}

function readErrorDetail(payload: unknown): string | null {
  if (typeof payload !== "object" || payload === null || !("detail" in payload)) {
    return null;
  }
  const detail = payload.detail;
  if (typeof detail === "string") return detail;
  if (detail !== undefined) return JSON.stringify(detail);
  return null;
}

export function clearToken(): void {
  window.localStorage.removeItem(LEGACY_TOKEN_KEY);
}

const _NO_REFRESH_PATHS = new Set([
  "/auth/login",
  "/auth/register",
  "/auth/google",
  "/auth/refresh",
  "/auth/logout",
  "/auth/forgot-password",
  "/auth/reset-password",
]);

let refreshPromise: Promise<boolean> | null = null;

async function attemptSessionRefresh(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    credentials: "include",
  })
    .then((res) => res.ok)
    .catch(() => false)
    .finally(() => {
      refreshPromise = null;
    });
  return refreshPromise;
}

export async function api<T>(
  path: string,
  init: RequestInit = {},
  _retried = false,
): Promise<T> {
  const headers = new Headers(init.headers);

  if (
    init.body !== undefined &&
    !(init.body instanceof FormData) &&
    !(init.body instanceof URLSearchParams) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch {
    throw new Error(
      `Can't reach the API at ${API_BASE}. Check that the backend is running.`,
    );
  }

  if (
    response.status === 401 &&
    !_retried &&
    !_NO_REFRESH_PATHS.has(path.split("?")[0])
  ) {
    const refreshed = await attemptSessionRefresh();
    if (refreshed) {
      return api<T>(path, init, true);
    }
  }

  if (response.status === 204) return undefined as T;

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  const payload: unknown = isJson
    ? await response.json().catch(() => null)
    : null;
  if (!response.ok) {
    const detail = readErrorDetail(payload);
    if (response.status === 401 && !_NO_REFRESH_PATHS.has(path.split("?")[0])) {
      clearToken();
      window.dispatchEvent(new Event("motorly:unauthorized"));
    }
    throw new Error(detail ?? `Request failed with status ${response.status}`);
  }
  if (!isJson) {
    throw new Error(
      "Received an unexpected non-JSON response from the API proxy.",
    );
  }
  return payload as T;
}

export async function streamSse<TDone = Record<string, unknown>>(
  path: string,
  body: unknown,
  handlers: SseHandlers<TDone>,
  signal?: AbortSignal,
  _retried = false,
): Promise<void> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    credentials: "include",
    signal,
  });

  if (response.status === 401 && !_retried && (await attemptSessionRefresh())) {
    return streamSse<TDone>(path, body, handlers, signal, true);
  }

  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const detail = readErrorDetail(payload);
    if (response.status === 401) {
      clearToken();
      window.dispatchEvent(new Event("motorly:unauthorized"));
    }
    throw new Error(detail ?? `Request failed with status ${response.status}`);
  }

  if (!response.body) {
    throw new Error("Streaming is not supported by this browser.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let streamError: string | null = null;

  const dispatchFrame = (rawFrame: string) => {
    const lines = rawFrame.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (!dataLines.length) return;
    const rawData = dataLines.join("\n");
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(rawData) as Record<string, unknown>;
    } catch {
      return;
    }

    if (eventName === "status") {
      handlers.onStatus?.({
        stage: String(parsed.stage ?? ""),
        message: String(parsed.message ?? ""),
      });
    } else if (eventName === "sources") {
      handlers.onSources?.({
        sources: Array.isArray(parsed.sources) ? (parsed.sources as Source[]) : [],
        documents_retrieved: Number(parsed.documents_retrieved ?? 0),
        documents_indexed: Number(parsed.documents_indexed ?? 0),
        cached: Boolean(parsed.cached),
      });
    } else if (eventName === "delta") {
      if (typeof parsed.text === "string" && parsed.text) {
        handlers.onDelta?.(parsed.text);
      }
    } else if (eventName === "done") {
      handlers.onDone?.(parsed as TDone);
    } else if (eventName === "error") {
      const message =
        typeof parsed.detail === "string"
          ? parsed.detail
          : "Streaming request failed";
      streamError = message;
      handlers.onError?.(message);
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundaryIndex = buffer.indexOf("\n\n");
    while (boundaryIndex !== -1) {
      const frame = buffer.slice(0, boundaryIndex);
      buffer = buffer.slice(boundaryIndex + 2);
      if (frame.trim()) dispatchFrame(frame);
      boundaryIndex = buffer.indexOf("\n\n");
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) {
    dispatchFrame(buffer);
  }
  if (streamError) {
    throw new Error(streamError);
  }
}

export async function downloadDocument(documentId: number): Promise<Blob> {
  let response = await fetch(
    `${API_BASE}/documents/${documentId}/download`,
    { credentials: "include" },
  );
  if (response.status === 401 && (await attemptSessionRefresh())) {
    response = await fetch(
      `${API_BASE}/documents/${documentId}/download`,
      { credentials: "include" },
    );
  }
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    throw new Error(readErrorDetail(payload) ?? "Could not download document");
  }
  return response.blob();
}

export function notifyNotificationsChanged(): void {
  window.dispatchEvent(new Event("motorly:notifications-updated"));
}

let warmedUp = false;

export function warmUpBackend(): void {
  if (warmedUp) return;
  warmedUp = true;
  void fetch(`${API_BASE}/health`, { method: "GET" }).catch(() => undefined);
}
