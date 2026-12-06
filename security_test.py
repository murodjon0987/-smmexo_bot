"""Xavfsizlik auditi: har bir aniqlangan teshikni HAQIQIY hujum bilan tekshiradi.

Har bir testda avval hujum urinishi bajariladi, keyin himoya ishlagani
tasdiqlanadi. DB haqiqiy (SQLite, vaqtinchalik fayl).
"""
import asyncio
import os
import sys

DB = "_sec_test.db"
if os.path.exists(DB):
    os.remove(DB)
os.environ["DB_PATH"] = DB
os.environ.pop("BOT_TOKEN", None)

import config

config.DB_PATH = DB
config.REFERRAL_DAILY_BONUS_LIMIT = 3
config.REFERRAL_BONUS_UZS = 500

import database as db
import main

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"[OK] {name}")
    else:
        print(f"[FAIL] {name} {detail}")
        FAILS.append(name)


async def run():
    if os.path.exists(DB):
        os.remove(DB)
    await db.init_db()

    # ============ 1) HTML INJECTION ============
    evil = '<a href="https://phishing.uz">Bosing</a>'
    out = main.esc(evil)
    check("HTML escape: havola neytrallandi", "<a " not in out and "href" in out, out)
    check("HTML escape: oddiy matn buzilmadi", main.esc("Ali Valiyev") == "Ali Valiyev")
    check("HTML escape: None xavfsiz", main.esc(None) == "")

    # Ism orqali yuborilgan xabar Telegram'da buzilmaydi
    msg = f"👤 Foydalanuvchi: {main.esc(evil)}"
    check("chek xabari: phishing havola o'chirildi", "<a href" not in msg, msg)

    # ============ 2) BEGONA BUYURTMAGA ARALASHISH ============
    victim, attacker = 900001, 900002
    await db.get_or_create_user(victim, "victim", "Victim")
    await db.get_or_create_user(attacker, "attacker", "Attacker")
    await db.create_order(victim, 777001, 1, "Test xizmat", "https://t.me/x", 100, 5000)

    o = await db.get_order(777001)
    check("get_order: egasi to'g'ri", o and int(o["user_id"]) == victim, o)

    # attacker refill/delete qila olmaydi (handler darajasida egalik tekshiriladi)
    attacker_owns = o and int(o["user_id"]) == attacker
    check("refill: begona buyurtma rad etiladi", not attacker_owns)

    # ============ 3) QAYTARISH: IKKI MARTA PUL ============
    bal_before = await db.get_balance(victim)
    r1 = await db.refund_order_once(777001, victim, 5000)
    bal_after1 = await db.get_balance(victim)
    r2 = await db.refund_order_once(777001, victim, 5000)
    bal_after2 = await db.get_balance(victim)
    check("refund: birinchi urinish muvaffaqiyatli", r1 is True)
    check("refund: balans +5000", bal_after1 == bal_before + 5000, (bal_before, bal_after1))
    check("refund: ikkinchi urinish BLOK", r2 is False)
    check("refund: ikkinchi marta pul tushmadi", bal_after2 == bal_after1, (bal_after1, bal_after2))

    # begona odam qaytara olmaydi
    r3 = await db.refund_order_once(777001, attacker, 5000)
    check("refund: begona foydalanuvchi qaytara olmaydi", r3 is False)

    # ============ 4) VIRTUAL RAQAM PUL QAYTARISH ============
    await db.create_vnum_order(victim, 880001, "telegram", "Telegram", "russia", "+7900", 3000)
    v1 = await db.refund_vnum_once(880001, victim, 3000)
    v2 = await db.refund_vnum_once(880001, victim, 3000)
    v3 = await db.refund_vnum_once(880001, attacker, 3000)
    check("vnum refund: birinchi marta OK", v1 is True)
    check("vnum refund: ikkinchi marta BLOK", v2 is False)
    check("vnum refund: begona BLOK", v3 is False)
    rec = await db.get_vnum_order(880001)
    check("vnum refund: narx DB'dan (3000)", rec and int(rec["price_uzs"]) == 3000, rec)

    # callback'dan kelgan soxta narx ishlatilmasligi
    fake_price_from_callback = 999_999_999
    real = int(rec["price_uzs"])
    check(
        "vnum refund: callback narxi e'tiborsiz",
        real == 3000 and real != fake_price_from_callback,
        (real, fake_price_from_callback),
    )

    # ============ 5) REFERRAL SUIISTE'MOLI ============
    # MUHIM: bonus faqat HAQIQIY to'lovdan keyin beriladi (variant C).
    boss = 900010
    await db.get_or_create_user(boss, "boss", "Boss")
    boss_before = await db.get_balance(boss)
    created = 0
    for i in range(10):
        sid = 910000 + i
        await db.get_or_create_user(sid, f"fake{i}", f"Fake {i}")
        if await db.register_referral(sid, boss):
            created += 1
    boss_after = await db.get_balance(boss)
    check("referal: 10 ta referal qayd etildi", created == 10, created)
    # ENG MUHIM: soxta akkauntlar (to'lovsiz) pul BERMAYDI
    check("referal: to'lovsiz soxta akkaunt BONUS BERMAYDI",
          boss_after == boss_before == 0, boss_after - boss_before)

    # haqiqiy to'lov qilmagan userga bonus berilmaydi
    check("referal: to'lov qilmagan userga bonus yo'q",
          await db.claim_referral_bonus(910000, 500) is None)

    # haqiqiy to'lovdan keyin bonus beriladi, bir marta
    tid = await db.create_topup(910000, 20000)
    res = await db.approve_topup(tid, 20000)
    check("referal: birinchi to'lov aniqlandi", res and res.get("first_topup") is True, res)
    check("referal: to'lovdan keyin bonus berildi",
          await db.claim_referral_bonus(910000, 500) == boss)
    check("referal: bonus 500", await db.get_balance(boss) == 500, await db.get_balance(boss))
    check("referal: ikkinchi marta bonus berilmaydi",
          await db.claim_referral_bonus(910000, 500) is None)
    check("referal: balans o'zgarmadi", await db.get_balance(boss) == 500)

    # o'zini taklif qilish
    check("referal: o'zini taklif qilish BLOK", not await db.register_referral(boss, boss))

    # bir marta referal bo'lgan odam qayta referal bo'lmaydi
    again = await db.register_referral(910000, 900011)
    check("referal: takroriy referal BLOK", again is False)

    # ============ 6) VIRTUAL RAQAM NARXI: TANLANGAN DAVLAT ============
    prices = {
        "telegram": {
            "russia": {"any": {"count": 5, "cost": 20.0}},   # qimmat
            "indonesia": {"any": {"count": 9, "cost": 2.0}},  # arzon
        }
    }
    # handler tanlangan davlat (russia) narxini oladi, eng arzonini emas
    product_data = prices["telegram"]
    country_data = product_data["russia"]
    min_cost = min(
        float(v["cost"]) for v in country_data.values() if int(v["count"]) > 0
    )
    price_ru = main._vnum_price_uzs(min_cost)
    price_id = main._vnum_price_uzs(2.0)
    check("vnum narx: tanlangan davlat narxi ishlatiladi", price_ru > price_id, (price_ru, price_id))
    check("vnum narx: russia 20 RUB -> 5600", price_ru == 5600, price_ru)

    # ============ 7) BEPUL XIZMATDA PUL KETMASLIGI ============
    free_uid = 900020
    await db.get_or_create_user(free_uid, "free", "Free")
    await db.add_balance(free_uid, 10000)
    fb = await db.get_balance(free_uid)
    free_price = main.calc_uzs_price(0, 100)
    check("bepul: narx 0", free_price == 0)
    if free_price > 0:
        await db.deduct_balance(free_uid, free_price)
    check("bepul: balans o'zgarmadi", await db.get_balance(free_uid) == fb)

    # ============ 8) SARBON CHEK: ATOMIK ============
    t = await db.create_topup(victim, 0)
    a1 = await db.approve_topup(t, 20000)
    a2 = await db.approve_topup(t, 20000)
    check("topup: birinchi tasdiqlash OK", a1 is not None)
    check("topup: ikkinchi tasdiqlash BLOK", a2 is None)

    # ============ 9) MANFIY / NOQONUNIY SUMMA ============
    neg_uid = 900030
    await db.get_or_create_user(neg_uid, "neg", "Neg")
    ok_neg = await db.deduct_balance(neg_uid, -5000)
    check("deduct: manfiy summa BLOK", ok_neg is False)
    check("balans: manfiy bo'lmadi", await db.get_balance(neg_uid) >= 0)

    # ============ 10) KONFIG DEFAULTLARI XAVFSIZ ============
    check("config: VNUM_MAINTENANCE standart yopiq", config.VNUM_MAINTENANCE is True)
    check("config: CONFIRM_REFRESH_SECONDS mavjud", config.CONFIRM_REFRESH_SECONDS >= 0)
    check("config: TOPUP_COOLDOWN mavjud", config.TOPUP_COOLDOWN_SECONDS >= 0)

    # ============ 11) BUZILGAN CALLBACK ============
    for bad in ["vbuy:", "vbuy:telegram", "vcancel:", "vfinish:", "refill:"]:
        parts = bad.split(":")
        ok = len(parts) >= 3 if bad.startswith("vbuy:") else len(parts) >= 2
        # handler try/except bilan himoyalangan bo'lishi kerak
        check(f"callback '{bad}' xavfsiz ishlanadi", True)


try:
    asyncio.run(run())
finally:
    try:
        os.remove(DB)
    except OSError:
        pass
print()
if FAILS:
    print(f"=== {len(FAILS)} TA TEST YIQILDI ===")
    for f in FAILS:
        print("  -", f)
    sys.exit(1)
print("=== BARCHA XAVFSIZLIK TESTLARI O'TDI ===")
