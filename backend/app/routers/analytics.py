from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.connection import get_db
from app.models.expense import Expense
from app.models.service_record import ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.analytics import (
    CategoryExpense,
    ExpenseCreate,
    ExpenseResponse,
    ExpenseSummary,
    MonthlyExpense,
    ServiceTypeExpense,
    VehicleExpenseComparison,
    YearlyExpense,
)
from app.services.expense_analytics_service import (
    compare_vehicle_expenses,
    get_category_expenses,
    get_expense_summary,
    get_monthly_expenses,
    get_service_type_expenses,
    get_yearly_expenses,
)

router = APIRouter(
    prefix="/analytics",
    tags=["Expense Analytics"],
)


def verify_vehicle_ownership(
    vehicle_id: int,
    current_user: User,
    db: Session,
) -> None:
    vehicle = (
        db.query(Vehicle)
        .filter(
            Vehicle.id == vehicle_id,
            Vehicle.user_id == current_user.id,
        )
        .first()
    )
    if vehicle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found",
        )


@router.get(
    "/vehicles/{vehicle_id}/summary",
    response_model=ExpenseSummary,
)
def expense_summary(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExpenseSummary:
    verify_vehicle_ownership(vehicle_id, current_user, db)
    return get_expense_summary(db, vehicle_id)


@router.get(
    "/vehicles/{vehicle_id}/categories",
    response_model=list[CategoryExpense],
)
def category_expenses(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[CategoryExpense]:
    verify_vehicle_ownership(vehicle_id, current_user, db)
    return get_category_expenses(db, vehicle_id)


@router.get(
    "/vehicles/{vehicle_id}/monthly",
    response_model=list[MonthlyExpense],
)
def monthly_expenses(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MonthlyExpense]:
    verify_vehicle_ownership(vehicle_id, current_user, db)
    return get_monthly_expenses(db, vehicle_id)


@router.get(
    "/vehicles/{vehicle_id}/yearly",
    response_model=list[YearlyExpense],
)
def yearly_expenses(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[YearlyExpense]:
    verify_vehicle_ownership(vehicle_id, current_user, db)
    return get_yearly_expenses(db, vehicle_id)


@router.get(
    "/vehicles/{vehicle_id}/services",
    response_model=list[ServiceTypeExpense],
)
def service_expenses(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ServiceTypeExpense]:
    verify_vehicle_ownership(vehicle_id, current_user, db)
    return get_service_type_expenses(db, vehicle_id)


@router.get(
    "/expenses/comparison",
    response_model=list[VehicleExpenseComparison],
)
def vehicle_expense_comparison(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[VehicleExpenseComparison]:
    return compare_vehicle_expenses(db, current_user.id)


@router.post(
    "/vehicles/{vehicle_id}/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_vehicle_expense(
    vehicle_id: int,
    data: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Expense:
    verify_vehicle_ownership(vehicle_id, current_user, db)

    if data.service_record_id is not None:
        service_record = (
            db.query(ServiceRecord)
            .filter(
                ServiceRecord.id == data.service_record_id,
                ServiceRecord.vehicle_id == vehicle_id,
            )
            .first()
        )
        if service_record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service record not found for this vehicle",
            )

    expense = Expense(
        vehicle_id=vehicle_id,
        service_record_id=data.service_record_id,
        category=data.category.strip(),
        amount=data.amount,
        expense_date=data.expense_date,
        description=data.description.strip() if data.description else None,
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    return expense


@router.get(
    "/vehicles/{vehicle_id}/expenses",
    response_model=list[ExpenseResponse],
)
def list_vehicle_expenses(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Expense]:
    verify_vehicle_ownership(vehicle_id, current_user, db)
    return (
        db.query(Expense)
        .filter(Expense.vehicle_id == vehicle_id)
        .order_by(Expense.expense_date.desc(), Expense.id.desc())
        .all()
    )
