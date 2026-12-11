from typing import Dict, List
from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.dependencies import get_current_active_user
from app.database import get_database
from app.schemas.auth import UserResponse
from app.schemas.automation import (
    AutomationStatusResponse,
    MLRunLogResponse,
    MLScheduleCreate,
    MLScheduleResponse,
    MLScheduleUpdate,
)
from app.services.scheduler_service import scheduler_service

router = APIRouter(prefix="/automation", tags=["Automated ML Pipeline & Scheduling"])


@router.get(
    "/status",
    response_model=AutomationStatusResponse,
    summary="Get ML automation scheduler status and supported periodic cadences",
)
async def get_automation_status(
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> AutomationStatusResponse:
    return await scheduler_service.get_status(db)


@router.get(
    "/schedules",
    response_model=List[MLScheduleResponse],
    summary="List automated ML schedules (Monthly, Quarterly, Half-Yearly, Yearly)",
)
async def list_ml_schedules(
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> List[MLScheduleResponse]:
    return await scheduler_service.list_schedules(db)


@router.post(
    "/schedules",
    response_model=MLScheduleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an automated periodic ML pipeline schedule",
)
async def create_ml_schedule(
    payload: MLScheduleCreate,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> MLScheduleResponse:
    return await scheduler_service.create_schedule(db, payload)


@router.patch(
    "/schedules/{schedule_id}",
    response_model=MLScheduleResponse,
    summary="Update or toggle an automated ML pipeline schedule",
)
async def update_ml_schedule(
    schedule_id: str,
    payload: MLScheduleUpdate,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> MLScheduleResponse:
    return await scheduler_service.update_schedule(db, schedule_id, payload)


@router.delete(
    "/schedules/{schedule_id}",
    summary="Delete an automated ML schedule",
)
async def delete_ml_schedule(
    schedule_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> Dict[str, str]:
    return await scheduler_service.delete_schedule(db, schedule_id)


@router.post(
    "/schedules/{schedule_id}/run",
    response_model=MLRunLogResponse,
    summary="Immediately execute a scheduled ML pipeline run",
)
async def run_schedule_now(
    schedule_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> MLRunLogResponse:
    return await scheduler_service.execute_schedule(db, schedule_id, trigger_type="manual")


@router.get(
    "/runs",
    response_model=List[MLRunLogResponse],
    summary="List recent automated ML execution history logs",
)
async def list_automation_runs(
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> List[MLRunLogResponse]:
    return await scheduler_service.list_runs(db, limit=limit)
