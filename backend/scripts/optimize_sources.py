"""Optimize data sources based on verified audit findings (2026-03-08).

Changes:
1. DISABLE Lobsters (both sources) - 15.2% pass rate, no unique signal, pure tech commentary
2. DISABLE Juejin hot:all and hot:ai - blog/tutorial platform, category feeds 0.6% pass rate
3. DISABLE Juejin category feeds if active (frontend/backend/devtools/ai) - 0% pass rate
4. ENABLE V2EX starter (创造者) - never collected, high-value indie dev/monetization content
5. ENABLE V2EX business (商业模式) - never collected, high-value business model discussions
"""
import asyncio
from app.config import settings
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text


async def optimize():
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as conn:
        print("=" * 70)
        print("  DATA SOURCE OPTIMIZATION (2026-03-08)")
        print("=" * 70)

        # 1. DISABLE Lobsters (both sources)
        r = await conn.execute(text("""
            UPDATE sources SET is_active = false
            WHERE platform = 'lobsters' AND is_active = true AND user_id IS NULL
            RETURNING name, identifier
        """))
        rows = r.fetchall()
        print(f"\n[1] Disabled {len(rows)} Lobsters sources:")
        for name, ident in rows:
            print(f"    - {name} [{ident}]")

        # 2. DISABLE Juejin hot:all and hot:ai
        r = await conn.execute(text("""
            UPDATE sources SET is_active = false
            WHERE platform = 'juejin' AND identifier IN ('hot:all', 'hot:ai')
            AND is_active = true AND user_id IS NULL
            RETURNING name, identifier
        """))
        rows = r.fetchall()
        print(f"\n[2] Disabled {len(rows)} Juejin hot sources:")
        for name, ident in rows:
            print(f"    - {name} [{ident}]")

        # 3. DISABLE Juejin category feeds if they exist and are active
        r = await conn.execute(text("""
            UPDATE sources SET is_active = false
            WHERE platform = 'juejin'
            AND (identifier LIKE 'cate:%' OR identifier IN ('frontend', 'backend', 'devtools', 'ai'))
            AND is_active = true AND user_id IS NULL
            RETURNING name, identifier
        """))
        rows = r.fetchall()
        if rows:
            print(f"\n[3] Disabled {len(rows)} Juejin category feed sources:")
            for name, ident in rows:
                print(f"    - {name} [{ident}]")
        else:
            print(f"\n[3] No active Juejin category feed sources found (already disabled or not seeded)")

        # 4. ENABLE V2EX starter (创造者)
        r = await conn.execute(text("""
            UPDATE sources SET is_active = true
            WHERE platform = 'v2ex' AND identifier = 'starter'
            AND is_active = false AND user_id IS NULL
            RETURNING name, identifier
        """))
        rows = r.fetchall()
        print(f"\n[4] Enabled {len(rows)} V2EX starter sources:")
        for name, ident in rows:
            print(f"    + {name} [{ident}]")

        # 5. ENABLE V2EX business (商业模式)
        r = await conn.execute(text("""
            UPDATE sources SET is_active = true
            WHERE platform = 'v2ex' AND identifier = 'business'
            AND is_active = false AND user_id IS NULL
            RETURNING name, identifier
        """))
        rows = r.fetchall()
        print(f"\n[5] Enabled {len(rows)} V2EX business sources:")
        for name, ident in rows:
            print(f"    + {name} [{ident}]")

        # Summary: show final state
        r = await conn.execute(text("""
            SELECT platform,
                   count(*) FILTER (WHERE is_active = true) as active,
                   count(*) FILTER (WHERE is_active = false) as disabled,
                   count(*) as total
            FROM sources
            WHERE user_id IS NULL
            GROUP BY platform
            ORDER BY active DESC
        """))
        stats = r.fetchall()
        print(f"\n{'=' * 70}")
        print(f"  FINAL SOURCE COUNTS")
        print(f"{'=' * 70}")
        print(f"  {'Platform':<20} {'Active':>8} {'Disabled':>10} {'Total':>8}")
        print(f"  {'-'*20} {'-'*8} {'-'*10} {'-'*8}")
        total_active = 0
        total_disabled = 0
        for platform, active, disabled, total in stats:
            print(f"  {platform:<20} {active:>8} {disabled:>10} {total:>8}")
            total_active += active
            total_disabled += disabled
        print(f"  {'-'*20} {'-'*8} {'-'*10} {'-'*8}")
        print(f"  {'TOTAL':<20} {total_active:>8} {total_disabled:>10} {total_active + total_disabled:>8}")

    await engine.dispose()
    print("\nDone. All changes committed.")


asyncio.run(optimize())
