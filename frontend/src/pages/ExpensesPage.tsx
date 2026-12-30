import { ArrowDownRight, ArrowUpRight, CircleDollarSign, Pencil, Plus, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  api,
  type CategoryExpense,
  type ExpenseInput,
  type ExpenseRecord,
  type ExpenseSummary,
  type ExpenseUpdateInput,
  type MonthlyExpense,
  type ServiceTypeExpense,
  type VehicleExpenseComparison,
  type Vehicle,
  type YearlyExpense,
} from "../api";
import { useVehicle } from "../components/vehicleContext";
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
} from "../components/Shared";
import { useToast } from "../components/toastContext";
import { formatAmount, formatDate } from "../utils/format";

interface ExpenseData {
  summary: ExpenseSummary;
  categories: CategoryExpense[];
  monthly: MonthlyExpense[];
  yearly: YearlyExpense[];
  services: ServiceTypeExpense[];
  comparison: VehicleExpenseComparison[];
  expenses: ExpenseRecord[];
}

const chartColors = ["#d9481f", "#2563eb", "#d97706", "#0f766e", "#64748b", "#b91c1c"];

export function ExpensesPage() {
  const { activeVehicle } = useVehicle();
  const toast = useToast();
  const [data, setData] = useState<ExpenseData | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [category, setCategory] = useState("Oil & Fluids");
  const [amount, setAmount] = useState("");
  const [expenseDate, setExpenseDate] = useState(() =>
    new Date().toISOString().slice(0, 10),
  );
  const [description, setDescription] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [editingExpense, setEditingExpense] = useState<ExpenseRecord | null>(null);
  const [editCategory, setEditCategory] = useState("");
  const [editAmount, setEditAmount] = useState("");
  const [editDate, setEditDate] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editError, setEditError] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [deletingExpense, setDeletingExpense] = useState<ExpenseRecord | null>(null);
  const [deletingBusy, setDeletingBusy] = useState(false);

  const loadExpenses = useCallback(async () => {
    if (!activeVehicle) {
      setData(null);
      return;
    }
    setLoading(true);
    setError("");
    const vehicleId = activeVehicle.id;
    try {
      const [
        summary,
        categories,
        monthly,
        yearly,
        services,
        comparison,
        allVehicles,
        expenses,
      ] = await Promise.all([
        api<ExpenseSummary>(`/analytics/vehicles/${vehicleId}/summary`),
        api<CategoryExpense[]>(`/analytics/vehicles/${vehicleId}/categories`),
        api<MonthlyExpense[]>(`/analytics/vehicles/${vehicleId}/monthly`),
        api<YearlyExpense[]>(`/analytics/vehicles/${vehicleId}/yearly`),
        api<ServiceTypeExpense[]>(`/analytics/vehicles/${vehicleId}/services`),
        api<VehicleExpenseComparison[]>("/analytics/expenses/comparison"),
        api<Vehicle[]>("/vehicles"),
        api<ExpenseRecord[]>(`/analytics/vehicles/${vehicleId}/expenses`),
      ]);
      setData({
        summary,
        categories,
        monthly,
        yearly,
        services,
        comparison,
        expenses,
      });
      setVehicles(allVehicles);
    } catch (reason: unknown) {
      setError(
        reason instanceof Error ? reason.message : "Could not load expenses",
      );
    } finally {
      setLoading(false);
    }
  }, [activeVehicle]);

  useEffect(() => {
    let cancelled = false;
    if (!activeVehicle) return;
    const vehicleId = activeVehicle.id;
    void Promise.all([
      api<ExpenseSummary>(`/analytics/vehicles/${vehicleId}/summary`),
      api<CategoryExpense[]>(`/analytics/vehicles/${vehicleId}/categories`),
      api<MonthlyExpense[]>(`/analytics/vehicles/${vehicleId}/monthly`),
      api<YearlyExpense[]>(`/analytics/vehicles/${vehicleId}/yearly`),
      api<ServiceTypeExpense[]>(`/analytics/vehicles/${vehicleId}/services`),
      api<VehicleExpenseComparison[]>("/analytics/expenses/comparison"),
      api<Vehicle[]>("/vehicles"),
      api<ExpenseRecord[]>(`/analytics/vehicles/${vehicleId}/expenses`),
    ])
      .then(
        ([
          summary,
          categories,
          monthly,
          yearly,
          services,
          comparison,
          allVehicles,
          expenses,
        ]) => {
          if (cancelled) return;
          setData({
            summary,
            categories,
            monthly,
            yearly,
            services,
            comparison,
            expenses,
          });
          setVehicles(allVehicles);
          setError("");
        },
      )
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not load expenses",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeVehicle]);

  async function saveExpense(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!activeVehicle) return;
    const parsedAmount = Number(amount);
    if (!Number.isFinite(parsedAmount) || parsedAmount <= 0) {
      setError("Enter a valid positive expense amount.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const body: ExpenseInput = {
        category: category.trim(),
        amount: parsedAmount,
        expense_date: expenseDate,
        description: description.trim() || null,
      };
      await api<ExpenseRecord>(
        `/analytics/vehicles/${activeVehicle.id}/expenses`,
        {
          method: "POST",
          body: JSON.stringify(body),
        },
      );
      setAmount("");
      setDescription("");
      setFormOpen(false);
      toast.success(`Logged ${formatAmount(parsedAmount)} under ${body.category}.`);
      await loadExpenses();
    } catch (reason: unknown) {
      setError(
        reason instanceof Error ? reason.message : "Could not save expense",
      );
    } finally {
      setSaving(false);
    }
  }

  function openEditExpense(expense: ExpenseRecord) {
    setEditError("");
    setEditingExpense(expense);
    setEditCategory(expense.category);
    setEditAmount(String(expense.amount));
    setEditDate(expense.expense_date.slice(0, 10));
    setEditDescription(expense.description ?? "");
  }

  async function saveExpenseEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingExpense) return;
    const parsedAmount = Number(editAmount);
    if (!Number.isFinite(parsedAmount) || parsedAmount <= 0) {
      setEditError("Enter a valid positive expense amount.");
      return;
    }
    setSavingEdit(true);
    setEditError("");
    try {
      const body: ExpenseUpdateInput = {
        category: editCategory.trim(),
        amount: parsedAmount,
        expense_date: editDate,
        description: editDescription.trim() || null,
      };
      await api<ExpenseRecord>(`/analytics/expenses/${editingExpense.id}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      setEditingExpense(null);
      toast.success("Updated expense.");
      await loadExpenses();
    } catch (reason: unknown) {
      setEditError(
        reason instanceof Error ? reason.message : "Could not update expense",
      );
    } finally {
      setSavingEdit(false);
    }
  }

  async function confirmDeleteExpense() {
    if (!deletingExpense) return;
    setDeletingBusy(true);
    setError("");
    try {
      await api<void>(`/analytics/expenses/${deletingExpense.id}`, {
        method: "DELETE",
      });
      setDeletingExpense(null);
      toast.success("Deleted expense.");
      await loadExpenses();
    } catch (reason: unknown) {
      setError(
        reason instanceof Error ? reason.message : "Could not delete expense",
      );
    } finally {
      setDeletingBusy(false);
    }
  }

  const monthlyData = useMemo(
    () =>
      (data?.monthly ?? []).slice(-12).map((item) => ({
        ...item,
        label: new Intl.DateTimeFormat(undefined, {
          month: "short",
          year: "2-digit",
        }).format(new Date(item.year, item.month - 1, 1)),
      })),
    [data?.monthly],
  );
  const categoryTotal = (data?.categories ?? []).reduce(
    (total, item) => total + item.total_amount,
    0,
  );
  const monthlyAverage =
    data && data.monthly.length
      ? data.monthly.reduce((total, item) => total + item.total_amount, 0) /
        data.monthly.length
      : 0;

  const expenseCategories = useMemo(() => {
    const unique = Array.from(
      new Set((data?.expenses ?? []).map((item) => item.category)),
    ).sort();
    return [
      { value: "all", label: "All categories" },
      ...unique.map((cat) => ({ value: cat, label: cat })),
    ];
  }, [data?.expenses]);

  const filteredExpenses = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return (data?.expenses ?? []).filter((item) => {
      if (categoryFilter !== "all" && item.category !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      return (
        item.category.toLowerCase().includes(q) ||
        (item.description ?? "").toLowerCase().includes(q)
      );
    });
  }, [data?.expenses, searchQuery, categoryFilter]);

  if (!activeVehicle) {
    return (
      <div className="page-stack">
        <PageHeader
          eyebrow="EXPENSES"
          title="A clearer view of your spend."
          description="Select a vehicle to explore service costs and trends."
        />
        <Panel>
          <EmptyState
            icon={CircleDollarSign}
            title="Choose a vehicle first"
            description="Expense insights are grouped by vehicle so your totals stay meaningful."
          />
        </Panel>
      </div>
    );
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow={activeVehicle.vehicle_name}
        title="A clearer view of your spend."
        description="Understand the expenses recorded for this vehicle over time."
        action={
          <button
            className="button primary"
            type="button"
            onClick={() => setFormOpen((open) => !open)}
          >
            <Plus size={16} /> {formOpen ? "Close form" : "Add expense"}
          </button>
        }
      />
      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      {formOpen && (
        <Panel
          title="Record an expense"
          subtitle="Add fuel, parts, insurance, or maintenance costs directly"
        >
          <form className="form-grid" onSubmit={(e) => void saveExpense(e)}>
            <label className="field" htmlFor="expense-category">
              <span>Category</span>
              <input
                id="expense-category"
                name="category"
                type="text"
                required
                maxLength={100}
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="e.g. Fuel, Brakes, Insurance"
              />
            </label>
            <label className="field" htmlFor="expense-amount">
              <span>Amount</span>
              <input
                id="expense-amount"
                name="amount"
                type="number"
                required
                min="0.01"
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="e.g. 2500"
              />
            </label>
            <label className="field" htmlFor="expense-date">
              <span>Date</span>
              <input
                id="expense-date"
                name="expense_date"
                type="date"
                required
                value={expenseDate}
                onChange={(e) => setExpenseDate(e.target.value)}
              />
            </label>
            <label className="field" htmlFor="expense-description">
              <span>Description</span>
              <input
                id="expense-description"
                name="description"
                type="text"
                maxLength={500}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Optional note"
              />
            </label>
            <div className="form-actions">
              <button
                className="button ghost"
                type="button"
                onClick={() => setFormOpen(false)}
              >
                Cancel
              </button>
              <button className="button primary" type="submit" disabled={saving}>
                {saving ? "Saving..." : "Save expense"}
              </button>
            </div>
          </form>
        </Panel>
      )}

      {loading ? (
        <DashboardSkeleton />
      ) : (
        <>
          <section className="stat-grid">
            <StatCard
              label="Total recorded spend"
              value={formatAmount(data?.summary.total_expenses ?? 0)}
              detail={`${data?.summary.total_transactions ?? 0} ${(data?.summary.total_transactions ?? 0) === 1 ? "transaction" : "transactions"}`}
              icon={CircleDollarSign}
              tone="green"
            />
            <StatCard
              label="Average transaction"
              value={formatAmount(data?.summary.average_expense ?? 0)}
              detail="Across recorded expenses"
              icon={ArrowUpRight}
              tone="blue"
            />
            <StatCard
              label="Monthly average"
              value={formatAmount(monthlyAverage)}
              detail={`${data?.monthly.length ?? 0} ${(data?.monthly.length ?? 0) === 1 ? "month" : "months"} with activity`}
              icon={ArrowDownRight}
              tone="orange"
            />
            <StatCard
              label="Categories"
              value={String(data?.categories.length ?? 0)}
              detail={`${formatAmount(categoryTotal)} total`}
              icon={CircleDollarSign}
              tone="purple"
            />
          </section>

          <section className="dashboard-grid expense-grid">
            <Panel
              title="Monthly spending"
              subtitle="Recorded totals by month"
              className="chart-panel"
            >
              {monthlyData.length ? (
                <div className="chart-wrap tall">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={monthlyData} barSize={24}>
                      <CartesianGrid
                        vertical={false}
                        stroke="#dfe5ed"
                        strokeDasharray="4 5"
                      />
                      <XAxis
                        dataKey="label"
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#64748b", fontSize: 11 }}
                        dy={10}
                      />
                      <YAxis
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#64748b", fontSize: 11 }}
                        tickFormatter={(value: number) =>
                          value >= 1000
                            ? `${Math.round(value / 1000)}k`
                            : String(value)
                        }
                        width={38}
                      />
                      <Tooltip
                        formatter={(value) => [formatAmount(Number(value)), "Spend"]}
                      />
                      <Bar
                        dataKey="total_amount"
                        fill="#d9481f"
                        radius={[6, 6, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={CircleDollarSign}
                  title="No monthly totals yet"
                  description="Expense records will appear here as they are added from invoices."
                />
              )}
            </Panel>

            <Panel
              title="By category"
              subtitle="How recorded spend is distributed"
            >
              {data?.categories.length ? (
                <>
                  <div className="donut-wrap">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={data.categories}
                          dataKey="total_amount"
                          nameKey="category"
                          innerRadius={66}
                          outerRadius={94}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {data.categories.map((item, index) => (
                            <Cell
                              key={item.category}
                              fill={chartColors[index % chartColors.length]}
                            />
                          ))}
                        </Pie>
                        <Tooltip
                          formatter={(value) => [formatAmount(Number(value)), "Spend"]}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                    <div className="donut-center">
                      <strong>{formatAmount(categoryTotal)}</strong>
                      <small>total</small>
                    </div>
                  </div>
                  <div className="legend-list">
                    {data.categories.map((item, index) => (
                      <div className="legend-row" key={item.category}>
                        <span
                          className="legend-dot"
                          style={{
                            backgroundColor:
                              chartColors[index % chartColors.length],
                          }}
                        />
                        <span>{item.category}</span>
                        <strong>{formatAmount(item.total_amount)}</strong>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <EmptyState
                  icon={CircleDollarSign}
                  title="No category data"
                  description="Recorded expense categories will show up here."
                />
              )}
            </Panel>
          </section>

          <section className="dashboard-grid lower-grid">
            <Panel
              title="Service type"
              subtitle="Costs linked to service records"
            >
              {data?.services.length ? (
                <div className="service-cost-list">
                  {data.services.map((item) => (
                    <div className="service-cost-row" key={item.service_type}>
                      <span>
                        <strong>{item.service_type}</strong>
                        <small>{item.transaction_count} recorded</small>
                      </span>
                      <div className="service-cost-track">
                        <span
                          style={{
                            width: `${Math.min(
                              100,
                              (item.total_amount /
                                Math.max(
                                  ...data.services.map(
                                    (service) => service.total_amount,
                                  ),
                                )) *
                                100,
                            )}%`,
                          }}
                        />
                      </div>
                      <b>{formatAmount(item.total_amount)}</b>
                    </div>
                  ))}
                </div>
              ) : (
                <EmptyState
                  icon={CircleDollarSign}
                  title="No service-linked costs"
                  description="Costs connected to service records will be grouped here."
                />
              )}
            </Panel>

            <Panel title="Yearly totals" subtitle="Recorded spend by year">
              {data?.yearly.length ? (
                <div className="year-list">
                  {data.yearly
                    .slice()
                    .sort((left, right) => right.year - left.year)
                    .map((item) => (
                      <div className="year-row" key={item.year}>
                        <span>{item.year}</span>
                        <strong>{formatAmount(item.total_amount)}</strong>
                      </div>
                    ))}
                </div>
              ) : (
                <EmptyState
                  icon={CircleDollarSign}
                  title="No yearly totals yet"
                  description="Once expense activity is recorded, annual totals will appear here."
                />
              )}
            </Panel>
          </section>

          {data?.comparison.length ? (
            <Panel
              title="Your vehicles"
              subtitle="Expense comparison across your garage"
              className="comparison-panel"
            >
              <div className="comparison-grid">
                {data.comparison.map((item) => {
                  const vehicleName =
                    vehicles.find((vehicle) => vehicle.id === item.vehicle_id)
                      ?.vehicle_name ?? item.vehicle_name;
                  const maxSpend = Math.max(
                    ...data.comparison.map((vehicle) => vehicle.total_expenses),
                    1,
                  );
                  return (
                    <div className="comparison-row" key={item.vehicle_id}>
                      <div className="comparison-label">
                        <span>{vehicleName}</span>
                        <strong>{formatAmount(item.total_expenses)}</strong>
                      </div>
                      <div className="comparison-track">
                        <span
                          style={{
                            width: `${(item.total_expenses / maxSpend) * 100}%`,
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </Panel>
          ) : null}
          {data?.expenses.length ? (
            <Panel
              title="Recorded expenses"
              subtitle="All logged expenses for this vehicle"
            >
              <SearchFilterBar
                query={searchQuery}
                onQueryChange={setSearchQuery}
                placeholder="Search category or description..."
                filterValue={categoryFilter}
                onFilterChange={setCategoryFilter}
                filterLabel="Filter by category"
                filterOptions={expenseCategories}
                resultCount={`${filteredExpenses.length} of ${data.expenses.length}`}
              />
              {filteredExpenses.length ? (
                <div className="table-scroll">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Category</th>
                        <th>Source</th>
                        <th>Date</th>
                        <th>Amount</th>
                        <th aria-label="Actions" />
                      </tr>
                    </thead>
                    <tbody>
                      {filteredExpenses.map((expense) => {
                        const sourceLabel = expense.service_record_id
                          ? "Service"
                          : expense.document_id
                            ? "Document"
                            : "Manual";
                        return (
                          <tr key={expense.id}>
                            <td>
                              <strong>{expense.category}</strong>
                              {expense.description && (
                                <small>{expense.description}</small>
                              )}
                            </td>
                            <td>
                              <span className="expense-source-pill">{sourceLabel}</span>
                            </td>
                            <td>{formatDate(expense.expense_date)}</td>
                            <td>{formatAmount(expense.amount)}</td>
                            <td>
                              <div className="table-actions">
                                <button
                                  type="button"
                                  className="icon-button subtle"
                                  aria-label={`Edit ${expense.category} expense`}
                                  onClick={() => openEditExpense(expense)}
                                >
                                  <Pencil size={15} />
                                </button>
                                <button
                                  type="button"
                                  className="icon-button subtle danger"
                                  aria-label={`Delete ${expense.category} expense`}
                                  onClick={() => setDeletingExpense(expense)}
                                >
                                  <Trash2 size={15} />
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
                  icon={CircleDollarSign}
                  title="No matching expenses"
                  description="Try clearing your search or category filter."
                  action={
                    <button
                      className="button secondary"
                      onClick={() => {
                        setSearchQuery("");
                        setCategoryFilter("all");
                      }}
                    >
                      Reset filters
                    </button>
                  }
                />
              )}
            </Panel>
          ) : null}

          <p className="footnote">
            The current expense records do not store currency or refund details;
            totals are shown as recorded and should only be compared when they
            share a currency.
          </p>
        </>
      )}

      {editingExpense && (
        <Modal
          title="Edit expense"
          onClose={() => {
            setEditError("");
            setEditingExpense(null);
          }}
        >
          <form className="form-stack" onSubmit={(e) => void saveExpenseEdit(e)}>
            {editError && (
              <ErrorBanner
                message={editError}
                onDismiss={() => setEditError("")}
              />
            )}
            <label className="field" htmlFor="edit-expense-category">
              <span>Category</span>
              <input
                id="edit-expense-category"
                name="category"
                type="text"
                required
                maxLength={100}
                value={editCategory}
                onChange={(e) => setEditCategory(e.target.value)}
              />
            </label>
            <div className="form-grid two">
              <label className="field" htmlFor="edit-expense-amount">
                <span>Amount</span>
                <input
                  id="edit-expense-amount"
                  name="amount"
                  type="number"
                  required
                  min="0.01"
                  step="0.01"
                  value={editAmount}
                  onChange={(e) => setEditAmount(e.target.value)}
                />
              </label>
              <label className="field" htmlFor="edit-expense-date">
                <span>Date</span>
                <input
                  id="edit-expense-date"
                  name="expense_date"
                  type="date"
                  required
                  value={editDate}
                  onChange={(e) => setEditDate(e.target.value)}
                />
              </label>
            </div>
            <label className="field" htmlFor="edit-expense-description">
              <span>Description</span>
              <input
                id="edit-expense-description"
                name="description"
                type="text"
                maxLength={500}
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
              />
            </label>
            <div className="form-actions">
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setEditError("");
                  setEditingExpense(null);
                }}
              >
                <X size={16} /> Cancel
              </button>
              <button className="button primary" disabled={savingEdit}>
                {savingEdit ? "Saving..." : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {deletingExpense && (
        <ConfirmModal
          title={`Delete ${deletingExpense.category} expense?`}
          message={`This will permanently remove the ${formatAmount(deletingExpense.amount)} expense recorded on ${formatDate(deletingExpense.expense_date)}.`}
          confirmLabel="Delete expense"
          busy={deletingBusy}
          onConfirm={() => void confirmDeleteExpense()}
          onCancel={() => setDeletingExpense(null)}
        />
      )}
    </div>
  );
}
