from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any, Optional

async def calculate_monthly_revenue(property_id: str, tenant_id: str, month: int, year: int, db_session=None) -> Decimal:
    """
    Calculates revenue for a specific month in the property's local timezone.
    """
    if db_session is None:
        return Decimal('0.00')

    from sqlalchemy import text

    query = text("""
        SELECT COALESCE(SUM(r.total_amount), 0) as total
        FROM reservations r
        JOIN properties p
          ON p.id = r.property_id
         AND p.tenant_id = r.tenant_id
        WHERE r.property_id = :property_id
          AND r.tenant_id = :tenant_id
          AND EXTRACT(MONTH FROM (r.check_in_date AT TIME ZONE p.timezone)) = :month
          AND EXTRACT(YEAR FROM (r.check_in_date AT TIME ZONE p.timezone)) = :year
    """)

    result = await db_session.execute(query, {
        "property_id": property_id,
        "tenant_id": tenant_id,
        "month": month,
        "year": year,
    })
    total = result.scalar()
    return Decimal(str(total or "0.00"))

async def calculate_total_revenue(
    property_id: str,
    tenant_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Aggregates revenue from database.
    """
    try:
        from app.core.database_pool import DatabasePool
        from sqlalchemy import text

        db_pool = DatabasePool()
        await db_pool.initialize()

        if not db_pool.session_factory:
            raise Exception("Database pool not available")

        async with db_pool.get_session() as session:
            if month is not None and year is not None:
                query = text("""
                    SELECT 
                        r.property_id,
                        COALESCE(SUM(r.total_amount), 0) as total_revenue,
                        COUNT(*) as reservation_count
                    FROM reservations r
                    JOIN properties p
                      ON p.id = r.property_id
                     AND p.tenant_id = r.tenant_id
                    WHERE r.property_id = :property_id
                      AND r.tenant_id = :tenant_id
                      AND EXTRACT(MONTH FROM (r.check_in_date AT TIME ZONE p.timezone)) = :month
                      AND EXTRACT(YEAR FROM (r.check_in_date AT TIME ZONE p.timezone)) = :year
                    GROUP BY r.property_id
                """)
                params = {
                    "property_id": property_id,
                    "tenant_id": tenant_id,
                    "month": month,
                    "year": year,
                }
            else:
                query = text("""
                    SELECT 
                        property_id,
                        COALESCE(SUM(total_amount), 0) as total_revenue,
                        COUNT(*) as reservation_count
                    FROM reservations 
                    WHERE property_id = :property_id AND tenant_id = :tenant_id
                    GROUP BY property_id
                """)
                params = {"property_id": property_id, "tenant_id": tenant_id}

            result = await session.execute(query, params)
            row = result.fetchone()

            if row:
                total_revenue = Decimal(str(row.total_revenue)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                return {
                    "property_id": property_id,
                    "tenant_id": tenant_id,
                    "total": str(total_revenue),
                    "currency": "USD", 
                    "count": row.reservation_count
                }

            return {
                "property_id": property_id,
                "tenant_id": tenant_id,
                "total": "0.00",
                "currency": "USD",
                "count": 0
            }

    except Exception as e:
        print(f"Database error for {property_id} (tenant: {tenant_id}): {e}")
        raise
