"""Generic admin data browser API — schema introspection + CRUD for all models."""
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import inspect, select, func, or_, String, Text, cast
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_admin_user
from app.models.database import Base, get_db
from app.models.user import User

# Import all models so Base.registry is populated
import app.models  # noqa: F401

router = APIRouter(prefix="/admin/data", tags=["admin-data"])

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Build table_name -> Model class mapping from Base registry
_MODEL_MAP: dict[str, type] = {}
for mapper in Base.registry.mappers:
    cls = mapper.class_
    if hasattr(cls, "__tablename__"):
        _MODEL_MAP[cls.__tablename__] = cls


def _get_model(table_name: str) -> type:
    model = _MODEL_MAP.get(table_name)
    if model is None:
        raise HTTPException(status_code=404, detail=f"Table '{table_name}' not found")
    return model


def _sqla_type_to_frontend(col) -> str:
    """Map a SQLAlchemy column type to a frontend type string."""
    from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID, TIMESTAMP
    from sqlalchemy import Integer, Float, Numeric, Boolean, Text as SAText, DateTime

    col_type = col.type
    # Check dialect-specific types first
    if isinstance(col_type, JSONB):
        return "json"
    if isinstance(col_type, PG_UUID):
        return "uuid"
    if isinstance(col_type, TIMESTAMP) or isinstance(col_type, DateTime):
        return "datetime"
    if isinstance(col_type, Boolean):
        return "boolean"
    if isinstance(col_type, (Integer, Float, Numeric)):
        return "number"
    if isinstance(col_type, SAText):
        return "text"
    # pgvector or other unknown types
    type_str = str(col_type).lower()
    if "vector" in type_str:
        return "vector"
    return "string"


def _get_table_schema(model: type) -> list[dict]:
    """Get column schema for a model."""
    mapper = inspect(model)
    columns = []
    for col in mapper.columns:
        fk = None
        if col.foreign_keys:
            fk = str(list(col.foreign_keys)[0].target_fullname)
        columns.append({
            "name": col.key,
            "type": _sqla_type_to_frontend(col),
            "is_primary_key": col.primary_key,
            "is_nullable": col.nullable,
            "has_default": col.default is not None or col.server_default is not None,
            "foreign_key": fk,
        })
    return columns


def _serialize_value(val: Any) -> Any:
    """Convert a Python value to JSON-safe representation."""
    if val is None:
        return None
    if isinstance(val, uuid.UUID):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, (dict, list)):
        return val
    if isinstance(val, bytes):
        return f"<binary {len(val)} bytes>"
    return val


def _serialize_row(row, columns: list[dict]) -> dict:
    """Serialize a model instance to a dict."""
    result = {}
    for col_info in columns:
        name = col_info["name"]
        val = getattr(row, name, None)
        if col_info["type"] == "vector":
            # Show vector dimension count instead of raw data
            if val is not None:
                try:
                    result[name] = f"<vector dim={len(val)}>"
                except (TypeError, AttributeError):
                    result[name] = "<vector>"
            else:
                result[name] = None
        else:
            result[name] = _serialize_value(val)
    return result


def _parse_value(val: Any, col_type: str, col) -> Any:
    """Parse an incoming JSON value into the appropriate Python type."""
    if val is None:
        return None
    if col_type == "uuid":
        return uuid.UUID(val) if isinstance(val, str) else val
    if col_type == "datetime":
        if isinstance(val, str):
            # Handle ISO format
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        return val
    if col_type == "boolean":
        return bool(val)
    if col_type == "number":
        from sqlalchemy import Integer, Float
        if isinstance(col.type, Integer):
            return int(val)
        return float(val)
    if col_type == "json":
        return val  # Already parsed from JSON body
    if col_type == "vector":
        raise HTTPException(status_code=400, detail="Vector columns cannot be edited")
    return str(val) if val is not None else val


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/tables")
async def list_tables(
    _admin: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """List all tables with schema and record counts."""
    tables = []
    for table_name, model in sorted(_MODEL_MAP.items()):
        count_result = await session.execute(
            select(func.count()).select_from(model)
        )
        count = count_result.scalar() or 0
        tables.append({
            "name": table_name,
            "count": count,
            "columns": _get_table_schema(model),
        })
    return {"tables": tables}


@router.get("/{table_name}/records")
async def list_records(
    table_name: str,
    search: str = Query("", description="Search keyword"),
    sort_by: str = Query("id", description="Column to sort by"),
    sort_order: str = Query("desc", description="asc or desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """List records with pagination, search, and sorting."""
    model = _get_model(table_name)
    columns = _get_table_schema(model)
    mapper = inspect(model)

    # Base query
    query = select(model)

    # Search: ILIKE on string/text columns
    if search.strip():
        conditions = []
        for col in mapper.columns:
            frontend_type = _sqla_type_to_frontend(col)
            if frontend_type in ("string", "text", "uuid"):
                if frontend_type == "uuid":
                    conditions.append(cast(col, String).ilike(f"%{search}%"))
                else:
                    conditions.append(col.ilike(f"%{search}%"))
        if conditions:
            query = query.where(or_(*conditions))

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await session.execute(count_query)).scalar() or 0

    # Sort
    sort_col = getattr(model, sort_by, None)
    if sort_col is not None:
        if sort_order == "asc":
            query = query.order_by(sort_col.asc())
        else:
            query = query.order_by(sort_col.desc())
    else:
        # Fallback to id desc
        if hasattr(model, "id"):
            query = query.order_by(model.id.desc())

    # Paginate
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await session.execute(query)
    rows = result.scalars().all()

    return {
        "records": [_serialize_row(row, columns) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "columns": columns,
    }


@router.get("/{table_name}/records/{record_id}")
async def get_record(
    table_name: str,
    record_id: str,
    _admin: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """Get a single record by ID."""
    model = _get_model(table_name)
    columns = _get_table_schema(model)

    try:
        pk = uuid.UUID(record_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID format")

    result = await session.execute(select(model).where(model.id == pk))
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Record not found")

    return {"record": _serialize_row(row, columns), "columns": columns}


class RecordData(BaseModel):
    data: dict[str, Any]


@router.post("/{table_name}/records")
async def create_record(
    table_name: str,
    body: RecordData,
    _admin: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """Create a new record."""
    model = _get_model(table_name)
    columns = _get_table_schema(model)
    col_map = {c["name"]: c for c in columns}

    instance = model()
    for key, val in body.data.items():
        col_info = col_map.get(key)
        if col_info is None:
            continue
        if col_info["type"] == "vector":
            continue
        mapper = inspect(model)
        col = mapper.columns[key]
        parsed = _parse_value(val, col_info["type"], col)
        setattr(instance, key, parsed)

    session.add(instance)
    try:
        await session.commit()
        await session.refresh(instance)
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return {"record": _serialize_row(instance, columns)}


@router.put("/{table_name}/records/{record_id}")
async def update_record(
    table_name: str,
    record_id: str,
    body: RecordData,
    _admin: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """Update an existing record."""
    model = _get_model(table_name)
    columns = _get_table_schema(model)
    col_map = {c["name"]: c for c in columns}

    try:
        pk = uuid.UUID(record_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID format")

    result = await session.execute(select(model).where(model.id == pk))
    instance = result.scalar_one_or_none()
    if instance is None:
        raise HTTPException(status_code=404, detail="Record not found")

    mapper_obj = inspect(model)
    for key, val in body.data.items():
        col_info = col_map.get(key)
        if col_info is None:
            continue
        if col_info["is_primary_key"]:
            continue  # Don't update PK
        if col_info["type"] == "vector":
            continue
        col = mapper_obj.columns[key]
        parsed = _parse_value(val, col_info["type"], col)
        setattr(instance, key, parsed)

    try:
        await session.commit()
        await session.refresh(instance)
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return {"record": _serialize_row(instance, columns)}


@router.delete("/{table_name}/records/{record_id}")
async def delete_record(
    table_name: str,
    record_id: str,
    _admin: User = Depends(get_current_admin_user),
    session: AsyncSession = Depends(get_db),
):
    """Delete a record by ID."""
    model = _get_model(table_name)

    try:
        pk = uuid.UUID(record_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID format")

    result = await session.execute(select(model).where(model.id == pk))
    instance = result.scalar_one_or_none()
    if instance is None:
        raise HTTPException(status_code=404, detail="Record not found")

    await session.delete(instance)
    try:
        await session.commit()
    except Exception as e:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return {"deleted": True, "id": record_id}
