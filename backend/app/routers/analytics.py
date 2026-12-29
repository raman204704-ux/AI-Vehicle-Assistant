from fastapi import APIRouter, Depends, HTTPException, Response, status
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
    ExpenseUpdate,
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


def _get_user_expense(
    db: Session,
    expense_id: int,
    user_id: int,
) -> Expense:
    expense = (
        db.query(Expense)
        .join(Vehicle, Expense.vehicle_id == Vehicle.id)
        .filter(
            Expense.id == expense_id,
            Vehicle.user_id == user_id,
        )
        .first()
    )
    if expense is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense not found",
        )
    return expense


@router.patch(
    "/expenses/{expense_id}",
    response_model=ExpenseResponse,
)
def update_expense(
    expense_id: int,
    data: ExpenseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Expense:
    expense = _get_user_expense(db, expense_id, current_user.id)
    updates = data.model_dump(exclude_unset=True)
    if "category" in updates:
        if updates["category"] is None or not updates["category"].strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Category cannot be empty",
            )
        expense.category = updates["category"].strip()
    if "amount" in updates:
        if updates["amount"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Amount cannot be null",
            )
        expense.amount = updates["amount"]
    if "expense_date" in updates:
        if updates["expense_date"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Expense date cannot be null",
            )
        expense.expense_date = updates["expense_date"]
    if "description" in updates:
        desc = updates["description"]
        expense.description = desc.strip() if isinstance(desc, str) and desc.strip() else None

    db.commit()
    db.refresh(expense)
    return expense


@router.delete(
    "/expenses/{expense_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    expense = _get_user_expense(db, expense_id, current_user.id)
    db.delete(expense)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
