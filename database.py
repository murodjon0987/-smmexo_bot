import os
import time
import asyncio
import logging
import aiosqlite
import config

DB_PATH = os.getenv("DB_PATH") or os.path.join(os.path.dirname(__file__), "bot.db")
USE_PG = bool(config.DATABASE_URL)

# SQLite sxemasi — `init_db()` (normal) va Postgres ishlamaganda zaxira
# sifatida ishlatiladi. Ikki joyda takrorlanmasin.
_SQLITE_SCHEMA = """
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        uzs_balance INTEGER DEFAULT 0,
        referred_by INTEGER DEFAULT NULL,
        referred_at INTEGER DEFAULT NULL,
        ref_bonus_paid INTEGER DEFAULT 0,
        ref_bonus_at INTEGER DEFAULT NULL,
        first_topup_at INTEGER DEFAULT NULL,
        created_at INTEGER
    );
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        jap_order_id INTEGER,
        service_id INTEGER,
        service_name TEXT,
        link TEXT,
        quantity INTEGER,
        uzs_paid INTEGER,
        status TEXT DEFAULT 'pending',
        created_at INTEGER
    );
    CREATE TABLE IF NOT EXISTS topups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount_uzs INTEGER,
        status TEXT DEFAULT 'pending',
        created_at INTEGER
    );
    CREATE TABLE IF NOT EXISTS vnum_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        provider_order_id INTEGER,
        network TEXT,
        network_name TEXT,
        country TEXT,
        phone TEXT,
        price_uzs INTEGER,
        status TEXT DEFAULT 'waiting',
        sms_code TEXT,
        created_at INTEGER
    );
"""

_pg_pool = None
_pg_lock: "asyncio.Lock | None" = None


def _fallback_to_sqlite(reason: str) -> None:
    """Postgres ishlamasa SQLite'ga o'tadi — bot butunlay o'lmasligi uchun.

    MUHIM: bu holatda ma'lumotlar vaqtinchalik (Render'da disk doimiy emas).
    Shuning uchun CRITICAL log yozamiz; admin buni darhol ko'rishi kerak.
    """
    global USE_PG, _pg_pool
    USE_PG = False
    _pg_pool = None
    logging.getLogger(__name__).critical(
        "POSTGRES ISHLAMADI (%s). Vaqtinchalik SQLite'ga o'tildi — "
        "ma'lumotlar SAQLANMAYDI! Render'da DATABASE_URL ni tekshiring.", reason
    )


async def _get_pool():
    """Ulanishlar hovuzini qaytaradi (bir marta yaratiladi).

    MUHIM: bir vaqtda bir nechta korutina chaqirsa (startup, auto-sync,
    web server), lock bo'lmasa HAR BIRI alohida pool yaratadi. Natijada
    Postgres ulanish limiti tugaydi va bot butunlay DB'ga murojaat qila
    olmaydi. Shuning uchun yaratishni lock bilan himoyalaymiz.

    Qayta urinish: Render'da Postgres bir necha soniya kechikib ishga
    tushishi mumkin — darhol o'lmaslik uchun 5 marta urinamiz.
    """
    global _pg_pool, _pg_lock
    if _pg_pool is not None:
        return _pg_pool
    if _pg_lock is None:
        _pg_lock = asyncio.Lock()
    async with _pg_lock:
        if _pg_pool is None:
            import asyncpg

            last_err = None
            for attempt in range(1, 6):
                try:
                    _pg_pool = await asyncio.wait_for(
                        asyncpg.create_pool(
                            config.DATABASE_URL, min_size=1, max_size=5
                        ),
                        timeout=10,
                    )
                    last_err = None
                    break
                except Exception as e:  # tarmoq, auth, DNS, timeout...
                    last_err = e
                    logging.getLogger(__name__).warning(
                        f"Postgres ulanish urinishi {attempt}/5 xato: {e}"
                    )
                    if attempt < 5:
                        await asyncio.sleep(min(2 ** attempt, 8))
            if last_err is not None:
                raise last_err
    return _pg_pool


async def init_db():
    if USE_PG:
        try:
            pool = await _get_pool()
        except Exception as e:
            # Postgres umuman ishlamadi — bot o'lmasligi uchun SQLite'ga o'tamiz.
            _fallback_to_sqlite(str(e))
            async with aiosqlite.connect(DB_PATH) as db:
                await db.executescript(_SQLITE_SCHEMA)
                try:
                    await db.execute("ALTER TABLE users ADD COLUMN referred_by INTEGER DEFAULT NULL")
                except Exception:
                    pass
                await db.commit()
            return
        async with pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    uzs_balance INTEGER DEFAULT 0,
                    referred_by BIGINT DEFAULT NULL,
                    created_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS orders (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    jap_order_id BIGINT,
                    service_id INTEGER,
                    service_name TEXT,
                    link TEXT,
                    quantity INTEGER,
                    uzs_paid INTEGER,
                    status TEXT DEFAULT 'pending',
                    created_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS topups (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    amount_uzs INTEGER,
                    status TEXT DEFAULT 'pending',
                    created_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS vnum_orders (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT,
                    provider_order_id BIGINT,
                    network TEXT,
                    network_name TEXT,
                    country TEXT,
                    phone TEXT,
                    price_uzs INTEGER,
                    status TEXT DEFAULT 'waiting',
                    sms_code TEXT,
                    created_at INTEGER
                );
            """)
            # MIGRATSIYA: eski bazada bu ustunlar bo'lmasligi mumkin.
            # `CREATE TABLE IF NOT EXISTS` mavjud jadvalni o'zgartirmaydi,
            # shuning uchun ustunlarni alohida qo'shamiz. Aks holda referal
            # kodi `column "..." does not exist` bilan yiqiladi.
            for _col_sql in (
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS referred_by BIGINT DEFAULT NULL",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS referred_at BIGINT DEFAULT NULL",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS ref_bonus_paid INTEGER DEFAULT 0",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS ref_bonus_at BIGINT DEFAULT NULL",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS first_topup_at BIGINT DEFAULT NULL",
            ):
                await conn.execute(_col_sql)
            # ESKI BAZA: referred_by bor, lekin referred_at yo'q — bu
            # foydalanuvchilar bonusni ESKI tizimda allaqachon olgan.
            # Ularni "bonus berilgan" deb belgilaymiz, aks holda yangi
            # tizim ularga QAYTA bonus berardi (ikki marta to'lov).
            await conn.execute(
                "UPDATE users SET ref_bonus_paid = 1 "
                "WHERE referred_by IS NOT NULL AND ref_bonus_paid = 0 "
                "AND referred_at IS NULL"
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(_SQLITE_SCHEMA)
        for _col_sql in (
            "ALTER TABLE users ADD COLUMN referred_by INTEGER DEFAULT NULL",
            "ALTER TABLE users ADD COLUMN referred_at INTEGER DEFAULT NULL",
            "ALTER TABLE users ADD COLUMN ref_bonus_paid INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN ref_bonus_at INTEGER DEFAULT NULL",
            "ALTER TABLE users ADD COLUMN first_topup_at INTEGER DEFAULT NULL",
        ):
            try:
                await db.execute(_col_sql)
            except Exception:
                pass  # ustun allaqachon bor
        # ESKI BAZA: referal bor, lekin referred_at yo'q — bonus eski
        # tizimda allaqachon berilgan. Qayta bermaslik uchun belgilaymiz.
        await db.execute(
            "UPDATE users SET ref_bonus_paid = 1 "
            "WHERE referred_by IS NOT NULL AND ref_bonus_paid = 0 "
            "AND referred_at IS NULL"
        )
        await db.commit()


async def get_or_create_user(user_id: int, username: str | None, full_name: str) -> dict:
    """Foydalanuvchini oladi yoki yaratadi — ATOMIK (race-safe).

    MUHIM: avval "SELECT -> yo'q bo'lsa INSERT" qilinardi. Ikki so'rov bir
    vaqtda kelsa (Telegram xabarni takrorlashi, /start + tugma, auto-sync)
    ikkalasi ham INSERT qilardi va biri `UniqueViolationError` bilan
    yiqilardi. Endi bitta atomik `INSERT ... ON CONFLICT DO UPDATE`.
    """
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (user_id, username, full_name, uzs_balance, created_at)
                VALUES ($1, $2, $3, 0, $4)
                ON CONFLICT (user_id) DO UPDATE
                    SET username = EXCLUDED.username,
                        full_name = EXCLUDED.full_name
                RETURNING *
                """,
                user_id, username or "", full_name, int(time.time()),
            )
        return dict(row)

    async with aiosqlite.connect(DB_PATH, timeout=30) as db:
        db.row_factory = aiosqlite.Row
        await db.execute(
            """
            INSERT INTO users (user_id, username, full_name, uzs_balance, created_at)
            VALUES (?, ?, ?, 0, ?)
            ON CONFLICT(user_id) DO UPDATE
                SET username = excluded.username,
                    full_name = excluded.full_name
            """,
            (user_id, username or "", full_name, int(time.time())),
        )
        await db.commit()
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
    return dict(row)


async def get_balance(user_id: int) -> int:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            val = await conn.fetchval("SELECT uzs_balance FROM users WHERE user_id = $1", user_id)
        return val if val is not None else 0

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT uzs_balance FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
    return row[0] if row else 0


async def add_balance(user_id: int, amount_uzs: int):
    # Manfiy summa bilan balansni "yechib" yuborishning oldini olamiz —
    # qaytarish/bonus faqat musbat bo'lishi mumkin.
    if amount_uzs <= 0:
        return
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET uzs_balance = uzs_balance + $1 WHERE user_id = $2",
                amount_uzs, user_id,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?",
            (amount_uzs, user_id),
        )
        await db.commit()


async def deduct_balance(user_id: int, amount_uzs: int) -> bool:
    # Manfiy summa = balansni OSHIRISH (uzs_balance - (-X)). Bunga yo'l qo'ymaymiz.
    if amount_uzs < 0:
        return False
    if amount_uzs == 0:
        return True
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            res = await conn.execute(
                "UPDATE users SET uzs_balance = uzs_balance - $1 WHERE user_id = $2 AND uzs_balance >= $1",
                amount_uzs, user_id,
            )
        return res.endswith("1")

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE users SET uzs_balance = uzs_balance - ? WHERE user_id = ? AND uzs_balance >= ?",
            (amount_uzs, user_id, amount_uzs),
        )
        await db.commit()
        return cur.rowcount > 0


async def create_order(
    user_id: int,
    jap_order_id: int,
    service_id: int,
    service_name: str,
    link: str,
    quantity: int,
    uzs_paid: int,
) -> int:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            oid = await conn.fetchval(
                """
                INSERT INTO orders (user_id, jap_order_id, service_id, service_name, link, quantity, uzs_paid, status, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, 'pending', $8)
                RETURNING id
                """,
                user_id, jap_order_id, service_id, service_name, link, quantity, uzs_paid, int(time.time()),
            )
        return oid

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO orders (user_id, jap_order_id, service_id, service_name, link, quantity, uzs_paid, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (user_id, jap_order_id, service_id, service_name, link, quantity, uzs_paid, int(time.time())),
        )
        await db.commit()
        return cur.lastrowid


async def get_user_orders(user_id: int, limit: int = 10) -> list[dict]:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM orders WHERE user_id = $1 ORDER BY id DESC LIMIT $2",
                user_id, limit,
            )
        return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def create_topup(user_id: int, amount_uzs: int) -> int:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            tid = await conn.fetchval(
                "INSERT INTO topups (user_id, amount_uzs, status, created_at) VALUES ($1, $2, 'pending', $3) RETURNING id",
                user_id, amount_uzs, int(time.time()),
            )
        return tid

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO topups (user_id, amount_uzs, status, created_at) VALUES (?, ?, 'pending', ?)",
            (user_id, amount_uzs, int(time.time())),
        )
        await db.commit()
        return cur.lastrowid


async def get_topup(topup_id: int) -> dict | None:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM topups WHERE id = $1", topup_id)
        return dict(row) if row else None

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM topups WHERE id = ?", (topup_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def set_topup_status(topup_id: int, status: str) -> bool:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            res = await conn.execute(
                "UPDATE topups SET status = $1 WHERE id = $2 AND status = 'pending'",
                status, topup_id,
            )
        return res.endswith("1")

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE topups SET status = ? WHERE id = ? AND status = 'pending'",
            (status, topup_id),
        )
        await db.commit()
        return cur.rowcount > 0


async def approve_topup(topup_id: int, amount_uzs: int) -> dict | None:
    """Topupni atomik tasdiqlaydi: statusni 'approved' qiladi va balansga qo'shadi.

    Faqat status 'pending' bo'lsa ishlaydi — bir chek ikki marta
    tasdiqlanmaydi (double-credit himoyasi). Muvaffaqiyatli bo'lsa
    {"user_id": ..., "first_topup": bool} qaytaradi, aks holda None.

    `first_topup` — bu foydalanuvchining BIRINCHI tasdiqlangan to'lovi.
    Referal bonusi faqat shu holatda beriladi.
    """
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """
                    UPDATE topups SET status = 'approved', amount_uzs = $1
                    WHERE id = $2 AND status = 'pending'
                    RETURNING user_id
                    """,
                    amount_uzs, topup_id,
                )
                if not row:
                    return None
                uid = row["user_id"]
                await conn.execute(
                    "UPDATE users SET uzs_balance = uzs_balance + $1 WHERE user_id = $2",
                    amount_uzs, uid,
                )
                # Atomik: birinchi to'lovmi? (faqat bir marta True bo'ladi)
                first = await conn.fetchrow(
                    """
                    UPDATE users SET first_topup_at = $1
                    WHERE user_id = $2 AND first_topup_at IS NULL
                    RETURNING user_id
                    """,
                    int(time.time()), uid,
                )
        return {"user_id": uid, "first_topup": bool(first)}

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            cur = await db.execute(
                "UPDATE topups SET status = 'approved', amount_uzs = ? WHERE id = ? AND status = 'pending'",
                (amount_uzs, topup_id),
            )
            if cur.rowcount <= 0:
                await db.rollback()
                return None
            async with db.execute("SELECT user_id FROM topups WHERE id = ?", (topup_id,)) as c:
                row = await c.fetchone()
            if not row:
                await db.rollback()
                return None
            uid = row[0]
            await db.execute(
                "UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?",
                (amount_uzs, uid),
            )
            cur2 = await db.execute(
                "UPDATE users SET first_topup_at = ? WHERE user_id = ? AND first_topup_at IS NULL",
                (int(time.time()), uid),
            )
            first = cur2.rowcount > 0
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    return {"user_id": uid, "first_topup": first}


async def update_order_status(jap_order_id: int, status: str) -> None:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE orders SET status = $1 WHERE jap_order_id = $2",
                status, jap_order_id,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE orders SET status = ? WHERE jap_order_id = ?",
            (status, jap_order_id),
        )
        await db.commit()


async def get_order(jap_order_id: int) -> dict | None:
    """Buyurtma to'liq yozuvi (egalik tekshiruvi + admin ko'rigi uchun).

    DIQQAT: avval faqat `user_id, uzs_paid, status` olinardi. Shu sababli
    admin `/order` buyrug'i xizmat nomini va miqdorni KO'RSATOLMASDI
    ("Xizmat" bo'sh, "Miqdor None ta"). Endi butun qator qaytadi.
    """
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM orders WHERE jap_order_id = $1",
                jap_order_id,
            )
        return dict(row) if row else None

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM orders WHERE jap_order_id = ?",
            (jap_order_id,),
        ) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def refund_order_once(jap_order_id: int, user_id: int, amount_uzs: int) -> bool:
    """Buyurtma bekor bo'lganda pulni AYNAN BIR MARTA qaytaradi.

    Atomik: `pending` -> `canceled` o'tishi va balansga qo'shish bitta
    tranzaksiyada. Bot qayta ishga tushsa ham ikki marta qaytarilmaydi.
    """
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """
                    UPDATE orders SET status = 'canceled'
                    WHERE jap_order_id = $1 AND user_id = $2 AND status = 'pending'
                    RETURNING id
                    """,
                    jap_order_id, user_id,
                )
                if not row:
                    return False
                if amount_uzs > 0:
                    await conn.execute(
                        "UPDATE users SET uzs_balance = uzs_balance + $1 WHERE user_id = $2",
                        amount_uzs, user_id,
                    )
        return True

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            cur = await db.execute(
                "UPDATE orders SET status = 'canceled' WHERE jap_order_id = ? AND user_id = ? AND status = 'pending'",
                (jap_order_id, user_id),
            )
            if cur.rowcount <= 0:
                await db.rollback()
                return False
            if amount_uzs > 0:
                await db.execute(
                    "UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?",
                    (amount_uzs, user_id),
                )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    return True


async def get_pending_orders() -> list[dict]:
    """Bot qayta ishga tushganda kuzatishni davom ettirish uchun pending buyurtmalar."""
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT user_id, jap_order_id, service_name, quantity, uzs_paid
                FROM orders WHERE status = 'pending'
                ORDER BY id DESC LIMIT 200
                """
            )
        return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT user_id, jap_order_id, service_name, quantity, uzs_paid
            FROM orders WHERE status = 'pending'
            ORDER BY id DESC LIMIT 200
            """
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def create_vnum_order(
    user_id: int,
    provider_order_id: int,
    network: str,
    network_name: str,
    country: str,
    phone: str,
    price_uzs: int,
) -> int:
    """Virtual raqam buyurtmasini yozib qo'yadi (bot restart bo'lsa kuzatish uchun)."""
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            oid = await conn.fetchval(
                """
                INSERT INTO vnum_orders
                    (user_id, provider_order_id, network, network_name, country, phone, price_uzs, status, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, 'waiting', $8)
                RETURNING id
                """,
                user_id, provider_order_id, network, network_name, country, phone, price_uzs, int(time.time()),
            )
        return oid

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO vnum_orders
                (user_id, provider_order_id, network, network_name, country, phone, price_uzs, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'waiting', ?)
            """,
            (user_id, provider_order_id, network, network_name, country, phone, price_uzs, int(time.time())),
        )
        await db.commit()
        return cur.lastrowid


async def update_vnum_status(provider_order_id: int, status: str, sms_code: str | None = None) -> None:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE vnum_orders SET status = $1, sms_code = COALESCE($2, sms_code) WHERE provider_order_id = $3",
                status, sms_code, provider_order_id,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        if sms_code:
            await db.execute(
                "UPDATE vnum_orders SET status = ?, sms_code = ? WHERE provider_order_id = ?",
                (status, sms_code, provider_order_id),
            )
        else:
            await db.execute(
                "UPDATE vnum_orders SET status = ? WHERE provider_order_id = ?",
                (status, provider_order_id),
            )
        await db.commit()


async def get_vnum_order(provider_order_id: int) -> dict | None:
    """Raqam buyurtmasining egasi va narxini olish (qaytarish uchun)."""
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT user_id, price_uzs, status FROM vnum_orders WHERE provider_order_id = $1",
                provider_order_id,
            )
        return dict(row) if row else None

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, price_uzs, status FROM vnum_orders WHERE provider_order_id = ?",
            (provider_order_id,),
        ) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def refund_vnum_once(provider_order_id: int, user_id: int, amount_uzs: int) -> bool:
    """Virtual raqam uchun pulni AYNAN BIR MARTA qaytaradi (atomik)."""
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """
                    UPDATE vnum_orders SET status = 'refunded'
                    WHERE provider_order_id = $1 AND user_id = $2
                      AND status IN ('waiting', 'canceled')
                    RETURNING id
                    """,
                    provider_order_id, user_id,
                )
                if not row:
                    return False
                if amount_uzs > 0:
                    await conn.execute(
                        "UPDATE users SET uzs_balance = uzs_balance + $1 WHERE user_id = $2",
                        amount_uzs, user_id,
                    )
        return True

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            cur = await db.execute(
                """
                UPDATE vnum_orders SET status = 'refunded'
                WHERE provider_order_id = ? AND user_id = ?
                  AND status IN ('waiting', 'canceled')
                """,
                (provider_order_id, user_id),
            )
            if cur.rowcount <= 0:
                await db.rollback()
                return False
            if amount_uzs > 0:
                await db.execute(
                    "UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?",
                    (amount_uzs, user_id),
                )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    return True


async def get_pending_vnum_orders() -> list[dict]:
    """Bot restart bo'lganda SMS kuzatuvini tiklash uchun."""
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT user_id, provider_order_id, network, network_name, country, phone, price_uzs
                FROM vnum_orders WHERE status = 'waiting'
                ORDER BY id DESC LIMIT 100
                """
            )
        return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT user_id, provider_order_id, network, network_name, country, phone, price_uzs
            FROM vnum_orders WHERE status = 'waiting'
            ORDER BY id DESC LIMIT 100
            """
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def get_admin_stats() -> dict:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            users_count = await conn.fetchval("SELECT COUNT(*) FROM users")
            orders_count = await conn.fetchval("SELECT COUNT(*) FROM orders")
            total_topups = await conn.fetchval("SELECT COALESCE(SUM(amount_uzs), 0) FROM topups WHERE status = 'approved'")
            total_spent = await conn.fetchval("SELECT COALESCE(SUM(uzs_paid), 0) FROM orders")
        return {
            "users": users_count or 0,
            "orders": orders_count or 0,
            "uzs_topups": total_topups or 0,
            "uzs_spent": total_spent or 0,
        }

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as c1:
            users_count = (await c1.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM orders") as c2:
            orders_count = (await c2.fetchone())[0]
        async with db.execute("SELECT COALESCE(SUM(amount_uzs), 0) FROM topups WHERE status = 'approved'") as c3:
            total_topups = (await c3.fetchone())[0]
        async with db.execute("SELECT COALESCE(SUM(uzs_paid), 0) FROM orders") as c4:
            total_spent = (await c4.fetchone())[0]
    return {
        "users": users_count,
        "orders": orders_count,
        "uzs_topups": total_topups,
        "uzs_spent": total_spent,
    }


async def register_referral(user_id: int, referrer_id: int, bonus_uzs: int = 500) -> bool:
    """Referalni faqat QAYD ETADI — bonus hali berilmaydi.

    MUHIM (variant C): bonus faqat taklif qilingan odam HAQIQIY pul
    to'lagandan keyin beriladi (`claim_referral_bonus`). Sabab: aks holda
    soxta akkaunt ochib /start bosishning o'zi bilan 500 so'm ishlab
    olish mumkin edi — bu botga to'g'ridan-to'g'ri zarar.

    Himoya: bir foydalanuvchi faqat bir marta referal bo'ladi, o'zini
    taklif qila olmaydi.
    """
    if user_id == referrer_id:
        return False
    now = int(time.time())
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                # Atomik: faqat hali referali yo'q foydalanuvchiga yozamiz
                row = await conn.fetchrow(
                    """
                    UPDATE users SET referred_by = $1, referred_at = $2
                    WHERE user_id = $3 AND referred_by IS NULL
                    RETURNING user_id
                    """,
                    referrer_id, now, user_id,
                )
                if not row:
                    return False
                ref_exists = await conn.fetchval(
                    "SELECT 1 FROM users WHERE user_id = $1", referrer_id
                )
                if not ref_exists:
                    return False
        return True

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            cur = await db.execute(
                "UPDATE users SET referred_by = ?, referred_at = ? "
                "WHERE user_id = ? AND referred_by IS NULL",
                (referrer_id, now, user_id),
            )
            if cur.rowcount <= 0:
                await db.rollback()
                return False
            async with db.execute("SELECT 1 FROM users WHERE user_id = ?", (referrer_id,)) as c:
                if not await c.fetchone():
                    await db.rollback()
                    return False
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        return True


async def claim_referral_bonus(
    payer_id: int, bonus_uzs: int = 500, require_paid: bool = True
) -> int | None:
    """Taklif qiluvchiga bonus beradi — bir marta.

    `payer_id` — referal bo'lgan foydalanuvchi. Uning referrer'i bo'lsa,
    o'sha referrer'ga bonus qo'shiladi. Idempotent: `ref_bonus_paid = 1`
    bo'lsa qayta berilmaydi.

    `require_paid=True` (standart): bonus FAQAT foydalanuvchi haqiqiy
    to'lov qilgandan keyin beriladi (`first_topup_at`). Bu soxta akkaunt
    bilan pul ishlashning oldini oladi.
    `require_paid=False`: eski rejim (REFERRAL_REQUIRE_TOPUP=0).

    Kunlik limit `ref_bonus_at` (bonus HAQIQIY berilgan vaqt) bo'yicha
    hisoblanadi — eski akkaunt bilan chetlab o'tib bo'lmaydi.

    Qaytaradi: bonus berilgan referrer_id, aks holda None.
    """
    if bonus_uzs <= 0:
        return None
    daily_limit = max(1, int(config.REFERRAL_DAILY_BONUS_LIMIT))
    day_ago = int(time.time()) - 86400
    # To'lov sharti SQL bo'lagi (rejimga qarab)
    _paid_pg = "AND first_topup_at IS NOT NULL" if require_paid else ""
    _paid_sq = "AND first_topup_at IS NOT NULL" if require_paid else ""

    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                # Atomik ravishda "bonus berilmagan" deb belgilaymiz.
                # SHARTLAR:
                #  - (ixtiyoriy) haqiqiy to'lov qilgan (first_topup_at)
                #  - referred_at bor — eski bazadagi (yangilanishdan OLDIN
                #    referal bo'lgan) foydalanuvchilar bonusni allaqachon
                #    olgan, ularga qayta berilmaydi.
                row = await conn.fetchrow(
                    f"""
                    UPDATE users SET ref_bonus_paid = 1, ref_bonus_at = $1
                    WHERE user_id = $2 AND ref_bonus_paid = 0
                      AND referred_by IS NOT NULL
                      AND referred_at IS NOT NULL
                      {_paid_pg}
                    RETURNING referred_by
                    """,
                    int(time.time()), payer_id,
                )
                if not row:
                    return None
                referrer_id = row["referred_by"]
                # Kunlik limit: REFERRER'ga BUGUN berilgan bonuslar soni.
                # `ref_bonus_at` har bir bonus olgan (to'lagan) foydalanuvchi
                # qatorida turadi. `user_id <> payer` — joriy to'lovchi
                # o'zini sanab yubormasligi uchun (off-by-one himoyasi).
                earned = await conn.fetchval(
                    "SELECT COUNT(*) FROM users WHERE referred_by = $1 "
                    "AND ref_bonus_at >= $2 AND user_id <> $3",
                    referrer_id, day_ago, payer_id,
                )
                if (earned or 0) >= daily_limit:
                    # Limit tugagan — keyinroq olishi uchun belgini qaytaramiz
                    await conn.execute(
                        "UPDATE users SET ref_bonus_paid = 0, ref_bonus_at = NULL "
                        "WHERE user_id = $1", payer_id
                    )
                    return None
                await conn.execute(
                    "UPDATE users SET uzs_balance = uzs_balance + $1 WHERE user_id = $2",
                    bonus_uzs, referrer_id,
                )
        return int(referrer_id)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            cur = await db.execute(
                f"UPDATE users SET ref_bonus_paid = 1, ref_bonus_at = ? "
                f"WHERE user_id = ? AND ref_bonus_paid = 0 "
                f"AND referred_by IS NOT NULL AND referred_at IS NOT NULL "
                f"{_paid_sq}",
                (int(time.time()), payer_id),
            )
            if cur.rowcount <= 0:
                await db.rollback()
                return None
            async with db.execute(
                "SELECT referred_by FROM users WHERE user_id = ?", (payer_id,)
            ) as c:
                r = await c.fetchone()
            if not r or r[0] is None:
                await db.rollback()
                return None
            referrer_id = int(r[0])
            async with db.execute(
                "SELECT COUNT(*) FROM users WHERE referred_by = ? AND ref_bonus_at >= ? "
                "AND user_id <> ?",
                (referrer_id, day_ago, payer_id),
            ) as c:
                earned = (await c.fetchone())[0]
            if earned >= daily_limit:
                await db.execute(
                    "UPDATE users SET ref_bonus_paid = 0, ref_bonus_at = NULL "
                    "WHERE user_id = ?", (payer_id,)
                )
                await db.commit()
                return None
            await db.execute(
                "UPDATE users SET uzs_balance = uzs_balance + ? WHERE user_id = ?",
                (bonus_uzs, referrer_id),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        return referrer_id


async def get_referral_count(user_id: int) -> int:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            val = await conn.fetchval("SELECT COUNT(*) FROM users WHERE referred_by = $1", user_id)
        return val or 0

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,)) as cur:
            row = await cur.fetchone()
    return row[0] if row else 0


async def get_all_user_ids() -> list[int]:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT user_id FROM users")
        return [r["user_id"] for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cur:
            rows = await cur.fetchall()
    return [r[0] for r in rows]


async def get_users_summary(limit: int = 20) -> list[dict]:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT u.user_id, u.full_name, u.username, u.uzs_balance,
                       COALESCE((SELECT SUM(t.amount_uzs) FROM topups t WHERE t.user_id = u.user_id AND t.status = 'approved'), 0) AS total_topup
                FROM users u
                ORDER BY total_topup DESC, u.uzs_balance DESC
                LIMIT $1
                """,
                limit,
            )
        return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT u.user_id, u.full_name, u.username, u.uzs_balance,
                   COALESCE((SELECT SUM(t.amount_uzs) FROM topups t WHERE t.user_id = u.user_id AND t.status = 'approved'), 0) AS total_topup
            FROM users u
            ORDER BY total_topup DESC, u.uzs_balance DESC
            LIMIT ?
            """,
            (limit,),
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]
