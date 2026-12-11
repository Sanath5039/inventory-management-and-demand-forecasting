from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.dependencies import get_current_active_user
from app.database import get_database
from app.schemas.auth import UserResponse
from app.schemas.dataset import (
    BulkSalesImportRequest,
    DatasetImportResult,
    DatasetStatusResponse,
    ExternalFactorBulkRequest,
    ExternalFactorCsvRequest,
    ExternalFactorInput,
    ExternalFactorResponse,
    SalesCsvImportRequest,
)
from app.services.dataset_service import dataset_service

router = APIRouter(prefix="/dataset", tags=["Dataset Updates & External Factors"])


@router.get(
    "/status",
    response_model=DatasetStatusResponse,
    summary="Get dataset freshness, update history, and forecast staleness status",
)
async def get_dataset_status(
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> DatasetStatusResponse:
    return await dataset_service.get_dataset_status(db)


@router.post(
    "/sales/import",
    response_model=DatasetImportResult,
    status_code=status.HTTP_201_CREATED,
    summary="Bulk import sales records (JSON) to keep dataset frequently updated",
)
async def import_sales_json(
    request: BulkSalesImportRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> DatasetImportResult:
    return await dataset_service.import_sales_records(
        db=db,
        records=request.records,
        adjust_stock=request.adjust_stock,
        source=request.source,
        triggered_by=current_user.email,
    )


@router.post(
    "/sales/import-csv",
    response_model=DatasetImportResult,
    status_code=status.HTTP_201_CREATED,
    summary="Import sales dataset from CSV payload",
)
async def import_sales_csv(
    request: SalesCsvImportRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> DatasetImportResult:
    parsed = dataset_service.parse_sales_csv(request.csv_text)
    return await dataset_service.import_sales_records(
        db=db,
        records=parsed,
        adjust_stock=request.adjust_stock,
        source=request.source,
        triggered_by=current_user.email,
    )


@router.get(
    "/factors",
    response_model=List[ExternalFactorResponse],
    summary="List external seasonality, trend, holiday, and promotion parameters",
)
async def list_external_factors(
    product_id: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> List[ExternalFactorResponse]:
    return await dataset_service.list_external_factors(
        db=db,
        product_id=product_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )


@router.post(
    "/factors",
    status_code=status.HTTP_201_CREATED,
    summary="Add or update an external seasonality/trend/promo parameter",
)
async def upsert_single_factor(
    factor: ExternalFactorInput,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> Dict[str, Any]:
    return await dataset_service.upsert_external_factors(
        db=db,
        factors=[factor],
        triggered_by=current_user.email,
    )


@router.post(
    "/factors/bulk",
    status_code=status.HTTP_201_CREATED,
    summary="Bulk upsert external seasonality/trend parameters",
)
async def upsert_bulk_factors(
    request: ExternalFactorBulkRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> Dict[str, Any]:
    return await dataset_service.upsert_external_factors(
        db=db,
        factors=request.factors,
        triggered_by=current_user.email,
    )


@router.post(
    "/factors/import-csv",
    status_code=status.HTTP_201_CREATED,
    summary="Import external seasonality/trend parameters from CSV text",
)
async def import_factors_csv(
    request: ExternalFactorCsvRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> Dict[str, Any]:
    parsed = dataset_service.parse_factors_csv(request.csv_text)
    return await dataset_service.upsert_external_factors(
        db=db,
        factors=parsed,
        triggered_by=current_user.email,
    )


@router.delete(
    "/factors/{factor_id}",
    summary="Delete an external factor entry",
)
async def delete_external_factor(
    factor_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserResponse = Depends(get_current_active_user),
) -> Dict[str, str]:
    return await dataset_service.delete_external_factor(db=db, factor_id=factor_id)
