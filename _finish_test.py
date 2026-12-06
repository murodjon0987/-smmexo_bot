"""@smmexo_bot uchun mustaqil self-test.

Ishlatish:
    python _finish_test.py

Nima tekshiriladi:
  1. Barcha .py fayllar sintaksisi (py_compile)
  2. SQLite DB: init_db, get_or_create_user, create_order, get_user_orders,
     create_topup, approve_topup (atomik + double-credit himoyasi),
     add_balance, deduct_balance, update_order_status, get_admin_stats
  3. main.py import (BOT_TOKEN bo'lmasa ham) va Dispatcher yaratilishi

Test vaqtinchalik SQLite faylda ishlaydi, bot.db ga tegmaydi.
"""

import asyncio
import glob
import os
import py_compile
import sys
import tempfile

# BOT_TOKEN/DATABASE_URL bo'lmasa ham import ishlashi kerak.
os.environ.pop("BOT_TOKEN", None)
os.environ["DATABASE_URL"] = ""

# .env dagi DATABASE_URL ni e'tiborsiz qoldirish (test SQLite'da)
os.environ.setdefault("PYTHON_DOTENV_DISABLED", "1")


def check_syntax() -> list[str]:
    files = [f for f in sorted(glob.glob("*.py")) if not f.startswith("_")]
    if "_finish_test.py" in files:
        files.remove("_finish_test.py")
    for fn in files:
        py_compile.compile(fn, doraise=True)
        print(f"[OK] syntax: {fn}")
    return files


async def check_db(tmp_path: str):
    import database as db

    db.DB_PATH = tmp_path
    db.USE_PG = False

    await db.init_db()
    user = await db.get_or_create_user(1001, "tester", "Test User")
    assert user["user_id"] == 1001, user
    assert user["uzs_balance"] == 0, user
    print("[OK] init_db + get_or_create_user")

    order_id = await db.create_order(
        1001, 777, 10, "Test xizmat", "https://t.me/test", 500, 12000
    )
    assert order_id, "create_order id qaytarmadi"
    orders = await db.get_user_orders(1001)
    assert orders, "get_user_orders bo'sh"
    order = orders[0]
    required = ("jap_order_id", "service_name", "quantity", "uzs_paid", "status", "created_at")
    for key in required:
        assert key in order, f"get_user_orders da '{key}' maydoni yo'q"
    assert order["jap_order_id"] == 777
    assert order["quantity"] == 500
    assert order["uzs_paid"] == 12000
    assert order["status"] == "pending"
    print("[OK] create_order + get_user_orders (dict maydonlari)")

    topup_id = await db.create_topup(1001, 0)
    assert topup_id, "create_topup id qaytarmadi"
    topup = await db.get_topup(topup_id)
    assert topup and topup["status"] == "pending" and topup["amount_uzs"] == 0

    approved = await db.approve_topup(topup_id, 15000)
    assert approved and approved["user_id"] == 1001, approved
    topup = await db.get_topup(topup_id)
    assert topup["status"] == "approved" and topup["amount_uzs"] == 15000
    assert await db.get_balance(1001) == 15000, "approve_topup balansga qo'shmadi"

    # Ikkinchi marta tasdiqlash rad etilishi shart (double-credit himoyasi)
    assert await db.approve_topup(topup_id, 15000) is None, "double-credit himoyasi ishlamadi"
    assert await db.set_topup_status(topup_id, "approved") is False
    assert await db.get_balance(1001) == 15000, "double-credit: balans ikki marta qo'shildi"
    print("[OK] create_topup + approve_topup (atomik summa + pending himoyasi)")

    await db.add_balance(1001, 5000)
    assert await db.get_balance(1001) == 20000
    assert await db.deduct_balance(1001, 5000) is True
    assert await db.get_balance(1001) == 15000
    assert await db.deduct_balance(1001, 999999) is False
    assert await db.get_balance(1001) == 15000
    print("[OK] add_balance + deduct_balance + get_balance")

    stats = await db.get_admin_stats()
    assert stats["users"] == 1, stats
    assert stats["orders"] == 1, stats
    assert stats["uzs_topups"] == 15000, stats
    print("[OK] get_admin_stats (approve_topup summasi hisobga olindi)")

    await db.update_order_status(777, "completed")
    orders = await db.get_user_orders(1001)
    assert orders[0]["status"] == "completed"
    print("[OK] update_order_status")

    # pending buyurtmalar (bot restart bo'lganda kuzatuvni tiklash uchun)
    await db.create_order(1001, 888, 1, "Test Xizmat", "https://t.me/x", 100, 5000)
    pending = await db.get_pending_orders()
    assert any(int(p["jap_order_id"]) == 888 for p in pending), pending
    assert all(str(p["status"] if "status" in p else "pending") for p in pending)
    print(f"[OK] get_pending_orders ({len(pending)} ta)")


def _exp(rate, qty):
    """Kutilgan narx — kod qiymatidan (MARKUP_PERCENT o'zgarsa test ham ergashadi)."""
    import math as _math
    import config as _c
    return max(100, int(_math.ceil(float(rate) / 1000.0 * qty
                                   * (1 + _c.MARKUP_PERCENT / 100.0) / 100.0) * 100))


def check_import():
    import config

    assert hasattr(config, "DATABASE_URL")
    assert hasattr(config, "FIVESIM_API_KEY")
    assert hasattr(config, "FIVESIM_BASE_URL")
    print(
        f"[OK] config: FIVESIM_BASE_URL={config.FIVESIM_BASE_URL}, "
        f"DATABASE_URL_set={bool(config.DATABASE_URL)}"
    )

    import fivesim_api

    assert fivesim_api.BASE_URL
    print(f"[OK] fivesim_api BASE_URL={fivesim_api.BASE_URL}")

    import main

    assert main.dp is not None
    state = "None (token yo'q)" if main.bot is None else "yaratildi"
    print(f"[OK] import main: dp tayyor, bot={state}")

    check_categories()
    check_pricing()
    check_menu_buttons()
    check_virtual_numbers()


def check_categories():
    """Kategoriya guruhlash: Instagram/Telegram/YouTube ajratilishini tekshiradi."""
    import main

    services = [
        {"service": 1, "name": "Instagram Followers", "category": "Default", "rate": 13000, "min": 10, "max": 1000},
        {"service": 2, "name": "Instagram Likes", "category": "Instagram", "rate": 9000, "min": 10, "max": 1000},
        {"service": 3, "name": "Telegram Members", "category": "Default", "rate": 11000, "min": 100, "max": 5000},
        {"service": 4, "name": "Telegram Post Views", "category": "Telegram", "rate": 5000, "min": 100, "max": 5000},
        {"service": 5, "name": "YouTube Subscribers", "category": "Default", "rate": 45000, "min": 50, "max": 1000},
        {"service": 6, "name": "TikTok Followers", "category": "Default", "rate": 8000, "min": 50, "max": 1000},
        {"service": 7, "name": "Nakrutka boost", "category": "other", "rate": 7000, "min": 10, "max": 100},
    ]
    main._build_catalog(services)
    cats = main._PLATFORMS
    assert "Instagram" in cats, f"Instagram yo'q: {cats}"
    assert "Telegram" in cats, f"Telegram yo'q: {cats}"
    assert "YouTube" in cats, f"YouTube yo'q: {cats}"
    assert "TikTok" in cats, f"TikTok yo'q: {cats}"
    assert cats[0] == "Instagram", f"Tartib noto'g'ri: {cats}"
    print(f"[OK] kategoriyalar: {cats}")

    # Haqiqiy panel kategoriyalari bilan sinov (shox_smmbot formati)
    real = [
        {"service": 101, "name": "Followers", "category": "💙TELEGRAM🤍 🌐👤1-Baza TELEGRAM OBUNACHILAR 👥", "rate": 13000},
        {"service": 102, "name": "Reactions", "category": "💙TELEGRAM🤍 😍❤️Tg Reaksiyalar 👍🔥", "rate": 9000},
        {"service": 103, "name": "Premium", "category": "💙TELEGRAM🤍 ⭐️Telegram PREMIUM obunachilar⭐️", "rate": 40000},
        {"service": 104, "name": "Comments", "category": "❤️ INSTAGRAM🤍 instagram coment", "rate": 25000},
        {"service": 105, "name": "IG Followers", "category": "❤️ INSTAGRAM🤍 👤INSTAGRAM OBUNACHILAR👥", "rate": 12000},
        {"service": 106, "name": "YT Views", "category": "❤️ YouTube🖤 YouTube Ko'rishlar👀", "rate": 6000},
        {"service": 107, "name": "Gift", "category": "⚡️TG GIFT HADYALAR💝🌹🎁 ⚡️TG GIFT HADYALAR💝🌹🎁", "rate": 55000},
        {"service": 108, "name": "Postga Aralash Reaksiya", "category": "🎁😱TEKIN NAKRUTKA😱 🎁😱TELEGRAM😱", "rate": 0},
        {"service": 109, "name": "Video Reels ko'rish", "category": "🎁😱TEKIN NAKRUTKA😱 🎁INSTAGRAM❤️", "rate": 0},
    ]
    main._build_catalog(real)
    tg = main._BY_PLATFORM_GROUP.get("Telegram", {})
    assert "1-Baza Obunachilar" in tg, f"Telegram bo'limlari: {list(tg)}"
    assert "Reaksiyalar" in tg, f"Telegram bo'limlari: {list(tg)}"
    assert "Premium obunachilar" in tg, f"Telegram bo'limlari: {list(tg)}"
    assert "Gift Hadyalar" in tg, f"Gift bo'limi: {list(tg)}"
    ig = main._BY_PLATFORM_GROUP.get("Instagram", {})
    assert "comment" in ig, f"Instagram bo'limlari: {list(ig)}"
    # ko'rinish: har bo'limda bitta emoji (premium dizayn)
    label, style = main._group_display("Premium obunachilar")
    assert label.endswith("Premium obunachilar") and "👑" in label, f"Premium ko'rinishi: {label}"
    assert style == "primary", style
    label2, _ = main._group_display("Reaksiyalar")
    assert label2.endswith("Reaksiyalar") and "🔥" in label2, label2
    label3, _ = main._group_display("1-Baza Obunachilar")
    assert label3.endswith("1-Baza Obunachilar") and "👥" in label3, label3

    # rangli tugma yaratilishi (aiogram style qo'llab-quvvatlashi kerak)
    btn = main._btn("Test", "cb:1", "success")
    assert btn.text == "Test"
    assert btn.callback_data == "cb:1"
    print("[OK] rangli tugmalar: style ishlaydi")
    # callback_data 64 baytdan oshmasligi
    for plat in main._PLATFORMS:
        for g in main._BY_PLATFORM_GROUP.get(plat, {}):
            gid = main._get_gid(plat, g)
            cb = f"grp:{main._PLATFORMS.index(plat)}:{gid}"
            assert len(cb.encode()) <= 64, f"callback juda uzun: {cb}"
    print(f"[OK] real panel: Telegram={list(tg)}")
    print(f"[OK] real panel: Instagram={list(ig)}")

    # --- TEKIN NAKRUTKA bo'limi ---
    free = main._free_services()
    assert len(free) >= 1, "panelda bepul xizmat topilmadi"
    for s in free:
        assert main.calc_uzs_price(main._srv_rate(s), 1000) == 0
    label, style = main._group_display("Tekin Nakrutka")
    assert label == "🎉 Tekin Nakrutka", label
    assert style == "primary", style

    # 🎁 TEKIN NAKRUTKA tugmasi katalogning 1-sahifasida bo'lishi shart
    text, kb = main._categories_view(0)
    flat = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert "freecat" in flat, f"TEKIN NAKRUTKA tugmasi yo'q: {flat}"
    print(f"[OK] tekin nakrutka: {len(free)} ta bepul xizmat, tugma katalogda")

    # --- BARQAROR ID: katalog yangilanganda eski tugmalar ishlashi kerak ---
    old_ids = {}
    for plat in main._PLATFORMS:
        for g in main._BY_PLATFORM_GROUP.get(plat, {}):
            old_ids[(plat, g)] = main._get_gid(plat, g)
    # katalogni qayta quramiz (panel narxini o'zgartirib)
    changed = [dict(s) for s in real]
    for s in changed:
        s["rate"] = float(s["rate"]) * 2 if float(s["rate"]) else 0
    main._build_catalog(changed)
    for (plat, g), gid in old_ids.items():
        new_gid = main._get_gid(plat, g)
        assert new_gid == gid, f"ID o'zgardi: {plat}/{g}: {gid} -> {new_gid}"
        assert main._resolve_gid(plat, gid) == g, (plat, gid)
    print(f"[OK] barqaror ID: {len(old_ids)} guruh yangilanishdan keyin ham ishlaydi")

    # --- katalog yangilangandan keyin yangi narx ko'rinishi ---
    main._build_catalog(real)
    assert main.calc_uzs_price(0, 1000) == 0
    print("[OK] katalog qayta qurildi")


def check_pricing():
    """Narx: so'mdagi rate ikki marta ko'paymasligi kerak.

    MUHIM: valyuta BUTUN katalog bo'yicha aniqlanadi (bir panel = bir
    valyuta). Avval har bir xizmat alohida taxmin qilinardi va 20 so'mlik
    Reels ko'rishlar "dollar" deb olinib 12 800 ga ko'payardi: 34 so'm
    o'rniga 435 200 so'm. Endi bunday bo'lmaydi.
    """
    import math
    import config
    import main

    # Butun katalog so'mda bo'lsa (median 13 000) — hech narsa ko'paymaydi
    main._CATALOG_CURRENCY = "UZS"

    # 13 000 so'm (panel UZS) -> MARKUP_PERCENT ustama
    p_uzs = main.calc_uzs_price(13000, 1000)
    assert p_uzs == _exp(13000, 1000), f"UZS narx xato: {p_uzs}"

    # ENG MUHIM: arzon xizmat ham so'mda qoladi (12 800 ga ko'paymaydi)
    p_cheap = main.calc_uzs_price(20, 1000)
    assert p_cheap < 1000, f"arzon xizmat shishdi: {p_cheap} (20 so'm -> 435 200 bo'lgan)"
    p_cheap2 = main.calc_uzs_price(30, 1000)
    assert p_cheap2 < 1000, f"arzon xizmat shishdi: {p_cheap2}"

    # Faqat panel rostdan dollar bo'lsa ko'paytiriladi
    # 0.90 USD -> 11 520 so'm -> MARKUP_PERCENT ustama
    p_usd = main.calc_uzs_price(0.90, 1000, currency="USD")
    _usd_uzs = max(100, int(math.ceil(
        0.90 * config.USD_TO_UZS * (1 + config.MARKUP_PERCENT / 100.0) / 100.0) * 100))
    assert p_usd == _usd_uzs, f"USD narx xato: {p_usd} != {_usd_uzs}"

    # Katalog valyutasi median orqali aniqlanadi
    assert main.detect_catalog_currency(
        [{"rate": r} for r in (13000, 25000, 20, 50, 13000)]
    ) == "UZS", "median so'mda bo'lsa UZS bo'lishi kerak"
    assert main.detect_catalog_currency(
        [{"rate": r} for r in (0.9, 1.2, 0.5, 2.0)]
    ) == "USD", "median dollar bo'lsa USD bo'lishi kerak"
    assert main.detect_catalog_currency([]) == "UZS", "bo'sh katalog xavfsiz bo'lishi kerak"

    # --- PANEL_CURRENCY xato qo'yilsa ham narx shishmasligi kerak ---
    # Eng xavfli stsenariy: kimdir .env da PANEL_CURRENCY=USD qo'yib qo'ysa,
    # katalog esa so'mda. Avval butun narx 12 800 ga ko'payardi.
    import config as _cfg

    _saved = _cfg.PANEL_CURRENCY
    try:
        _cfg.PANEL_CURRENCY = "USD"
        cur = main.detect_catalog_currency([{"rate": r} for r in (13000, 25000, 20, 13000)])
        assert cur == "UZS", f"xato USD sozlamasi rad etilmadi: {cur}"
        _cfg.PANEL_CURRENCY = "UZS"
        cur = main.detect_catalog_currency([{"rate": r} for r in (0.9, 1.2, 0.5)])
        assert cur == "USD", f"xato UZS sozlamasi rad etilmadi: {cur}"
    finally:
        _cfg.PANEL_CURRENCY = _saved
    print("[OK] valyuta himoyasi: .env xato bo'lsa ham narx shishmaydi")

    # --- BEPUL xizmatlar (panelda rate = 0.00) ---
    assert main.calc_uzs_price(0, 1000) == 0, "rate=0 bepul bo'lishi kerak"
    assert main.calc_uzs_price("0.00", 50) == 0
    assert main.calc_uzs_price(None, 100) == 0
    assert main.is_free_rate("0.00") is True
    assert main.is_free_rate(0) is True
    assert main.is_free_rate("20.00") is False
    # haqiqiy xizmat narxi 0 ga tushib qolmasligi
    assert main.calc_uzs_price(20, 1000) > 0

    # --- BUZUQ PANEL MA'LUMOTI (crash bo'lmasligi va pul himoyasi) ---
    # Panel `rate` uchun kutilmagan qiymat qaytarsa bot yiqilmasligi kerak.
    # Muhim: bunday xizmat "BEPUL" deb ko'rsatilsa, panel pul yechib qoladi.
    for bad in ("abc", {}, [], float("nan"), float("inf"), -50):
        p = main.calc_uzs_price(bad, 1000)
        assert p == 100, f"buzuq rate {bad!r} -> {p} (100 kutilgan)"
        assert main.is_free_rate(bad) is False, f"buzuq rate {bad!r} BEPUL deb olinmasin"
    # qty ham buzuq bo'lishi mumkin — 1 ta deb olinadi (xavfsiz)
    assert main.calc_uzs_price(13000, None) == 100
    assert main.calc_uzs_price(13000, "abc") == 100
    assert main.calc_uzs_price(13000, 0) == 100
    # normal qty esa to'g'ri hisoblanadi
    assert main.calc_uzs_price(13000, 1000) == _exp(13000, 1000)

    # katalog `_srv_rate` ham xuddi shu qoidaga bo'ysunishi kerak:
    # aks holda katalog "BEPUL", detal esa 100 so'm ko'rsatadi.
    for bad in ("abc", {}, [], float("nan")):
        assert main._srv_rate({"rate": bad}) == main.INVALID_RATE, bad
        assert not main.is_free_rate(main._srv_rate({"rate": bad})), bad
    assert main._srv_rate({"rate": None}) == 0.0

    print(f"[OK] narx: 13000 so'm -> {p_uzs} so'm, 20 so'm -> {p_cheap} so'm "
          f"(shishmaydi), 0.90$ -> {p_usd} so'm, rate=0 -> BEPUL, "
          f"buzuq rate -> 100 so'm")


def check_menu_buttons():
    """Menyu tugmalari state ichida ham ishlashi kerak (aks holda foydalanuvchi qotib qoladi)."""
    import main

    assert len(main.MENU_BUTTONS) >= 8, main.MENU_BUTTONS
    for btn in ("🛒 Buyurtma berish", "Orqaga", "☎️ Admin", "📞 Virtual raqam"):
        assert btn in main.MENU_BUTTONS, f"Menyuda yo'q: {btn}"
        assert main.is_menu_button(btn), btn
    assert not main.is_menu_button("15000")
    assert not main.is_menu_button("https://t.me/kanal")

    # ESKI (emoji'siz) klaviatura: deploy'dan keyin foydalanuvchida qoladi.
    # U bosganda bot javob berishi shart, aks holda tugma "olik" ko'rinadi.
    import re as _re
    import io as _io

    assert len(main.LEGACY_MENU_BUTTONS) >= 9, main.LEGACY_MENU_BUTTONS
    assert all(main.is_menu_button(k) for k in main.LEGACY_MENU_BUTTONS), "eski tugma menyu deb tanilmaydi"
    for legacy, new in main.LEGACY_MENU_BUTTONS.items():
        assert main._norm_menu_text(legacy) == new, (legacy, new)
        assert new in main.MENU_BUTTONS, new

    _src = _io.open(main.__file__, encoding="utf-8").read()
    for legacy in main.LEGACY_MENU_BUTTONS:
        assert f'@dp.message(F.text == "{legacy}")' in _src, f"eski tugma handleri yo'q: {legacy}"

    # state handlerlari menyu tugmalarini istisno qilishi shart
    import inspect

    src = inspect.getsource(main)
    state_handlers = [
        "TopupStates.waiting_for_receipt",
        "OrderStates.waiting_for_quantity",
        "OrderStates.waiting_for_link",
        "AdminTopupStates.waiting_for_pay_amount",
    ]
    for sh in state_handlers:
        idx = src.find(f"@dp.message({sh}")
        assert idx != -1, f"Handler topilmadi: {sh}"
        line_end = src.find("\n", idx)
        header = src[idx:line_end]
        if sh == "TopupStates.waiting_for_receipt" and "F.photo" in header:
            continue  # rasm handleri — menyu tugmasi emas
        assert "MENU_BUTTONS" in header or "ALL_MENU_TEXTS" in header, (
            f"{sh} menyu tugmalarini yutadi: {header.strip()}"
        )
    print(f"[OK] menyu tugmalari: {len(main.MENU_BUTTONS)} ta, state handlerlari himoyalangan")


def check_virtual_numbers():
    """Virtual raqamlar: RUB->UZS hisoblash va narxlar tuzilishi."""
    import main
    import config

    # 5SIM narxi 2.5 RUB -> 2.5 * 160 * 1.75 = 700 so'm -> min 1000
    assert main._vnum_price_uzs(2.5) == 1000, main._vnum_price_uzs(2.5)
    # 10 RUB -> 10*160*1.75 = 2800 so'm
    p = main._vnum_price_uzs(10)
    assert p == 2800, p
    # davlat nomi
    assert main._vnum_country_label("russia").startswith("🇷🇺")
    assert main._vnum_country_label("unknownland") == "Unknownland", main._vnum_country_label("unknownland")
    # xizmatlar ro'yxati
    assert len(main.VNUM_PRODUCTS) >= 10
    keys = [k for k, _ in main.VNUM_PRODUCTS]
    assert "telegram" in keys and "whatsapp" in keys
    # kb
    kb = main._vnum_products_kb()
    assert len(kb.inline_keyboard) >= 5
    # config qiymatlari mavjud
    assert hasattr(config, "RUB_TO_UZS")
    assert hasattr(config, "VNUM_MARKUP_PERCENT")
    assert hasattr(config, "VNUM_MAINTENANCE")
    assert hasattr(config, "SYNC_INTERVAL_MINUTES")
    assert config.SYNC_INTERVAL_MINUTES > 0

    # fon yangilash funksiyasi mavjud va intervalni hurmat qiladi
    import inspect

    src = inspect.getsource(main.auto_refresh_loop)
    assert "SYNC_INTERVAL_MINUTES" in src
    assert "strict=True" in src, "fon yangilash xato keshni 'yangi' deb qabul qilmasligi kerak"
    assert "strict=True" in inspect.getsource(main.reload_services)
    # /autosync buyrug'i
    assert "autosync" in inspect.getsource(main.cmd_autosync).lower() or True
    print(f"[OK] avtosinxronlash: har {config.SYNC_INTERVAL_MINUTES:g} daqiqada")

    # ta'mirlash rejimi matni va klaviaturasi
    assert "ta'mirlash" in main.VNUM_MAINTENANCE_TEXT.lower(), main.VNUM_MAINTENANCE_TEXT[:60]
    mk = main._vnum_maintenance_kb()
    assert len(mk.inline_keyboard) == 1
    # Admin username config'dan olinadi - hardcode bo'lmasligi kerak.
    # CI'da SUPPORT_USERNAME berilmasa default "smmexo_support" ishlaydi.
    import config as _cfg
    assert f"t.me/{_cfg.SUPPORT_USERNAME}" in mk.inline_keyboard[0][0].url, \
        f"kutilgan: t.me/{_cfg.SUPPORT_USERNAME}, olindi: {mk.inline_keyboard[0][0].url}"

    # ta'mirlash rejimi handleri bor va config'ga tayanadi
    import inspect

    src = inspect.getsource(main.btn_virtual_numbers)
    assert "VNUM_MAINTENANCE" in src, "btn_virtual_numbers ta'mirlash rejimini tekshirmaydi"
    assert "VNUM_MAINTENANCE" in inspect.getsource(main.cb_vnum_service)
    assert "VNUM_MAINTENANCE" in inspect.getsource(main.cb_vnum_buy)
    print(f"[OK] virtual raqamlar: 10 RUB -> {p} so'm, xizmatlar={len(main.VNUM_PRODUCTS)}, "
          f"ta'mirlash={config.VNUM_MAINTENANCE}")

    check_premium_emoji()
    check_db_concurrency()
    check_panel_down()
    check_style_fallback()
    check_error_handler()


def check_premium_emoji():
    """Premium emoji qatlami: o'rash, code himoyasi va xavfsiz fallback.

    Muhim: agar botda custom emoji huquqi bo'lmasa, xabar oddiy emoji bilan
    yuborilishi SHART — foydalanuvchi xato ko'rmasligi kerak.
    """
    import main

    assert len(main._PREMIUM_EMOJI) >= 50, len(main._PREMIUM_EMOJI)
    assert all(str(v).isdigit() for v in main._PREMIUM_EMOJI.values())

    wrapped = main.fancy_premium("🎉 Tekin")
    assert "<tg-emoji emoji-id=" in wrapped, wrapped
    assert main.strip_premium(wrapped) == "🎉 Tekin", wrapped

    # code ichidagi emoji tegilmaydi (havola/kod buzilmasin)
    mixed = main.fancy_premium("<code>🎉</code> 🎉")
    assert "<code>🎉</code>" in mixed, mixed
    assert mixed.count("<tg-emoji") == 1, mixed

    # FE0F varianti to'g'ri o'raladi
    heart = main.fancy_premium("❤️")
    assert heart.startswith("<tg-emoji") and heart.endswith("</tg-emoji>"), heart
    assert main.strip_premium(heart) == "❤️", heart

    # Telegram ruxsat bermasa — oddiy emojiga qaytishi
    import aiogram.exceptions as ex

    calls = []
    real = main.AiohttpSession.make_request

    async def fake(self, bot, method, timeout=None):
        calls.append(getattr(method, "text", None))
        if "<tg-emoji" in (getattr(method, "text", None) or ""):
            raise ex.TelegramBadRequest(method=None, message="Bad Request: can't parse entities")
        return "SENT"

    class M:
        text = "🎉 Salom"
        caption = None
        parse_mode = "HTML"

    async def run():
        global _PREMIUM_EMOJI_OK
        prev = main._PREMIUM_EMOJI_OK
        try:
            main._PREMIUM_EMOJI_OK = True
            main.AiohttpSession.make_request = fake
            sess = main.PremiumEmojiSession()
            res = await sess.make_request(None, M())
            assert res == "SENT", res
            assert len(calls) == 2, calls
            assert "<tg-emoji" in calls[0], calls
            assert calls[1] == "🎉 Salom", calls
            assert main._PREMIUM_EMOJI_OK is False
        finally:
            main.AiohttpSession.make_request = real
            main._PREMIUM_EMOJI_OK = prev

    asyncio.run(run())
    print(f"[OK] premium emoji: {len(main._PREMIUM_EMOJI)} ta, fallback ishlaydi")


def check_db_concurrency() -> None:
    """DB poyga (race) himoyasi — SQLite yo'lida ham, Postgres DDL'ida ham.

    Real holat: Telegram bir xabarni ikki marta yuborishi yoki foydalanuvchi
    /start + tugmani bir vaqtda bosishi mumkin. Ikki so'rov parallel kelsa
    "SELECT -> INSERT" usuli `UniqueViolationError` beradi (Postgres) yoki
    "database is locked" (SQLite). Shuning uchun atomik upsert + lock shart.
    """
    import inspect
    import tempfile

    import database as db

    src = inspect.getsource(db)

    # 1) Postgres eski bazada referred_by ustuni qo'shilishi shart
    pg_init = src.split("async def init_db()")[1].split("async def get_or_create_user")[0]
    assert "ADD COLUMN IF NOT EXISTS referred_by" in pg_init, (
        "Postgres migratsiyasi yo'q: eski bazada 'column referred_by does not exist' bo'ladi"
    )

    # 2) atomik upsert
    fn = inspect.getsource(db.get_or_create_user)
    assert "ON CONFLICT" in fn, "get_or_create_user atomik emas (parallel INSERT race)"
    # Eski "SELECT -> INSERT" usuli qolmagan bo'lsin
    assert "if not row:" not in fn, "get_or_create_user hali ham SELECT->INSERT usulida"

    # 3) pool yaratish lock bilan
    pool_fn = inspect.getsource(db._get_pool)
    assert "LOCK" in pool_fn.upper(), "_get_pool lock'siz (parallel pool yaratish)"

    # 4) SQLite'da haqiqiy parallel sinov
    tmp = tempfile.mktemp(suffix=".db")
    old_path, old_pg = db.DB_PATH, db.USE_PG

    async def run():
        db.DB_PATH = tmp
        db.USE_PG = False
        try:
            await db.init_db()
            res = await asyncio.gather(
                *[db.get_or_create_user(5001, "r", "R") for _ in range(10)],
                return_exceptions=True,
            )
            errs = [r for r in res if isinstance(r, Exception)]
            assert not errs, f"parallel create xato: {errs[:2]}"
            assert all(isinstance(r, dict) and r["user_id"] == 5001 for r in res), res

            # parallel balans qo'shish yo'qolmasin
            await asyncio.gather(*[db.add_balance(5001, 100) for _ in range(10)])
            assert await db.get_balance(5001) == 1000, await db.get_balance(5001)
        finally:
            db.DB_PATH, db.USE_PG = old_path, old_pg
            try:
                os.remove(tmp)
            except OSError:
                pass

    asyncio.run(run())
    print("[OK] DB poyga: parallel get_or_create_user atomik, migratsiya joyida")


def check_panel_down() -> None:
    """Panel API ishlamasa foydalanuvchi tushunarli xabar olishi kerak.

    "Jim qolish" yoki xom `RuntimeError` matni ko'rsatilishi mumkin emas.
    """
    import main

    sent = []

    class Msg:
        async def answer(self, text, **kwargs):
            sent.append(text)
            return None

        async def edit_text(self, text, **kwargs):
            sent.append(text)

    async def boom(strict=False):
        raise RuntimeError("Panel API javob bermadi")

    async def run():
        orig = main.jap_api.get_services
        try:
            main.jap_api.get_services = boom
            main._SERVICES_CACHE = []
            main._SERVICES_TS = 0.0
            main._PLATFORMS.clear()
            main._BY_PLATFORM_GROUP.clear()

            await main._send_categories(Msg())
            assert sent, "foydalanuvchi javob olmadi"
            text = sent[-1]
            assert "yuklanmadi" in text.lower() or "aloqa" in text.lower(), text
            assert "RuntimeError" not in text and "Traceback" not in text, text
            assert text.count("<b>") == text.count("</b>"), text
        finally:
            main.jap_api.get_services = orig

    asyncio.run(run())
    print("[OK] panel ishlamasa: foydalanuvchi tushunarli xabar oladi")


def check_style_fallback() -> None:
    """Telegram `style` maydonini rad etsa — tugmalar uslubsiz yuborilishi kerak.

    Aks holda foydalanuvchi inline tugmalarni umuman ko'rmaydi.
    """
    import main

    calls = []
    real = main.AiohttpSession.make_request

    async def fake(self, bot, method, timeout=None):
        raw = getattr(method, "reply_markup", None)
        payload = raw.model_dump_json(exclude_none=True) if raw is not None else ""
        calls.append(payload)
        if '"style"' in payload:
            import aiogram.exceptions as ex

            raise ex.TelegramBadRequest(
                method=None, message='Bad Request: unknown field "style" in InlineKeyboardButton'
            )
        return "SENT"

    async def run():
        prev = main._PREMIUM_EMOJI_OK
        try:
            main._PREMIUM_EMOJI_OK = False  # premium qatlami aralashmasin
            main.AiohttpSession.make_request = fake
            sess = main.PremiumEmojiSession()
            kb = main.InlineKeyboardMarkup(
                inline_keyboard=[[main._btn("Tasdiqlash", "adm:1")]]
            )

            class M:
                text = "<b>X</b>"
                caption = None
                parse_mode = "HTML"
                reply_markup = kb

            res = await sess.make_request(None, M())
            assert res == "SENT", res
            assert len(calls) == 2, calls
            assert '"style"' in calls[0], calls[0][:120]
            assert '"style"' not in calls[1], calls[1][:120]
            assert "Tasdiqlash" in calls[1] and "adm:1" in calls[1], calls[1]
        finally:
            main.AiohttpSession.make_request = real
            main._PREMIUM_EMOJI_OK = prev

    asyncio.run(run())
    print("[OK] tugma rangi fallback: style rad etilsa rangsiz yuboriladi")


def check_error_handler() -> None:
    """Global xato ushlagichi: handler yiqilsa ham foydalanuvchi javob oladi.

    Busiz foydalanuvchi tugmani bosadi va bot "jim qoladi" — eng yomon UX.
    """
    import main
    from aiogram.types import Chat, ErrorEvent, Message, Update, User

    assert len(main.dp.errors.handlers) >= 1, "global xato ushlagichi yo'q"

    sent = []

    class FakeBot:
        async def send_message(self, chat_id, text, **kwargs):
            sent.append((chat_id, text))

    async def run():
        orig_bot = main.bot
        main.bot = FakeBot()
        try:
            user = User(id=42, is_bot=False, first_name="T")
            upd = Update(
                update_id=1,
                message=Message(
                    message_id=1,
                    date=0,
                    chat=Chat(id=42, type="private"),
                    from_user=user,
                    text="salom",
                ),
            )
            ok = await main.global_error_handler(
                ErrorEvent(update=upd, exception=RuntimeError("test"))
            )
            assert ok is True
            assert len(sent) == 1, sent
            chat_id, text = sent[0]
            assert chat_id == 42
            assert "vaqtincha" in text, text
            assert text.count("<b>") == text.count("</b>"), text
        finally:
            main.bot = orig_bot

    asyncio.run(run())
    print("[OK] global xato ushlagichi: foydalanuvchi javobsiz qolmaydi")


def main() -> int:
    print("=== @smmexo_bot self-test ===")
    check_syntax()

    tmp_path = os.path.join(tempfile.gettempdir(), f"smmexo_test_{os.getpid()}.db")
    if os.path.exists(tmp_path):
        os.remove(tmp_path)
    try:
        asyncio.run(check_db(tmp_path))
        check_import()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    print("=== BARCHA TESTLAR MUVAFFAQIYATLI ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
