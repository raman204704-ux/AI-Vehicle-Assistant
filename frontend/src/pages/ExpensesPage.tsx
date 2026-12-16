import { ArrowDownRight, ArrowUpRight, CircleDollarSign, Plus } from "lucide-react";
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
  type MonthlyExpense,
  type ServiceTypeExpense,
  type VehicleExpenseComparison,
  type Vehicle,
  type YearlyExpense,
} from "../api";
import { useVehicle } from "../components/AppShell";
import {
  DashboardSkeleton,
  EmptyState,
  ErrorBanner,
  formatAmount,
  formatDate,
  PageHeader,
  Panel,
  SearchFilterBar,
  StatCard,
} from "../components/Shared";
import { useToast } from "../components/Toast";

interface ExpenseData {
  summary: ExpenseSummary;
  categories: CategoryExpense[];
  monthly: MonthlyExpense[];
  yearly: YearlyExpense[];
  services: ServiceTypeExpense[];
  comparison: VehicleExpenseComparison[];
  expenses: ExpenseRecord[];
}

const chartColors = ["#2f805c", "#e7a64a", "#627fd2", "#a57ac7", "#53a6a1", "#e47e68"];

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
        api<Vehicle[]>("/vehicles/"),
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
    void loadExpenses();
  }, [loadExpenses]);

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
            <label className="field">
              <span>Category</span>
              <input
                type="text"
                required
                maxLength={100}
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="e.g. Fuel, Brakes, Insurance"
              />
            </label>
            <label className="field">
              <span>Amount</span>
              <input
                type="number"
                required
                min="0.01"
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="e.g. 2500"
              />
            </label>
            <label className="field">
              <span>Date</span>
              <input
                type="date"
                required
                value={expenseDate}
                onChange={(e) => setExpenseDate(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Description</span>
              <input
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
              detail={`${data?.summary.total_transactions ?? 0} transactions`}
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
              detail={`${data?.monthly.length ?? 0} months with activity`}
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
                        stroke="#e9eeeb"
                        strokeDasharray="4 5"
                      />
                      <XAxis
                        dataKey="label"
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#82908a", fontSize: 11 }}
                        dy={10}
                      />
                      <YAxis
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#82908a", fontSize: 11 }}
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
                        fill="#2f805c"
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
                        <th>Date</th>
                        <th>Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredExpenses.map((expense) => (
                        <tr key={expense.id}>
                          <td>
                            <strong>{expense.category}</strong>
                            {expense.description && (
                              <small>{expense.description}</small>
                            )}
                          </td>
                          <td>{formatDate(expense.expense_date)}</td>
                          <td>{formatAmount(expense.amount)}</td>
                        </tr>
                      ))}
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
    </div>
  );
}
