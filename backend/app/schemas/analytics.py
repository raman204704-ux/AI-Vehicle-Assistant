from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class ExpenseCreate(BaseModel):
    category: str = Field(min_length=1, max_length=100)
    amount: float = Field(gt=0)
    expense_date: date
    description: str | None = Field(default=None, max_length=500)
    service_record_id: int | None = Field(default=None, gt=0)


class ExpenseUpdate(BaseModel):
    category: str | None = Field(default=None, min_length=1, max_length=100)
    amount: float | None = Field(default=None, gt=0)
    expense_date: date | None = None
    description: str | None = Field(default=None, max_length=500)


class ExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: int
    service_record_id: int | None
    document_id: int | None = None
    category: str
    amount: float
    expense_date: date
    description: str | None
    created_at: datetime | None


class ExpenseSummary(BaseModel):
    vehicle_id: int
    total_expenses: float
    total_transactions: int
    average_expense: float


class CategoryExpense(BaseModel):
    category: str
    total_amount: float
    transaction_count: int


class MonthlyExpense(BaseModel):
    year: int
    month: int
    total_amount: float


class YearlyExpense(BaseModel):
    year: int
    total_amount: float


class ServiceTypeExpense(BaseModel):
    service_type: str
    total_amount: float
    transaction_count: int


class VehicleExpenseComparison(BaseModel):
    vehicle_id: int
    vehicle_name: str
    total_expenses: float
