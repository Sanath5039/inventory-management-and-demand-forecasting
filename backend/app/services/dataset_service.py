import csv
import io
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
import pandas as pd

from app.schemas.dataset import (
    DatasetImportResult,
    DatasetStatusResponse,
    ExternalFactorInput,
    ExternalFactorResponse,
    SalesRecordImportItem,
)

logger = logging.getLogger("forecastflow.dataset")


class DatasetService:
    """Manages frequent dataset updates, CSV/JSON ingestion, and external seasonality/trend parameters."""

    @staticmethod
    def _normalize_date_str(raw: str) -> str:
        dt = pd.to_datetime(raw, errors="coerce")
        if pd.isna(dt):
            raise ValueError(f"Invalid date format: '{raw}'")
        return dt.strftime("%Y-%m-%d")

    @staticmethod
    def _parse_datetime(raw: str) -> datetime:
        dt = pd.to_datetime(raw, errors="coerce", utc=True)
        if pd.isna(dt):
            raise ValueError(f"Invalid datetime format: '{raw}'")
        return dt.to_pydatetime()

    async def upsert_external_factors(
        self,
        db: AsyncIOMotorDatabase,
        factors: List[ExternalFactorInput],
        triggered_by: str = "user",
    ) -> Dict[str, Any]:
        """Inserts or updates exogenous parameters (seasonality, trend, holiday, promo) by (date, product_id)."""
        now = datetime.now(timezone.utc)
        upserted = 0
        errors: List[str] = []

        for idx, item in enumerate(factors):
            try:
                norm_date = self._normalize_date_str(item.date)
                pid = item.product_id.strip() if item.product_id else None
                if pid and not ObjectId.is_valid(pid):
                    raise ValueError(f"Invalid product_id '{pid}'")

                doc = {
                    "date": norm_date,
                    "product_id": pid,
                    "seasonality_index": float(item.seasonality_index),
                    "seasonality_label": item.seasonality_label or "Normal",
                    "trend_factor": float(item.trend_factor),
                    "is_holiday": bool(item.is_holiday),
                    "is_promotion": bool(item.is_promotion),
                    "discount_pct": float(item.discount_pct),
                    "weather_index": float(item.weather_index),
                    "notes": item.notes,
                    "updated_at": now,
                }
                await db.external_factors.update_one(
                    {"date": norm_date, "product_id": pid},
                    {"$set": doc, "$setOnInsert": {"created_at": now}},
                    upsert=True,
                )
                upserted += 1
            except Exception as exc:
                errors.append(f"Row {idx + 1}: {exc}")

        if upserted > 0:
            await db.dataset_updates.insert_one({
                "update_type": "external_factors",
                "records_count": upserted,
                "triggered_by": triggered_by,
                "updated_at": now,
                "notes": f"Upserted {upserted} external seasonality/trend records",
            })

        return {
            "upserted": upserted,
            "errors": errors,
            "updated_at": now,
            "message": f"Saved {upserted} external parameter record(s).",
        }

    async def list_external_factors(
        self,
        db: AsyncIOMotorDatabase,
        product_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 200,
    ) -> List[ExternalFactorResponse]:
        query: Dict[str, Any] = {}
        if product_id:
            query["$or"] = [{"product_id": str(product_id)}, {"product_id": None}]
        if start_date or end_date:
            d_q: Dict[str, str] = {}
            if start_date:
                d_q["$gte"] = start_date
            if end_date:
                d_q["$lte"] = end_date
            query["date"] = d_q

        docs = await db.external_factors.find(query).sort("date", -1).limit(limit).to_list(length=limit)

        pids = [ObjectId(d["product_id"]) for d in docs if d.get("product_id") and ObjectId.is_valid(d["product_id"])]
        prod_map: Dict[str, str] = {}
        if pids:
            prods = await db.products.find({"_id": {"$in": pids}}, {"name": 1}).to_list(length=len(pids))
            prod_map = {str(p["_id"]): p.get("name", "Product") for p in prods}

        return [
            ExternalFactorResponse(
                id=str(d["_id"]),
                date=d["date"],
                product_id=d.get("product_id"),
                product_name=prod_map.get(d.get("product_id")) if d.get("product_id") else "All Products (Store-Wide)",
                seasonality_index=float(d.get("seasonality_index", 1.0)),
                seasonality_label=d.get("seasonality_label", "Normal"),
                trend_factor=float(d.get("trend_factor", 1.0)),
                is_holiday=bool(d.get("is_holiday", False)),
                is_promotion=bool(d.get("is_promotion", False)),
                discount_pct=float(d.get("discount_pct", 0.0)),
                weather_index=float(d.get("weather_index", 1.0)),
                notes=d.get("notes"),
                updated_at=d.get("updated_at"),
            )
            for d in docs
        ]

    async def delete_external_factor(self, db: AsyncIOMotorDatabase, factor_id: str) -> Dict[str, str]:
        if not ObjectId.is_valid(factor_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid factor ID.")
        res = await db.external_factors.delete_one({"_id": ObjectId(factor_id)})
        if res.deleted_count == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="External factor not found.")
        return {"status": "deleted", "id": factor_id}

    async def import_sales_records(
        self,
        db: AsyncIOMotorDatabase,
        records: List[SalesRecordImportItem],
        adjust_stock: bool = False,
        source: str = "dataset_upload",
        triggered_by: str = "user",
    ) -> DatasetImportResult:
        """Ingests bulk historical or live sales records to keep the ML dataset continuously updated."""
        now = datetime.now(timezone.utc)
        products = await db.products.find({}, {"_id": 1, "sku": 1, "name": 1, "selling_price": 1, "current_stock": 1}).to_list(length=5000)
        by_id = {str(p["_id"]): p for p in products}
        by_sku = {str(p.get("sku", "")).strip().upper(): p for p in products if p.get("sku")}

        inserted = 0
        skipped = 0
        errors: List[str] = []
        impacted_products = set()
        docs_to_insert: List[Dict[str, Any]] = []

        for idx, rec in enumerate(records):
            try:
                prod = None
                if rec.product_id and rec.product_id in by_id:
                    prod = by_id[rec.product_id]
                elif rec.product_sku:
                    prod = by_sku.get(rec.product_sku.strip().upper())

                if not prod:
                    skipped += 1
                    errors.append(f"Row {idx + 1}: Product not found (id={rec.product_id}, sku={rec.product_sku})")
                    continue

                sale_dt = self._parse_datetime(rec.sale_date)
                pid_str = str(prod["_id"])
                unit_p = float(rec.unit_price) if rec.unit_price is not None else float(prod.get("selling_price", 0.0))
                line_total = round(rec.quantity * unit_p, 2)

                docs_to_insert.append({
                    "items": [
                        {
                            "product_id": pid_str,
                            "product_sku": prod.get("sku"),
                            "product_name": prod.get("name"),
                            "quantity": int(rec.quantity),
                            "unit_price": unit_p,
                            "total_price": line_total,
                        }
                    ],
                    "total_amount": line_total,
                    "sale_date": sale_dt,
                    "notes": rec.notes or f"Imported via {source}",
                    "import_source": source,
                    "created_at": now,
                })
                impacted_products.add(pid_str)

                if adjust_stock:
                    prev_s = int(prod.get("current_stock", 0))
                    new_s = max(0, prev_s - int(rec.quantity))
                    prod["current_stock"] = new_s
                    await db.products.update_one(
                        {"_id": prod["_id"]},
                        {"$set": {"current_stock": new_s, "updated_at": now}},
                    )
                    await db.stock_movements.insert_one({
                        "product_id": pid_str,
                        "movement_type": "SALE",
                        "quantity": -int(rec.quantity),
                        "previous_stock": prev_s,
                        "new_stock": new_s,
                        "notes": f"Dataset import ({source})",
                        "created_at": now,
                    })

            except Exception as exc:
                skipped += 1
                errors.append(f"Row {idx + 1}: {exc}")

        if docs_to_insert:
            await db.sales.insert_many(docs_to_insert)
            inserted = len(docs_to_insert)

            await db.dataset_updates.insert_one({
                "update_type": "sales_import",
                "source": source,
                "records_count": inserted,
                "products_impacted": len(impacted_products),
                "triggered_by": triggered_by,
                "updated_at": now,
                "notes": f"Imported {inserted} sales records across {len(impacted_products)} products",
            })

        return DatasetImportResult(
            inserted_records=inserted,
            skipped_records=skipped,
            products_updated=len(impacted_products),
            errors=errors[:20],
            updated_at=now,
            message=f"Successfully ingested {inserted} sales record(s) across {len(impacted_products)} product(s).",
        )

    @staticmethod
    def parse_sales_csv(csv_text: str) -> List[SalesRecordImportItem]:
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if not reader.fieldnames:
            raise HTTPException(status_code=400, detail="CSV is empty or missing header row.")
        items: List[SalesRecordImportItem] = []
        for row in reader:
            norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
            sale_date = norm.get("sale_date") or norm.get("date")
            if not sale_date:
                continue
            qty_raw = norm.get("quantity") or norm.get("qty") or norm.get("demand")
            if not qty_raw:
                continue
            items.append(
                SalesRecordImportItem(
                    sale_date=sale_date,
                    product_id=norm.get("product_id") or None,
                    product_sku=norm.get("product_sku") or norm.get("sku") or None,
                    quantity=max(1, int(float(qty_raw))),
                    unit_price=float(norm["unit_price"]) if norm.get("unit_price") else None,
                    notes=norm.get("notes") or None,
                )
            )
        if not items:
            raise HTTPException(status_code=400, detail="No valid sales rows found in CSV.")
        return items

    @staticmethod
    def parse_factors_csv(csv_text: str) -> List[ExternalFactorInput]:
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if not reader.fieldnames:
            raise HTTPException(status_code=400, detail="CSV is empty or missing header row.")
        factors: List[ExternalFactorInput] = []
        for row in reader:
            norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
            if not norm.get("date"):
                continue
            factors.append(
                ExternalFactorInput(
                    date=norm["date"],
                    product_id=norm.get("product_id") or None,
                    seasonality_index=float(norm.get("seasonality_index") or 1.0),
                    seasonality_label=norm.get("seasonality_label") or "Normal",
                    trend_factor=float(norm.get("trend_factor") or 1.0),
                    is_holiday=str(norm.get("is_holiday", "")).lower() in ("1", "true", "yes"),
                    is_promotion=str(norm.get("is_promotion", "")).lower() in ("1", "true", "yes"),
                    discount_pct=float(norm.get("discount_pct") or 0.0),
                    weather_index=float(norm.get("weather_index") or 1.0),
                    notes=norm.get("notes") or None,
                )
            )
        if not factors:
            raise HTTPException(status_code=400, detail="No valid external factor rows found in CSV.")
        return factors

    async def get_dataset_status(self, db: AsyncIOMotorDatabase) -> DatasetStatusResponse:
        total_sales = await db.sales.count_documents({})
        earliest_doc = await db.sales.find_one({}, sort=[("sale_date", 1)], projection={"sale_date": 1})
        latest_doc = await db.sales.find_one({}, sort=[("sale_date", -1)], projection={"sale_date": 1})

        earliest_str = earliest_doc["sale_date"].strftime("%Y-%m-%d") if earliest_doc and earliest_doc.get("sale_date") else None
        latest_str = latest_doc["sale_date"].strftime("%Y-%m-%d") if latest_doc and latest_doc.get("sale_date") else None

        ext_count = await db.external_factors.count_documents({})
        active_prods = await db.products.find({"is_active": {"$ne": False}}, {"_id": 1}).to_list(length=5000)
        active_count = len(active_prods)

        recent_updates_docs = await db.dataset_updates.find({}).sort("updated_at", -1).limit(10).to_list(length=10)
        last_update_at = recent_updates_docs[0].get("updated_at") if recent_updates_docs else None

        latest_fc_agg = await db.forecasts.aggregate([
            {"$sort": {"generated_timestamp": -1, "created_at": -1}},
            {"$group": {"_id": "$product_id", "gen": {"$first": "$generated_timestamp"}}},
        ]).to_list(length=5000)
        fc_map = {str(r["_id"]): r.get("gen") for r in latest_fc_agg}

        stale_count = 0
        for p in active_prods:
            pid = str(p["_id"])
            gen_dt = fc_map.get(pid)
            if not gen_dt:
                stale_count += 1
            elif last_update_at and gen_dt.replace(tzinfo=timezone.utc) < last_update_at.replace(tzinfo=timezone.utc):
                stale_count += 1

        recent_updates = [
            {
                "id": str(u["_id"]),
                "update_type": u.get("update_type"),
                "source": u.get("source"),
                "records_count": u.get("records_count", 0),
                "triggered_by": u.get("triggered_by", "user"),
                "updated_at": u["updated_at"].isoformat() if u.get("updated_at") else None,
                "notes": u.get("notes"),
            }
            for u in recent_updates_docs
        ]

        return DatasetStatusResponse(
            total_sales_orders=total_sales,
            latest_sale_date=latest_str,
            earliest_sale_date=earliest_str,
            last_dataset_update_at=last_update_at,
            external_factors_count=ext_count,
            active_products_count=active_count,
            products_with_forecast=len(fc_map),
            stale_forecasts_count=stale_count,
            recent_updates=recent_updates,
        )


dataset_service = DatasetService()
