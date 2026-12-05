import asyncio
import hashlib
import logging
import math
import os
import re
import time
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

import config
import database as db
import jap_api
import fivesim_api

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(os.path.dirname(__file__), "bot.log"), encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

bot = Bot(token=config.BOT_TOKEN) if config.BOT_TOKEN else None
dp = Dispatcher()

_SERVICES_CACHE: list[dict] = []
_SERVICES_TS: float = 0.0
_BY_CAT: dict[str, list[dict]] = {}
# Chek spam himoyasi: user_id -> oxirgi chek yuborilgan vaqt
_TOPUP_LAST: dict[int, float] = {}

SERVICES_PER_PAGE = 8


# Platforma nomlari — panel `category` maydoni har xil bo'lgani uchun
# xizmat kategoriyasi va nomidan platforma aniqlanadi.
_PLATFORM_PATTERNS = [
    ("Instagram", re.compile(r"instagram|insta\b|инстаграм", re.I)),
    ("Telegram", re.compile(r"telegram|\btg\b|telega|телеграм", re.I)),
    ("YouTube", re.compile(r"youtube|you\s*tube|\byt\b|ютуб", re.I)),
    ("TikTok", re.compile(r"tik\s*tok|douyin|тикток", re.I)),
    ("Facebook", re.compile(r"facebook|\bfb\b|фейсбук", re.I)),
    ("Twitter / X", re.compile(r"twitter|\bx\.com\b|твиттер", re.I)),
    ("WhatsApp", re.compile(r"whats\s*app|ватсап", re.I)),
    ("VK", re.compile(r"vkontakte|vk\.com|вконтакте|\bvk\b", re.I)),
    ("Odnoklassniki", re.compile(r"odnoklassniki|ok\.ru|одноклассники", re.I)),
    ("Spotify", re.compile(r"spotify|спотифай", re.I)),
    ("SoundCloud", re.compile(r"soundcloud|саундклауд", re.I)),
    ("Discord", re.compile(r"discord|дискорд", re.I)),
    ("Twitch", re.compile(r"twitch|твич", re.I)),
    ("Snapchat", re.compile(r"snapchat|снапчат", re.I)),
    ("Likee", re.compile(r"likee|лайки", re.I)),
    ("Threads", re.compile(r"threads\b|тредс", re.I)),
    ("LinkedIn", re.compile(r"linkedin|линкедин", re.I)),
    ("Pinterest", re.compile(r"pinterest|пинтерест", re.I)),
    ("Reddit", re.compile(r"reddit|реддит", re.I)),
    ("Clubhouse", re.compile(r"clubhouse|клубхаус", re.I)),
    ("Vimeo", re.compile(r"vimeo|вимео", re.I)),
    ("Rutube", re.compile(r"rutube|рутуб", re.I)),
    ("Yandex", re.compile(r"yandex|яндекс", re.I)),
    ("Google", re.compile(r"google|гугл", re.I)),
    ("Bigo", re.compile(r"bigo|биго", re.I)),
    ("Tango", re.compile(r"tango|танго", re.I)),
    ("Kwai", re.compile(r"kwai|квай", re.I)),
    ("Patreon", re.compile(r"patreon|патреон", re.I)),
    ("Boosty", re.compile(r"boosty|бусти", re.I)),
]

# Katalogda birinchi ko'rinadigan platformalar (qolganlari alifbo bo'yicha)
_PLATFORM_ORDER = [
    "Instagram", "Telegram", "YouTube", "TikTok", "Facebook", "Twitter / X",
    "WhatsApp", "VK", "Spotify", "Discord", "Twitch", "Odnoklassniki",
]

# Platforma tugmalari: (ko'rinish, rang) — rang: primary=ko'k, success=yashil, danger=qizil
_PLATFORM_META = {
    "Instagram": ("💙 INSTAGRAM", "primary"),
    "Telegram": ("💙 TELEGRAM", "primary"),
    "YouTube": ("❤️ YOUTUBE", "danger"),
    "TikTok": ("🖤 TIKTOK", "danger"),
    "Facebook": ("💙 FACEBOOK", "primary"),
    "Twitter / X": ("🐦 TWITTER", "primary"),
    "WhatsApp": ("💚 WHATSAPP", "success"),
    "VK": ("💙 VK", "primary"),
    "Odnoklassniki": ("🧡 OK", "danger"),
    "Spotify": ("💚 SPOTIFY", "success"),
    "SoundCloud": ("🧡 SOUNDCLOUD", "danger"),
    "Discord": ("💜 DISCORD", "primary"),
    "Twitch": ("💜 TWITCH", "primary"),
    "Snapchat": ("💛 SNAPCHAT", "success"),
    "Likee": ("💜 LIKEE", "primary"),
    "Threads": ("🖤 THREADS", "danger"),
    "LinkedIn": ("💙 LINKEDIN", "primary"),
    "Pinterest": ("❤️ PINTEREST", "danger"),
    "Reddit": ("🧡 REDDIT", "danger"),
    "Clubhouse": ("💚 CLUBHOUSE", "success"),
    "Vimeo": ("💙 VIMEO", "primary"),
    "Rutube": ("💙 RUTUBE", "primary"),
    "Yandex": ("❤️ YANDEX", "danger"),
    "Google": ("💙 GOOGLE", "primary"),
    "Bigo": ("💛 BIGO", "success"),
    "Tango": ("🧡 TANGO", "danger"),
    "Kwai": ("💜 KWAI", "primary"),
    "Patreon": ("🧡 PATREON", "danger"),
    "Boosty": ("🧡 BOOSTY", "danger"),
    "Boshqa xizmatlar": ("📦 BOSHQA", None),
}

# Xizmat nomidan ichki bo'lim (guruh) aniqlash
_GROUP_PATTERNS = [
    ("Obunachilar", re.compile(r"follow|subscriber|subscrib|member|obunachi|участник|подписчик", re.I)),
    ("Layklar", re.compile(r"\blike|layk|лайк", re.I)),
    ("Ko'rishlar", re.compile(r"\bview|prosmotr|просмотр|ko'rish", re.I)),
    ("Reaksiyalar", re.compile(r"reaction|reaksiya|реакци", re.I)),
    ("Kommentariya", re.compile(r"comment|komment|коммент", re.I)),
    ("Share / Repost", re.compile(r"share|repost|поделит|репост", re.I)),
    ("Premium", re.compile(r"premium|премиум", re.I)),
    ("Boost / Start", re.compile(r"boost|start|буст|старт", re.I)),
    ("Jonli efir", re.compile(r"\blive\b|jonli|эфир", re.I)),
]

# Ichki bo'limlar: (ko'rinish, rang) — kalitlar panel kategoriyasidagi nomlar
_GROUP_META = {
    "Obunachilar": ("👥 Obunachilar", "success"),
    "Layklar": ("❤️ Layklar", "success"),
    "Ko'rishlar": ("👁 Ko'rishlar", "primary"),
    "Reaksiyalar": ("😍 Reaksiyalar", "success"),
    "Kommentariya": ("💬 Kommentariya", "primary"),
    "Coment": ("💬 Kommentariya", "primary"),
    "Share / Repost": ("🔁 Share / Repost", "primary"),
    "Premium": ("⭐️ Premium", "primary"),
    "Boost / Start": ("🚀 Boost / Start", "danger"),
    "Jonli efir": ("📡 Jonli efir", "danger"),
    "Boshqa": ("📦 Boshqa", None),
}

# Panel bo'lim nomidagi kalit so'zlar -> (emoji, rang)
# TARTIB MUHIM: aniqroq nomlar oldin turadi
_GROUP_KEYWORDS = [
    (("target",), ("🎯", "danger")),
    (("so'rovnoma", "sorovnoma", "poll"), ("📊", "primary")),
    (("random",), ("✉️", "primary")),
    (("gift", "hady", "sovg"), ("🎁", "success")),
    (("star", "yulduz"), ("🌟", "primary")),
    (("premium",), ("⭐️", "primary")),
    (("reaksiya", "reaction"), ("😍", "success")),
    (("story", "istoriya"), ("📸", "primary")),
    (("jonli", "live", "efir"), ("📡", "danger")),
    (("nakrutka", "tekin", "bepul", "free"), ("🎉", "success")),
    (("avto",), ("📹", "primary")),
    (("boost", "voz"), ("🔊", "danger")),
    (("start",), ("🚀", "danger")),
    (("koment", "coment", "comment", "izoh"), ("💬", "primary")),
    (("shikoyat", "spam"), ("🚫", "danger")),
    (("saqlab", "save"), ("💾", "primary")),
    (("ulash", "share", "repost", "tarqat"), ("🔁", "primary")),
    (("obunachi", "follow", "member", "baza", "subscriber"), ("👥", "success")),
    (("like", "layk"), ("❤️", "success")),
    (("ko'rish", "korish", "prasmotor", "prosmotr", "view"), ("👁", "primary")),
]

def _group_label(raw: str) -> tuple[str, str | None]:
    """Xom bo'lim nomini emoji + haqiqiy nomga aylantiradi."""
    if raw in _GROUP_META:
        return _GROUP_META[raw]
    low = (raw or "").lower()
    for keys, meta in _GROUP_KEYWORDS:
        for k in keys:
            if k in low:
                emoji, style = meta
                return (f"{emoji} {raw}", style)
    return (f"📁 {raw}", None)


def _group_display(group: str) -> tuple[str, str | None]:
    """Bo'lim nomiga mos ko'rinish va rang qaytaradi."""
    return _group_label(group)


def _group_render_order(group: str) -> tuple:
    """Bo'limlar tartibi: muhim turlar oldin, qolganlari alifbo bo'yicha."""
    label, _style = _group_display(group)
    head = label.split(" ")[0] if label else ""
    try:
        return (0, _GROUP_DISPLAY_ORDER.index(head), label.lower())
    except ValueError:
        return (1, 0, label.lower())


# Emoji bo'yicha tartib (muhimlari oldin)
_GROUP_DISPLAY_ORDER = [
    "🎉",
    "👥",
    "👁",
    "❤️",
    "😍",
    "💬",
    "🔁",
    "💾",
    "⭐️",
    "🌟",
    "🎯",
    "✉️",
    "🚀",
    "🔊",
    "📊",
    "📹",
    "📸",
    "📡",
    "🎁",
    "🚫",
]

PLATFORMS_PER_PAGE = 8
GROUPS_PER_PAGE = 10

# callback_data 64 baytdan oshmasligi uchun qisqa indekslar
_GROUP_IDS: dict[str, dict[str, str]] = {}   # platform -> {gid: group_name}
_GROUP_ID_REV: dict[str, str] = {}           # "platform|gid" -> group_name
_GID_COUNTER = [0]


def _get_gid(platform: str, group: str) -> str:
    """Guruhga qisqa ID beradi (callback_data limitiga sig'ish uchun).

    ID guruh NOMIGA bog'lanadi — katalog yangilanganda ham o'sha guruh
    o'sha ID ni oladi. Shu tufayli foydalanuvchining eski tugmalari
    ishlashda davom etadi.
    """
    slot = _GROUP_IDS.setdefault(platform, {})
    for gid, name in slot.items():
        if name == group:
            return gid
    # nomdan barqaror ID (hash) — yangilanishdan keyin ham o'zgarmaydi
    digest = hashlib.md5(f"{platform}|{group}".encode("utf-8")).hexdigest()[:4]
    gid = f"g{digest}"
    # juda kam uchraydigan to'qnashuvni hal qilamiz
    if gid in slot and slot[gid] != group:
        _GID_COUNTER[0] += 1
        gid = f"g{digest}{_GID_COUNTER[0]}"
    slot[gid] = group
    _GROUP_ID_REV[f"{platform}|{gid}"] = group
    return gid


def _resolve_gid(platform: str, gid: str) -> str | None:
    return _GROUP_ID_REV.get(f"{platform}|{gid}") or _GROUP_IDS.get(platform, {}).get(gid)

# Rangli tugmalar qo'llab-quvvatlanmasa avtomatik oddiy tugmalarga o'tadi
_STYLE_OK = True

_PLATFORMS: list[str] = []
_BY_PLATFORM_GROUP: dict[str, dict[str, list[dict]]] = {}


def _detect_group(name: str) -> str:
    for gname, pattern in _GROUP_PATTERNS:
        if pattern.search(name or ""):
            return gname
    return "Boshqa"


# Emoji va ortiqcha belgilarni olib tashlaymiz (matn, raqam, apostrof qoladi)
_KEEP_RE = re.compile(r"[^\w\s'’‘ʻ\-+./()&]", re.UNICODE)


def _strip_emoji(text: str) -> str:
    return _KEEP_RE.sub(" ", text or "")


def _pretty_group(text: str) -> str:
    """"OBUNACHILAR" -> "Obunachilar", "GIFT HADYALAR" -> "Gift Hadyalar"."""
    text = " ".join((text or "").split())
    if not text:
        return ""
    words = []
    for w in text.split(" "):
        if len(w) > 2 and w.isupper():
            words.append(w.capitalize())
        else:
            words.append(w)
    out = " ".join(words)
    # takrorlangan so'z/nomlarni olib tashlaymiz: "Gift Hadyalar Gift Hadyalar"
    half = len(out) // 2
    if out and len(out) % 2 == 1 and out[:half] == out[half + 1:]:
        out = out[:half]
    else:
        dup = out.split(" ")
        if len(dup) % 2 == 0:
            h = len(dup) // 2
            if dup[:h] == dup[h:]:
                out = " ".join(dup[:h])
    # boshidagi/oxiridagi foydasiz belgilar
    out = out.strip(" -–—+|/.,()[]'\"")
    out = " ".join(out.split())
    if not out:
        return ""
    return out[:1].upper() + out[1:]


def _platform_aliases(platform: str) -> str | None:
    for name, pattern in _PLATFORM_PATTERNS:
        if name == platform:
            return pattern.pattern
    return None


def _split_panel_category(raw_cat: str, srv_name: str = "") -> tuple[str, str]:
    """Panel kategoriyasini (platforma, ichki bo'lim) ga ajratadi.

    Panel kategoriyasi odatda shunday ko'rinishda:
        "💙TELEGRAM🤍 🌐👤1-Baza TELEGRAM OBUNACHILAR 👥"
        "❤️ INSTAGRAM🤍 instagram coment"
    Ya'ni birinchi qism — platforma, ikkinchisi — ichki bo'lim.
    """
    raw = (raw_cat or "").strip()
    platform = _detect_platform(raw) or _detect_platform(srv_name)

    group = ""
    if platform:
        pat = _platform_aliases(platform)
        m = re.search(pat, raw, re.I) if pat else None
        if m:
            # platforma nomini olib tashlab, qolganini bo'lim deb olamiz
            rest = raw[: m.start()] + " " + raw[m.end():]
            group = _strip_emoji(rest)
        else:
            group = _strip_emoji(raw)
        # platforma nomi yana uchrasa — olib tashlaymiz
        if pat:
            group = re.sub(pat, " ", group, flags=re.I)
        group = re.sub(r"\b(ig|tg|yt|tt|tw)\b", " ", group, flags=re.I)
        group = _pretty_group(group)

    if not platform:
        platform = "Boshqa xizmatlar"

    if not group:
        group = _detect_group(srv_name) or "Boshqa"

    # imlo variantlarini to'g'rilaymiz
    group = re.sub(r"\bcoment", "comment", group, flags=re.I)

    return platform, group


def _btn(text: str, callback_data: str, style: str | None = None) -> InlineKeyboardButton:
    """Rangli (style) inline tugma — aiogram qo'llab-quvvatlamasa oddiy qaytaradi."""
    global _STYLE_OK
    if style and _STYLE_OK:
        try:
            return InlineKeyboardButton(text=text, callback_data=callback_data, style=style)
        except (TypeError, ValueError) as e:
            _STYLE_OK = False
            logger.warning(f"style qo'llab-quvvatlanmaydi: {e}")
    return InlineKeyboardButton(text=text, callback_data=callback_data)


def _detect_platform(text: str) -> str | None:
    text = text or ""
    for name, pattern in _PLATFORM_PATTERNS:
        if pattern.search(text):
            return name
    # Panel ba'zan qisqartma ishlatadi: "IG Followers", "TG Members", "YT Views"
    # Faqat KATTA harfli qisqartmalarni olamiz — "big", "tag" kabi so'zlar xato tushmasin.
    abbrev = {
        "Instagram": r"\bIG\b",
        "Telegram": r"\bTG\b",
        "YouTube": r"\bYT\b",
        "TikTok": r"\bTT\b",
        "Twitter / X": r"\bTW\b",
    }
    for name, pat in abbrev.items():
        if re.search(pat, text):
            return name
    return None


class OrderStates(StatesGroup):
    waiting_for_link = State()
    waiting_for_quantity = State()


class TopupStates(StatesGroup):
    waiting_for_receipt = State()


class AdminTopupStates(StatesGroup):
    waiting_for_pay_amount = State()


def main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛒 Buyurtma berish"), KeyboardButton(text="📞 Virtual raqam")],
            [KeyboardButton(text="💳 Balans to'ldirish"), KeyboardButton(text="📦 Buyurtmalarim")],
            [KeyboardButton(text="👥 Do'st taklif qilish"), KeyboardButton(text="👤 Profilim")],
            [KeyboardButton(text="📖 Qo'llanma"), KeyboardButton(text="☎️ Admin")],
        ],
        resize_keyboard=True,
    )


def back_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⬅️ Orqaga")]],
        resize_keyboard=True,
    )


# Menyu tugmalari — holat (state) ichida ham ishlashi kerak,
# shuning uchun ularni "state filteridan ozod" qilamiz.
MENU_BUTTONS = (
    "🛒 Buyurtma berish",
    "📞 Virtual raqam",
    "💳 Balans to'ldirish",
    "📦 Buyurtmalarim",
    "👥 Do'st taklif qilish",
    "👤 Profilim",
    "📖 Qo'llanma",
    "☎️ Admin",
    "⬅️ Orqaga",
)


def is_menu_button(text: str) -> bool:
    return (text or "").strip() in MENU_BUTTONS


async def get_cached_services() -> list[dict]:
    global _SERVICES_CACHE, _SERVICES_TS
    if not _SERVICES_CACHE or (time.time() - _SERVICES_TS > 600):
        _SERVICES_CACHE = await jap_api.get_services()
        _SERVICES_TS = time.time()
        _build_catalog(_SERVICES_CACHE)
    return _SERVICES_CACHE


async def reload_services() -> list[dict]:
    """Panel API'dan katalogni majburiy qayta yuklaydi (keshni chetlab o'tadi)."""
    global _SERVICES_CACHE, _SERVICES_TS
    services = await jap_api.get_services(strict=True)
    _SERVICES_CACHE = services
    _SERVICES_TS = time.time()
    _build_catalog(services)
    return services


async def auto_refresh_loop():
    """Fon rejimida katalogni panel bilan sinxronlab turadi.

    Panelda narx/xizmat o'zgarsa, bot hech kim bosmasa ham o'zi yangilaydi.
    Interval: SYNC_INTERVAL_MINUTES (standart 5 daqiqa).
    """
    global _SERVICES_CACHE, _SERVICES_TS
    interval = max(60, int(config.SYNC_INTERVAL_MINUTES * 60))
    await asyncio.sleep(10)  # bot to'liq ishga tushishini kutamiz
    while True:
        try:
            services = await jap_api.get_services(strict=True)
            old = {int(s.get("service", 0)): _srv_rate(s) for s in _SERVICES_CACHE}
            new = {int(s.get("service", 0)): _srv_rate(s) for s in services}
            changed = sum(1 for sid, r in new.items() if old.get(sid) != r)
            added = len(set(new) - set(old))
            removed = len(set(old) - set(new))
            _SERVICES_CACHE = services
            _SERVICES_TS = time.time()
            _build_catalog(services)
            if changed or added or removed:
                logger.info(
                    f"🔄 Katalog yangilandi: {len(services)} xizmat "
                    f"(narx o'zgargan: {changed}, yangi: {added}, o'chirilgan: {removed})"
                )
        except Exception as e:
            logger.warning(f"auto_refresh xato: {e}")
        await asyncio.sleep(interval)


def _build_catalog(services: list[dict]):
    """API'dan kelgan BARCHA xizmatlarni platforma va bo'limlar bo'yicha guruhlaydi."""
    global _BY_CAT, _PLATFORMS, _BY_PLATFORM_GROUP
    # Eslatma: _GROUP_IDS ni TOZALAMAYMIZ — ID guruh nomidan olinadi,
    # shuning uchun yangilanishdan keyin eski tugmalar ham ishlaydi.
    groups: dict[str, list[dict]] = {}
    tree: dict[str, dict[str, list[dict]]] = {}
    for s in services:
        try:
            sid = int(s.get("service", 0))
        except (TypeError, ValueError):
            continue
        if not sid:
            continue
        cat, grp = _split_panel_category(
            str(s.get("category") or ""),
            str(s.get("name") or ""),
        )
        groups.setdefault(cat, []).append(s)
        tree.setdefault(cat, {}).setdefault(grp, []).append(s)
    for items in groups.values():
        items.sort(key=_srv_rate)
    _BY_CAT = groups

    def _sort_key(c: str):
        try:
            return (0, _PLATFORM_ORDER.index(c), "")
        except ValueError:
            return (1, 0, c.lower())

    _PLATFORMS = sorted(groups.keys(), key=_sort_key)

    # Platforma -> bo'lim -> xizmatlar
    for sub in tree.values():
        for arr in sub.values():
            arr.sort(key=_srv_rate)
    _BY_PLATFORM_GROUP = {
        p: dict(sorted(sub.items(), key=lambda kv: _group_render_order(kv[0])))
        for p, sub in tree.items()
    }
    return _PLATFORMS


def _srv_rate(s: dict) -> float:
    try:
        return float(s.get("rate", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _trim(text: str, limit: int = 60) -> str:
    """Telegram tugma matni 64 baytdan oshmasligi uchun bayt bo'yicha qisqartiradi."""
    text = " ".join(str(text).split())
    if len(text.encode("utf-8")) <= limit:
        return text
    out = ""
    for ch in text:
        if len((out + ch).encode("utf-8")) > limit - 1:
            break
        out += ch
    return out.rstrip() + "…"


def translate_service_name(name: str) -> str:
    """JAP inglizcha xizmat nomini 100% tushunarli o'zbekcha ko'rinishga keltiradi."""
    replacements = [
        ("No Refill", "Kafolatsiz"),
        ("Refill: No", "Kafolatsiz"),
        ("Refill", "Kafolat"),
        ("Non Drop", "Tushmaydi"),
        ("Low Drop", "Kam tushish"),
        ("High Drop", "Ko'p tushish"),
        ("Guaranteed", "Kafolatli"),
        ("Lifetime", "Umrbod"),
        ("Followers", "Obunachilar"),
        ("Subscribers", "Obunachilar"),
        ("Members", "A'zolar"),
        ("Views", "Ko'rishlar"),
        ("Likes", "Layklar"),
        ("Reactions", "Reaksiyalar"),
        ("Comments", "Izohlar"),
        ("Shares", "Ulashishlar"),
        ("Super Fast", "Juda tezkor"),
        ("Fast", "Tezkor"),
        ("Instant", "Darhol"),
        ("Real", "Jonli"),
        ("High Quality", "Yuqori sifat"),
        ("Cheapest", "Eng arzon"),
        ("Cheap", "Arzon"),
        ("RANDOM", "Tasodifiy"),
        ("EMOJI", "Emoji"),
        ("CUSTOM", "Maxsus matnli"),
        ("Days", "kun"),
        ("Day", "kun"),
        ("Hours", "soat"),
        ("Hour", "soat"),
        ("Posts", "post"),
        ("Post", "post"),
        ("Auto", "Avto"),
        ("Start Time", "Boshlanish"),
        ("Speed", "Tezlik"),
    ]
    out = name
    for eng, uz in replacements:
        out = out.replace(eng, uz).replace(eng.lower(), uz)
    return out


def detect_panel_currency(rate_per_1000: float) -> str:
    """Panel `rate` qiymati qaysi valyutada ekanini aniqlaydi.

    1000 ta uchun USD narxi amalda 100 dan oshmaydi (ya'ni $0.10).
    Aksincha, so'mdagi narx har doim 1000 dan katta bo'ladi (masalan 13 000).
    Shu sabab PANEL_CURRENCY noto'g'ri qo'yilgan bo'lsa ham xavfsiz tomonga
    og'ib ketamiz — aks holda 13 000 so'm yana 12 800 ga ko'payib ketadi.
    """
    rate = float(rate_per_1000 or 0)
    setting = (config.PANEL_CURRENCY or "AUTO").upper()
    if setting == "USD" and rate >= 1000:
        return "UZS"
    if setting == "UZS" and 0 < rate < 100:
        return "USD"
    if setting in ("USD", "UZS"):
        return setting
    return "USD" if rate < 1000 else "UZS"


def calc_uzs_price(rate_per_1000: float, quantity: int) -> int:
    """Panel narxini so'mga aylantiradi va MARKUP_PERCENT ustama qo'shadi.

    PANEL_CURRENCY:
      - "USD"  -> rate dollar, USD_TO_UZS ga ko'paytiriladi
      - "UZS"  -> rate allaqachon so'mda
      - "AUTO" -> qiymatga qarab o'zi aniqlaydi (tavsiya etiladi)

    Har qanday holatda ham `detect_panel_currency` himoyasi ishlaydi:
    agar USD deb belgilangan bo'lsa-yu rate 1000 dan katta bo'lsa,
    u so'm deb qabul qilinadi (ikki marta ko'payib ketishining oldini oladi).
    """
    rate = float(rate_per_1000 or 0)
    # Panelda narx 0.00 bo'lsa — bu haqiqiy BEPUL sinov xizmati.
    # Panel bizdan pul yechmaydi, demak foydalanuvchidan ham yechmaymiz.
    if rate <= 0:
        return 0
    currency = detect_panel_currency(rate)
    if currency == "USD":
        rate *= config.USD_TO_UZS
    uzs_cost = (rate / 1000.0) * quantity
    uzs_with_markup = uzs_cost * (1.0 + config.MARKUP_PERCENT / 100.0)
    return max(100, int(math.ceil(uzs_with_markup / 100.0) * 100))


def is_free_rate(rate) -> bool:
    """Panel narxi 0 (yoki yo'q) — xizmat bepul."""
    try:
        return float(rate or 0) <= 0
    except (TypeError, ValueError):
        return False


def fmt_price(uzs: int, suffix: str = "") -> str:
    """0 so'm -> «🎁 BEPUL», aks holda «12 300 so'm»."""
    if not uzs:
        return "🎁 BEPUL"
    return f"{fmt_uzs(uzs)} so'm{suffix}"


def fmt_uzs(amount: int) -> str:
    return f"{amount:,}".replace(",", " ")


def esc(text) -> str:
    """HTML xavfsiz matn.

    Foydalanuvchi ismi, username'i yoki havolasi to'g'ridan-to'g'ri
    parse_mode="HTML" xabariga qo'yilsa, ular orqali `<a href=...>`
    kabi soxta havola yuborish mumkin. Bu funksiya buni to'sadi.
    """
    import html as _html

    return _html.escape(str(text if text is not None else ""), quote=False)


SPONSOR_CHANNEL = "@my_shaxsiyolam"
SPONSOR_URL = "https://t.me/my_shaxsiyolam"


async def _check_sub(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(SPONSOR_CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return True


def sub_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Kanalga obuna bo'lish", url=SPONSOR_URL)],
            [InlineKeyboardButton(text="✅ Obunani tekshirish", callback_data="check_sub")],
        ]
    )


@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(callback: types.CallbackQuery):
    if await _check_sub(callback.from_user.id):
        await callback.message.delete()
        await callback.message.answer(
            "✅ Obuna tasdiqlandi! Endi botdan bemalol foydalanishingiz mumkin.",
            reply_markup=main_kb(),
        )
    else:
        await callback.answer("❌ Siz hali kanalga obuna bo'lmadingiz!", show_alert=True)


@dp.message(CommandStart())
async def cmd_start(message: types.Message, command: CommandObject, state: FSMContext):
    await state.clear()
    u = await db.get_or_create_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    if command.args and command.args.startswith("ref_"):
        ref_str = command.args.replace("ref_", "", 1).strip()
        if ref_str.isdigit():
            ref_id = int(ref_str)
            if await db.register_referral(
                message.from_user.id, ref_id, bonus_uzs=config.REFERRAL_BONUS_UZS
            ):
                try:
                    await bot.send_message(
                        ref_id,
                        "🎁 <b>Yangi referal!</b> Do'stingiz botga qo'shildi va sizga "
                        f"<b>+{fmt_uzs(config.REFERRAL_BONUS_UZS)} so'm</b> bonus berildi!",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
    if not await _check_sub(message.from_user.id):
        await message.answer(
            "📢 <b>Botdan foydalanish uchun avval kanalimizga obuna bo'ling:</b>",
            reply_markup=sub_kb(),
            parse_mode="HTML",
        )
        return
    await message.answer(
        f"👋 Salom, <b>{esc(message.from_user.full_name)}</b>!\n\n"
        f"🚀 <b>@{config.BOT_USERNAME}</b> — Telegram, Instagram, TikTok va YouTube uchun tezkor SMM xizmatlari boti.\n\n"
        f"💰 Balansingiz: <b>{fmt_uzs(u['uzs_balance'])} so'm</b>\n"
        "👇 Kerakli bo'limni tanlang:",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "⬅️ Orqaga")
@dp.message(Command("cancel"))
async def cmd_back(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Bosh menyu 👇", reply_markup=main_kb())


@dp.message(F.text == "👥 Do'st taklif qilish")
async def btn_referral(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    cnt = await db.get_referral_count(uid)
    ref_link = f"https://t.me/{config.BOT_USERNAME}?start=ref_{uid}"
    await message.answer(
        "👥 <b>Do'stlarni taklif qiling va pul ishlang!</b>\n\n"
        "Har bir taklif qilgan do'stingiz uchun balansingizga <b>+"
        f"{fmt_uzs(config.REFERRAL_BONUS_UZS)} so'm</b> bonus tushadi!\n\n"
        f"🔗 <b>Sizning taklif havolangiz:</b>\n<code>{ref_link}</code>\n\n"
        f"📊 <b>Taklif qilgan do'stlaringiz:</b> <b>{cnt} kishi</b>",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "👤 Profilim")
async def btn_profile(message: types.Message, state: FSMContext):
    await state.clear()
    u = await db.get_or_create_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    await message.answer(
        "👤 <b>Sizning profilingiz</b>\n\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n"
        f"💰 Balans: <b>{fmt_uzs(u['uzs_balance'])} so'm</b>\n"
        f"📅 Ro'yxatdan o'tgan: {u['created_at']}",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


# --- KARTA ORQALI BALANS TO'LDIRISH (CHEK BILAN) ---

@dp.message(F.text == "💳 Balans to'ldirish")
async def btn_topup(message: types.Message, state: FSMContext):
    await state.set_state(TopupStates.waiting_for_receipt)
    cards_text = (
        f"🏦 <b>{config.CARD_1_BANK}:</b> <code>{config.CARD_1_NUMBER}</code>\n"
        f"👤 Egasi: <b>{config.CARD_1_OWNER}</b>\n"
    )
    if config.CARD_2_NUMBER:
        cards_text += (
            f"\n🏦 <b>{config.CARD_2_BANK}:</b> <code>{config.CARD_2_NUMBER}</code>\n"
            f"👤 Egasi: <b>{config.CARD_2_OWNER}</b>\n"
        )
    await message.answer(
        "💳 <b>Balansni karta orqali to'ldirish</b>\n\n"
        f"{cards_text}\n"
        "1️⃣ Yuqoridagi kartalardan biriga o'zingiz xohlagan summani o'tkazing.\n"
        "2️⃣ 📸 To'lov chekining rasmini (skrinshotini) shu yerga yuboring 👇",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.message(TopupStates.waiting_for_receipt, F.photo | F.document)
async def step_topup_receipt(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    username = f"@{message.from_user.username}" if message.from_user.username else message.from_user.full_name

    # Spam himoyasi: bir foydalanuvchi tez-tez chek yuborib adminni charchatmasin
    now = time.time()
    last = _TOPUP_LAST.get(user_id, 0.0)
    if now - last < max(0, config.TOPUP_COOLDOWN_SECONDS):
        wait = int(max(1, config.TOPUP_COOLDOWN_SECONDS - (now - last)))
        await message.answer(
            f"⏳ Iltimos, {wait} soniyadan keyin qayta yuboring.\n"
            "Chemingiz ko'rib chiqilmoqda.",
            reply_markup=main_kb(),
        )
        return
    _TOPUP_LAST[user_id] = now

    pay_id = await db.create_topup(user_id, 0)
    await state.clear()

    await message.answer(
        "⏳ <b>Chekingiz qabul qilindi!</b>\n"
        "Admin chekni ko'rib chiqmoqda, tasdiqlangach balansingizga pul tushadi va sizga xabar beriladi.",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )

    adm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Tasdiqlash (Summa kiritish)", callback_data=f"adm_pay_custom:{pay_id}"),
                InlineKeyboardButton(text="❌ Rad etish", callback_data=f"adm_pay_no:{pay_id}"),
            ]
        ]
    )
    caption = (
        f"💳 <b>Yangi to'lov cheki #{pay_id}</b>\n\n"
        f"👤 Foydalanuvchi: {esc(username)} (<code>{user_id}</code>)\n"
        "👇 Chekdagi summani ko'rib, tasdiqlang:"
    )
    for admin_id in config.ADMIN_IDS:
        try:
            if message.photo:
                await bot.send_photo(admin_id, message.photo[-1].file_id, caption=caption, reply_markup=adm_kb, parse_mode="HTML")
            elif message.document:
                await bot.send_document(admin_id, message.document.file_id, caption=caption, reply_markup=adm_kb, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Admin {admin_id} ga chek yuborishda xato: {e}")


@dp.message(TopupStates.waiting_for_receipt, ~F.text.in_(MENU_BUTTONS))
async def step_topup_wrong(message: types.Message, state: FSMContext):
    """Chek kutilyapti, lekin rasm emas — foydalanuvchini yo'naltirmiz."""
    await message.answer(
        "📸 <b>Iltimos, to'lov chekining rasmini (skrinshotini) yuboring.</b>\n\n"
        "Chekni rasm yoki fayl sifatida yuboring.\n"
        "Bekor qilish uchun <b>«⬅️ Orqaga»</b> tugmasini bosing.",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("adm_pay_custom:"))
async def cb_admin_approve_custom(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in config.ADMIN_IDS:
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    pay_id = int(callback.data.split(":", 1)[1])
    await state.set_state(AdminTopupStates.waiting_for_pay_amount)
    await state.update_data(pay_id=pay_id)
    await callback.answer()
    await callback.message.reply(
        f"💰 <b>Chek #{pay_id}</b> uchun qancha summa (so'mda) o'tkazaylik?\nMasalan: <code>15000</code>",
        parse_mode="HTML",
    )


@dp.message(AdminTopupStates.waiting_for_pay_amount, F.text, ~F.text.in_(MENU_BUTTONS))
async def step_admin_enter_amount(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    raw = message.text.replace(" ", "").replace(",", "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("⚠️ Faqat musbat raqam kiriting (masalan: `15000`).")
        return
    amount_uzs = int(raw)
    data = await state.get_data()
    pay_id = data.get("pay_id")
    await state.clear()

    # Atomik: status 'pending' -> 'approved' + balansga qo'shish.
    # Bir chek ikki marta tasdiqlansa ham balans ikki marta qo'shilmaydi.
    approved = await db.approve_topup(pay_id, amount_uzs)
    if not approved:
        await message.answer("⚠️ Bu chek allaqachon ko'rib chiqilgan.")
        return
    user_id = approved["user_id"]
    credited = amount_uzs
    await message.answer(
        f"✅ Chek #{pay_id} tasdiqlandi! Foydalanuvchi (<code>{user_id}</code>) balansiga <b>+{fmt_uzs(credited)} so'm</b> tushdi.",
        parse_mode="HTML",
    )
    try:
        await bot.send_message(
            user_id,
            f"✅ <b>To'lovingiz tasdiqlandi!</b>\nBalansingizga <b>+{fmt_uzs(credited)} so'm</b> qo'shildi.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("adm_pay_no:"))
async def cb_admin_reject_pay(callback: types.CallbackQuery):
    if callback.from_user.id not in config.ADMIN_IDS:
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    pay_id = int(callback.data.split(":", 1)[1])
    topup = await db.get_topup(pay_id)
    if not topup or not await db.set_topup_status(pay_id, "rejected"):
        await callback.answer("Bu chek allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    user_id = topup["user_id"]
    await callback.answer("❌ Rad etildi!")
    try:
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + "\n\n❌ <b>RAD ETILDI</b>",
            parse_mode="HTML",
        )
    except Exception:
        pass
    try:
        await bot.send_message(
            user_id,
            "❌ <b>To'lovingiz rad etildi.</b>\nAgar xatolik bo'lsa, adminga murojaat qiling.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
    except Exception:
        pass


# --- BUYURTMA BERISH ---

def _categories_view(page: int):
    total = len(_PLATFORMS)
    pages = max(1, math.ceil(total / PLATFORMS_PER_PAGE))
    page = max(0, min(page, pages - 1))
    start = page * PLATFORMS_PER_PAGE
    tail = min(start + PLATFORMS_PER_PAGE, total)

    rows = []
    pair: list[InlineKeyboardButton] = []
    for idx in range(start, tail):
        plat = _PLATFORMS[idx]
        label, style = _PLATFORM_META.get(plat, (plat, None))
        btn = _btn(_trim(label, 60), f"plat:{idx}", style)
        pair.append(btn)
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)

    nav = []
    if page > 0:
        nav.append(_btn("⬅️ Oldingi", f"catpage:{page-1}", "primary"))
    if page < pages - 1:
        nav.append(_btn("Keyingi ➡️", f"catpage:{page+1}", "primary"))
    if nav:
        rows.append(nav)

    if page == 0:
        rows.append([_btn("🎁 🎉 TEKIN NAKRUTKA 🎉 🎁", "freecat", "success")])

    text = (
        "🗂 <b>Xizmatlar katalogi</b>\n\n"
        "Quyidagi ijtimoiy tarmoqlardan birini tanlang.\n"
        f"Sahifa: <b>{page+1}/{pages}</b>"
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def _safe_edit(message, text: str, rows: list):
    """Xabarni tahrirlaydi; o'zgarmagan bo'lsa yoki xato bo'lsa yangi xabar yuboradi."""
    mk = InlineKeyboardMarkup(inline_keyboard=rows)
    try:
        await message.edit_text(text, reply_markup=mk, parse_mode="HTML")
        return
    except Exception as e:
        msg = str(e).lower()
        if "not modified" in msg:
            return
    try:
        await message.answer(text, reply_markup=mk, parse_mode="HTML")
    except Exception:
        logger.exception("Xabar yuborilmadi")


async def _safe_markup(message, text: str, rows: list, edit: bool = True):
    """Rangli tugmalar bilan yuboradi; xato bo'lsa oddiy tugmalarga o'tadi."""
    global _STYLE_OK
    markup = InlineKeyboardMarkup(inline_keyboard=rows)
    for attempt in (True, False):
        use_style = attempt and _STYLE_OK
        if attempt and not _STYLE_OK:
            continue
        mk = markup
        if not use_style:
            mk = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text=b.text, callback_data=b.callback_data) for b in row]
                    for row in rows
                ]
            )
        try:
            if edit:
                try:
                    await message.edit_text(text, reply_markup=mk, parse_mode="HTML")
                    return True
                except Exception:
                    pass
            await message.answer(text, reply_markup=mk, parse_mode="HTML")
            return True
        except Exception as e:
            if use_style:
                _STYLE_OK = False
                logger.warning(f"style ishlamadi, oddiy tugmalarga o'tamiz: {e}")
                continue
            logger.exception(f"Xabar yuborilmadi: {e}")
            return False
    return False


async def _send_categories(target, page: int = 0, edit: bool = False):
    try:
        services = await get_cached_services()
    except Exception as e:
        logger.exception(f"Services fetch error: {e}")
        msg = "⚠️ Xizmatlarni yuklashda xatolik. Birozdan so'ng qayta urinib ko'ring."
        if edit:
            await target.edit_text(msg)
        else:
            await target.answer(msg)
        return
    if not _PLATFORMS:
        _build_catalog(services)
    if not _PLATFORMS:
        msg = "⚠️ Hozircha xizmatlar topilmadi."
        if edit:
            await target.edit_text(msg)
        else:
            await target.answer(msg)
        return
    text, ikb = _categories_view(page)
    await _safe_markup(target, text, ikb.inline_keyboard, edit=edit)


@dp.message(F.text == "🛒 Buyurtma berish")
async def btn_order(message: types.Message, state: FSMContext):
    await state.clear()
    if not await _check_sub(message.from_user.id):
        await message.answer(
            "📢 <b>Botdan foydalanish uchun avval kanalimizga obuna bo'ling:</b>",
            reply_markup=sub_kb(),
            parse_mode="HTML",
        )
        return
    await _send_categories(message, 0)


@dp.callback_query(F.data.startswith("catpage:"))
async def cb_cat_page(callback: types.CallbackQuery):
    page = int(callback.data.split(":", 1)[1])
    await _send_categories(callback.message, page, edit=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("plat:"))
async def cb_platform(callback: types.CallbackQuery):
    """Platforma tanlandi -> ichki bo'limlar (Obunachilar, Layklar, ...)."""
    idx = int(callback.data.split(":", 1)[1])
    await _show_platform(callback.message, idx, edit=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("cat:"))
async def cb_category_legacy(callback: types.CallbackQuery):
    """Eski tugmalar uchun (chat tarixida qolgan bo'lsa)."""
    try:
        idx = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Katalog yangilandi, qaytadan oching.", show_alert=True)
        return
    await _show_platform(callback.message, idx, edit=True)
    await callback.answer()


def _free_services() -> list[dict]:
    """Barcha platformalardagi narxi 0 bo'lgan xizmatlar."""
    out: list[dict] = []
    for plat in _PLATFORMS:
        for svcs in _BY_PLATFORM_GROUP.get(plat, {}).values():
            for s in svcs:
                if is_free_rate(_srv_rate(s)):
                    out.append(s)
    return out


@dp.callback_query(F.data == "freecat")
async def cb_free_category(callback: types.CallbackQuery):
    """🎁 TEKIN NAKRUTKA — bepul xizmatlar ro'yxati."""
    services = _free_services()
    if not services:
        await callback.answer("Hozircha bepul xizmat yo'q.", show_alert=True)
        return

    rows = []
    for s in services:
        sid = int(s.get("service", 0))
        name = translate_service_name(str(s.get("name", "Xizmat")))
        label = f"🎁 {_trim(name, 40)} — BEPUL"
        rows.append([_btn(_trim(label, 60), f"srv:{sid}", "success")])
    rows.append([_btn("🔙 Orqaga", "catpage:0", "primary")])

    text = (
        "🎁 <b>TEKIN NAKRUTKA</b>\n\n"
        f"Bepul xizmatlar: <b>{len(services)}</b> ta\n\n"
        "<i>Bu xizmatlar uchun balansingizdan <b>hech qanday pul yechilmaydi</b>.</i>\n"
        "Miqdor cheklangan — har bir xizmatda min/max ko'rsatilgan."
    )
    await _safe_markup(callback.message, text, rows, edit=True)
    await callback.answer()


async def _show_platform(message, idx: int, edit: bool = True, page: int = 0):
    if idx < 0 or idx >= len(_PLATFORMS):
        await message.answer("Katalog eskirgan. Qaytadan oching: 🛒 Buyurtma berish")
        return
    plat = _PLATFORMS[idx]
    groups = _BY_PLATFORM_GROUP.get(plat, {})
    total = sum(len(v) for v in groups.values())
    if not total:
        await message.answer("Bu bo'limda xizmat yo'q.")
        return

    label, style = _PLATFORM_META.get(plat, (plat, None))
    names = list(groups.keys())
    pages = max(1, math.ceil(len(names) / GROUPS_PER_PAGE))
    page = max(0, min(page, pages - 1))
    start = page * GROUPS_PER_PAGE
    chunk = names[start:start + GROUPS_PER_PAGE]

    rows = []
    pair: list[InlineKeyboardButton] = []
    for g in chunk:
        g_label, g_style = _group_display(g)
        count = len(groups[g])
        gid = _get_gid(plat, g)
        btn = _btn(_trim(f"{g_label} ({count})", 60), f"grp:{idx}:{gid}", g_style)
        pair.append(btn)
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)

    nav = []
    if page > 0:
        nav.append(_btn("⬅️", f"platp:{idx}:{page-1}", "primary"))
    if page < pages - 1:
        nav.append(_btn("➡️", f"platp:{idx}:{page+1}", "primary"))
    if nav:
        rows.append(nav)
    rows.append([_btn("🔙 Orqaga", "catpage:0", "primary")])

    text = (
        f"{esc(label)} — <b>{esc(plat)}</b>\n\n"
        f"📦 Jami xizmatlar: <b>{total}</b> ta\n"
        f"Bo'limlar: <b>{len(names)}</b> ta · Sahifa: <b>{page+1}/{pages}</b>\n\n"
        "Bo'limni tanlang 👇"
    )
    await _safe_markup(message, text, rows, edit=edit)


@dp.callback_query(F.data.startswith("platp:"))
async def cb_platform_page(callback: types.CallbackQuery):
    parts = callback.data.split(":")
    idx = int(parts[1])
    page = int(parts[2]) if len(parts) > 2 else 0
    await _show_platform(callback.message, idx, edit=True, page=page)
    await callback.answer()


@dp.callback_query(F.data.startswith("grp:"))
async def cb_group(callback: types.CallbackQuery):
    """Bo'lim tanlandi -> xizmatlar ro'yxati (sahifalab)."""
    parts = callback.data.split(":")
    if len(parts) < 3:
        await callback.answer("Xato.", show_alert=True)
        return
    try:
        pidx = int(parts[1])
    except ValueError:
        await callback.answer("Xato.", show_alert=True)
        return
    gid = parts[2]
    page = int(parts[3]) if len(parts) > 3 else 0
    if pidx < 0 or pidx >= len(_PLATFORMS):
        await callback.answer("Katalog yangilandi, qaytadan oching.", show_alert=True)
        return
    plat = _PLATFORMS[pidx]
    group = _resolve_gid(plat, gid)
    if group is None:
        await callback.answer("Bo'lim topilmadi, qaytadan oching.", show_alert=True)
        return

    groups = _BY_PLATFORM_GROUP.get(plat, {})
    services = groups.get(group, [])
    if not services:
        await callback.answer("Xizmat yo'q.", show_alert=True)
        return

    pages = max(1, math.ceil(len(services) / SERVICES_PER_PAGE))
    page = max(0, min(page, pages - 1))
    start = page * SERVICES_PER_PAGE
    chunk = services[start:start + SERVICES_PER_PAGE]

    rows = []
    for s in chunk:
        sid = int(s.get("service", 0))
        name = translate_service_name(str(s.get("name", "Xizmat")))
        price = calc_uzs_price(_srv_rate(s), 1000)
        price_txt = "🎁 BEPUL" if price == 0 else f"{fmt_uzs(price)} so'm"
        label = f"{_trim(name, 38)} — {price_txt}"
        rows.append([InlineKeyboardButton(text=_trim(label, 62), callback_data=f"srv:{sid}")])

    g_label, g_style = _group_display(group)
    nav = []
    if page > 0:
        nav.append(_btn("⬅️", f"grp:{pidx}:{gid}:{page-1}", "primary"))
    if page < pages - 1:
        nav.append(_btn("➡️", f"grp:{pidx}:{gid}:{page+1}", "primary"))
    if nav:
        rows.append(nav)
    rows.append([_btn("🔙 Orqaga", f"plat:{pidx}", "primary")])

    text = (
        f"{esc(g_label)} · <b>{esc(plat)}</b>\n\n"
        f"Xizmatlar: <b>{len(services)}</b> ta · Sahifa: <b>{page+1}/{pages}</b>\n"
        "Narxlar 1 000 ta uchun ko'rsatilgan 👇"
    )
    await _safe_markup(callback.message, text, rows, edit=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("srv:"))
async def cb_service(callback: types.CallbackQuery, state: FSMContext):
    sid = int(callback.data.split(":", 1)[1])
    srv = None
    try:
        services = await get_cached_services()
        srv = next((x for x in services if int(x.get("service", 0)) == sid), None)
    except Exception as e:
        logger.exception(f"Service lookup error: {e}")
    if not srv:
        await callback.answer("Xizmat topilmadi.", show_alert=True)
        return

    uz_name = translate_service_name(str(srv.get("name", "")))
    uzs_1k = calc_uzs_price(float(srv.get("rate", 0)), 1000)
    await state.set_state(OrderStates.waiting_for_quantity)
    await state.update_data(
        service_id=sid,
        service_name=uz_name,
        rate=float(srv.get("rate", 0)),
        min_q=int(srv.get("min", 10)),
        max_q=int(srv.get("max", 10000)),
    )
    price_line = (
        "🎁 <b>BEPUL</b> — sinov uchun tekin xizmat"
        if uzs_1k == 0
        else f"💰 <b>Narxi:</b> {fmt_uzs(uzs_1k)} so'm (1 000 ta uchun)"
    )
    await callback.message.answer(
        f"📌 <b>{esc(uz_name)}</b>\n\n"
        f"{price_line}\n"
        f"📉 <b>Min:</b> {srv.get('min')} | 📈 <b>Max:</b> {srv.get('max')}\n"
        f"⏱ <b>Boshlanish vaqti:</b> 0–1 soat ichida\n"
        f"🚀 <b>Bajarilish tezligi:</b> 10K–100K / kun\n\n"
        f"🔢 <b>1-qadam:</b> Nechta urmoqchisiz? Miqdorni yozing (<b>{srv.get('min')}</b> – <b>{srv.get('max')}</b>) 👇",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@dp.message(OrderStates.waiting_for_quantity, F.text, ~F.text.in_(MENU_BUTTONS))
async def step_quantity(message: types.Message, state: FSMContext):
    if not message.text.strip().isdigit():
        await message.answer("⚠️ Faqat raqam kiriting.")
        return
    qty = int(message.text.strip())
    data = await state.get_data()
    if qty < data["min_q"] or qty > data["max_q"]:
        await message.answer(f"⚠️ Miqdor {data['min_q']} dan {data['max_q']} gacha bo'lishi kerak.")
        return

    uzs_needed = calc_uzs_price(data["rate"], qty)
    await state.update_data(quantity=qty, uzs_needed=uzs_needed)
    await state.set_state(OrderStates.waiting_for_link)
    if uzs_needed == 0:
        price_line = "🎁 <b>BEPUL</b> — balansingizdan pul yechilmaydi."
    else:
        price_line = f"💰 <b>{qty} ta</b> uchun aniq narx: <b>{fmt_uzs(uzs_needed)} so'm</b>"
    await message.answer(
        f"{price_line}\n\n"
        "🔗 <b>2-qadam:</b> Qaysi video, kanal yoki akkauntga uramiz? Havolani (link) yuboring\n"
        "<i>(Masalan: https://t.me/kanal yoki https://instagram.com/...)</i> 👇",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.message(OrderStates.waiting_for_link, F.text, ~F.text.in_(MENU_BUTTONS))
async def step_link(message: types.Message, state: FSMContext):
    link = message.text.strip()
    if not (link.startswith("http://") or link.startswith("https://") or link.startswith("@")):
        await message.answer("⚠️ To'g'ri havola yuboring (masalan: `https://t.me/...` yoki `@kanal`).")
        return
    data = await state.get_data()
    qty = data["quantity"]
    uzs_needed = data["uzs_needed"]
    await state.update_data(link=link)
    confirm_label = "✅ Tasdiqlash (🎁 BEPUL)" if uzs_needed == 0 else f"✅ Tasdiqlash ({fmt_uzs(uzs_needed)} so'm)"
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=confirm_label, callback_data="confirm_order")],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_order")],
        ]
    )
    sum_line = (
        "💰 <b>Yechiladigan summa:</b> <b>🎁 BEPUL (0 so'm)</b>"
        if uzs_needed == 0
        else f"💰 <b>Yechiladigan summa:</b> <b>{fmt_uzs(uzs_needed)} so'm</b>"
    )
    await message.answer(
        "🧾 <b>Buyurtmani tasdiqlaysizmi?</b>\n\n"
        f"📌 <b>Xizmat:</b> {esc(data['service_name'])}\n"
        f"🔢 <b>Miqdor:</b> {qty} ta\n"
        f"🔗 <b>Havola:</b> {esc(link)}\n"
        f"{sum_line}",
        reply_markup=ikb,
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "cancel_order")
async def cb_cancel_order(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer("Bekor qilindi.")
    await callback.message.edit_text("❌ Buyurtma bekor qilindi.")


@dp.callback_query(F.data == "confirm_order")
async def cb_confirm_order(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data or "quantity" not in data:
        await callback.answer("Buyurtma muddati tugagan, qaytadan boshlang.", show_alert=True)
        return
    qty = data["quantity"]
    uzs_needed = data["uzs_needed"]
    user_id = callback.from_user.id

    # --- NARXNI QAYTA TEKSHIRISH ---
    # Foydalanuvchi narxni ko'rganidan keyin panel narxni o'zgartirgan bo'lishi mumkin.
    # Panel bizdan yechadigan narx oshgan bo'lsa, eski (arzon) narxdan SOTMAYMIZ.
    fresh = None
    try:
        services = None
        # Kesh eskirgan bo'lsa — panelga MAJBURIY so'rov (eskirgan narxdan sotmaslik).
        # Panel javob bermasa — eski kesh bilan davom etamiz (buyurtmani to'xtatmaymiz).
        if time.time() - _SERVICES_TS > max(0, config.CONFIRM_REFRESH_SECONDS):
            try:
                services = await reload_services()
            except Exception as e:
                logger.warning(f"tasdiqlashda panelga ulanish xato, kesh ishlatiladi: {e}")
                services = _SERVICES_CACHE or await get_cached_services()
        else:
            services = await get_cached_services()
        fresh = next(
            (x for x in services if int(x.get("service", 0)) == int(data["service_id"])),
            None,
        )
    except Exception as e:
        logger.warning(f"narxni qayta tekshirishda xato: {e}")

    if fresh is None:
        await state.clear()
        await callback.answer()
        await callback.message.edit_text(
            "⚠️ <b>Bu xizmat endi mavjud emas.</b>\n\n"
            "Panelda o'chirilgan bo'lishi mumkin. Katalogni qaytadan oching.",
            parse_mode="HTML",
        )
        return

    current_rate = float(fresh.get("rate", 0) or 0)
    current_price = calc_uzs_price(current_rate, qty)
    if current_price != uzs_needed:
        await state.update_data(rate=current_rate, uzs_needed=current_price)
        if current_price == 0:
            new_line = "🎁 <b>Endi BEPUL!</b>"
        elif current_price > uzs_needed:
            new_line = (
                f"⚠️ <b>Narx oshdi:</b> {fmt_uzs(uzs_needed)} so'm → "
                f"<b>{fmt_uzs(current_price)} so'm</b>"
            )
        else:
            new_line = (
                f"✅ <b>Narx tushdi:</b> {fmt_uzs(uzs_needed)} so'm → "
                f"<b>{fmt_uzs(current_price)} so'm</b>"
            )
        ikb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=(
                            "✅ Yangi narxda tasdiqlash (BEPUL)"
                            if current_price == 0
                            else f"✅ Yangi narxda tasdiqlash ({fmt_uzs(current_price)} so'm)"
                        ),
                        callback_data="confirm_order",
                    )
                ],
                [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_order")],
            ]
        )
        await callback.answer()
        await callback.message.edit_text(
            f"{new_line}\n\n"
            f"📌 Xizmat: {esc(data['service_name'])}\n"
            f"🔢 Miqdor: <b>{qty} ta</b>\n\n"
            "<i>Panel narxi o'zgargani uchun yangilandi. Tasdiqlaysizmi?</i>",
            reply_markup=ikb,
            parse_mode="HTML",
        )
        return

    u = await db.get_or_create_user(user_id, callback.from_user.username, callback.from_user.full_name)
    # Bepul xizmat (0 so'm) — balans umuman tekshirilmaydi va yechilmaydi
    if uzs_needed > 0 and u["uzs_balance"] < uzs_needed:
        await state.clear()
        await callback.answer("❌ Balans yetarli emas!", show_alert=True)
        await callback.message.answer(
            f"❌ Balansingiz yetarli emas!\n"
            f"Kerak: <b>{fmt_uzs(uzs_needed)} so'm</b> | Sizda: <b>{fmt_uzs(u['uzs_balance'])} so'm</b>\n\n"
            "Avval <b>«💳 Balans to'ldirish»</b> tugmasi orqali balansni to'ldiring.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return

    if uzs_needed > 0 and not await db.deduct_balance(user_id, uzs_needed):
        await state.clear()
        await callback.answer("❌ Balans yetarli emas.", show_alert=True)
        return

    await callback.answer("⏳ Buyurtma yuborilmoqda...")
    jap_order_id = None
    try:
        res = await jap_api.add_order(data["service_id"], data["link"], qty)
        if not isinstance(res, dict) or res.get("error") or not res.get("order"):
            raise RuntimeError(f"JAP add_order javobi xato: {res}")
        jap_order_id = int(res["order"])
        await db.create_order(
            user_id,
            jap_order_id,
            data["service_id"],
            data["service_name"],
            data["link"],
            qty,
            uzs_needed,
        )
    except Exception as e:
        logger.exception(f"JAP add_order error: {e}")
        if uzs_needed > 0:
            await db.add_balance(user_id, uzs_needed)
        await state.clear()
        extra = ""
        if jap_order_id:
            extra = f"\n⚠️ Panel buyurtma ID: <code>{jap_order_id}</code> — adminga xabar bering."
        refund_note = "balansingiz qaytarildi" if uzs_needed > 0 else "bepul buyurtma edi, pul yechilmagan"
        await callback.message.edit_text(
            f"⚠️ Buyurtma yuborishda xatolik yuz berdi, {refund_note}." + extra,
            parse_mode="HTML",
        )
        return

    await state.clear()
    asyncio.create_task(_watch_order_completion(jap_order_id, user_id, data["service_name"], qty, uzs_needed))
    price_line = (
        "💰 Yechilgan summa: <b>🎁 BEPUL (0 so'm)</b>"
        if uzs_needed == 0
        else f"💰 Yechilgan summa: <b>{fmt_uzs(uzs_needed)} so'm</b>"
    )
    await callback.message.edit_text(
        f"✅ <b>Buyurtma qabul qilindi!</b>\n\n"
        f"🆔 Buyurtma ID: <code>{jap_order_id}</code>\n"
        f"🔢 Miqdor: <b>{qty} ta</b>\n"
        f"{price_line}\n\n"
        "⏳ Bajarilishi bilan sizga xabar beramiz!",
        parse_mode="HTML",
    )


@dp.message(F.text == "📦 Buyurtmalarim")
async def btn_my_orders(message: types.Message, state: FSMContext):
    await state.clear()
    orders = await db.get_user_orders(message.from_user.id, limit=10)
    if not orders:
        await message.answer("📦 Sizda hali buyurtmalar yo'q.", reply_markup=main_kb())
        return
    lines = ["📦 <b>Oxirgi buyurtmalaringiz:</b>\n"]
    refill_btns = []
    for o in orders:
        paid_txt = fmt_price(int(o["uzs_paid"] or 0))
        lines.append(
            f"• <code>#{o['jap_order_id']}</code> | {esc(str(o['service_name'])[:26])} | "
            f"{o['quantity']} ta | {paid_txt} | {esc(o['status'])}"
        )
        refill_btns.append(
            InlineKeyboardButton(text=f"♻️ Refill #{o['jap_order_id']}", callback_data=f"refill:{o['jap_order_id']}")
        )
    ikb_rows = [refill_btns[i : i + 2] for i in range(0, len(refill_btns), 2)]
    await message.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=ikb_rows) if ikb_rows else main_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("refill:"))
async def cb_refill_order(callback: types.CallbackQuery):
    try:
        jap_order_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Xato so'rov.", show_alert=True)
        return
    # Egalik tekshiruvi: faqat o'z buyurtmangizni tiklaysiz
    order = await db.get_order(jap_order_id)
    if not order or int(order["user_id"]) != callback.from_user.id:
        await callback.answer("⛔ Bu buyurtma sizga tegishli emas.", show_alert=True)
        return
    try:
        res = await jap_api.refill_order(jap_order_id)
        if isinstance(res, dict) and res.get("error"):
            await callback.answer("⚠️ Bu buyurtma uchun Refill mavjud emas yoki muddati tugagan.", show_alert=True)
        else:
            await callback.answer("♻️ Qayta tiklash (Refill) so'rovi yuborildi!", show_alert=True)
    except Exception:
        await callback.answer("⚠️ Refill so'rovida xatolik yuz berdi.", show_alert=True)


@dp.message(F.text == "📖 Qo'llanma")
async def btn_guide(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "📖 <b>Qo'llanma va tez-tez so'raladigan savollar:</b>\n\n"
        "1️⃣ <b>Link (havola) qanday olinadi?</b>\n"
        "• Telegram: kanal/guruh yoki post ustiga bosib <i>Havolani nusxalash</i>.\n"
        "• Instagram / TikTok / YouTube: profil yoki video ustidagi 3 nuqta → <i>Ulashish → Havolani nusxalash</i>.\n\n"
        "2️⃣ <b>Buyurtma qancha vaqtda ketadi?</b>\n"
        "Odatda 1–15 daqiqa ichida boshlanadi. Katta hajmdagi buyurtmalar 1–24 soat ichida bosqichma-bosqich bajariladi.\n\n"
        "3️⃣ <b>Garant (Kafolat) nima?</b>\n"
        "• ♻️ <b>30/60/90/365 Kun / Umrbod</b> — agar obunachi tushib ketsa, <b>📦 Buyurtmalarim</b> ichidagi <b>♻️ Refill</b> tugmasi orqali bepul qayta tiklanadi.\n"
        "• 🔥 <b>Arzon / ⚡ Kafolatsiz</b> — arzon narxli, lekin tushib ketsa qayta tiklanmaydi.\n\n"
        "4️⃣ <b>Buyurtma bekor bo'lsa nima bo'ladi?</b>\n"
        "Pul avtomatik tarzda balansingizga qaytariladi!",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "☎️ Admin")
async def btn_admin_contact(message: types.Message, state: FSMContext):
    await state.clear()
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✍️ Adminga yozish", url="https://t.me/wenzone72")]
        ]
    )
    await message.answer(
        "☎️ <b>Admin bilan bog'lanish</b>\n\n"
        "Savol, taklif yoki to'lov/buyurtma bo'yicha muammo bo'lsa, adminga yozing: @wenzone72",
        reply_markup=ikb,
        parse_mode="HTML",
    )


VNUM_PRODUCTS = [
    ("telegram", "📱 Telegram"),
    ("whatsapp", "💬 WhatsApp"),
    ("instagram", "📸 Instagram"),
    ("tiktok", "🎵 TikTok"),
    ("facebook", "📘 Facebook"),
    ("twitter", "🐦 Twitter / X"),
    ("google", "🔍 Google / Gmail"),
    ("youtube", "▶️ YouTube"),
    ("discord", "💜 Discord"),
    ("tinder", "🔥 Tinder"),
    ("uber", "🚕 Uber"),
    ("amazon", "🛒 Amazon"),
    ("paypal", "💳 PayPal"),
    ("line", "💚 Line"),
    ("viber", "📞 Viber"),
    ("signal", "🔒 Signal"),
    ("snapchat", "👻 Snapchat"),
    ("microsoft", "🪟 Microsoft"),
    ("openai", "🤖 OpenAI / ChatGPT"),
    ("steam", "🎮 Steam"),
]

# 5SIM davlat kodlari -> bayroq
_VNUM_FLAGS = {
    "russia": "🇷🇺",
    "indonesia": "🇮🇩",
    "kazakhstan": "🇰🇿",
    "uzbekistan": "🇺🇿",
    "usa": "🇺🇸",
    "england": "🇬🇧",
    "philippines": "🇵🇭",
    "india": "🇮🇳",
    "vietnam": "🇻🇳",
    "malaysia": "🇲🇾",
    "brazil": "🇧🇷",
    "china": "🇨🇳",
    "germany": "🇩🇪",
    "france": "🇫🇷",
    "spain": "🇪🇸",
    "italy": "🇮🇹",
    "poland": "🇵🇱",
    "ukraine": "🇺🇦",
    "turkey": "🇹🇷",
    "egypt": "🇪🇬",
    "nigeria": "🇳🇬",
    "kenya": "🇰🇪",
    "thailand": "🇹🇭",
    "bangladesh": "🇧🇩",
    "pakistan": "🇵🇰",
    "netherlands": "🇳🇱",
    "canada": "🇨🇦",
    "mexico": "🇲🇽",
    "argentina": "🇦🇷",
    "colombia": "🇨🇴",
    "romania": "🇷🇴",
    "sweden": "🇸🇪",
    "finland": "🇫🇮",
    "norway": "🇳🇴",
    "denmark": "🇩🇰",
    "portugal": "🇵🇹",
    "greece": "🇬🇷",
    "czech": "🇨🇿",
    "hungary": "🇭🇺",
    "bulgaria": "🇧🇬",
    "serbia": "🇷🇸",
    "israel": "🇮🇱",
    "uae": "🇦🇪",
    "saudiarabia": "🇸🇦",
    "southafrica": "🇿🇦",
    "hongkong": "🇭🇰",
    "kyrgyzstan": "🇰🇬",
    "tajikistan": "🇹🇯",
    "turkmenistan": "🇹🇲",
    "azerbaijan": "🇦🇿",
    "armenia": "🇦🇲",
    "georgia": "🇬🇪",
    "moldova": "🇲🇩",
    "belarus": "🇧🇾",
    "lithuania": "🇱🇹",
    "latvia": "🇱🇻",
    "estonia": "🇪🇪",
    "ireland": "🇮🇪",
    "switzerland": "🇨🇭",
    "austria": "🇦🇹",
    "belgium": "🇧🇪",
    "croatia": "🇭🇷",
    "slovakia": "🇸🇰",
    "slovenia": "🇸🇮",
    "macedonia": "🇲🇰",
    "albania": "🇦🇱",
    "bosnia": "🇧🇦",
    "montenegro": "🇲🇪",
    "cyprus": "🇨🇾",
    "malta": "🇲🇹",
    "iceland": "🇮🇸",
    "luxembourg": "🇱🇺",
    "singapore": "🇸🇬",
    "japan": "🇯🇵",
    "southkorea": "🇰🇷",
    "taiwan": "🇹🇼",
    "macao": "🇲🇴",
    "cambodia": "🇰🇭",
    "laos": "🇱🇦",
    "myanmar": "🇲🇲",
    "nepal": "🇳🇵",
    "srilanka": "🇱🇰",
    "maldives": "🇲🇻",
    "mongolia": "🇲🇳",
    "brunei": "🇧🇳",
    "australia": "🇦🇺",
    "newzealand": "🇳🇿",
    "fiji": "🇫🇯",
    "morocco": "🇲🇦",
    "algeria": "🇩🇿",
    "tunisia": "🇹🇳",
    "libya": "🇱🇾",
    "sudan": "🇸🇩",
    "ethiopia": "🇪🇹",
    "ghana": "🇬🇭",
    "senegal": "🇸🇳",
    "ivorycoast": "🇨🇮",
    "cameroon": "🇨🇲",
    "uganda": "🇺🇬",
    "tanzania": "🇹🇿",
    "mozambique": "🇲🇿",
    "zambia": "🇿🇲",
    "zimbabwe": "🇿🇼",
    "angola": "🇦🇴",
    "rwanda": "🇷🇼",
    "madagascar": "🇲🇬",
    "mauritius": "🇲🇺",
    "botswana": "🇧🇼",
    "namibia": "🇳🇦",
    "chile": "🇨🇱",
    "peru": "🇵🇪",
    "ecuador": "🇪🇨",
    "venezuela": "🇻🇪",
    "bolivia": "🇧🇴",
    "paraguay": "🇵🇾",
    "uruguay": "🇺🇾",
    "guatemala": "🇬🇹",
    "honduras": "🇭🇳",
    "costarica": "🇨🇷",
    "panama": "🇵🇦",
    "cuba": "🇨🇺",
    "dominicanrepublic": "🇩🇴",
    "puertorico": "🇵🇷",
    "jamaica": "🇯🇲",
    "haiti": "🇭🇹",
    "qatar": "🇶🇦",
    "kuwait": "🇰🇼",
    "oman": "🇴🇲",
    "bahrain": "🇧🇭",
    "jordan": "🇯🇴",
    "lebanon": "🇱🇧",
    "iraq": "🇮🇶",
    "iran": "🇮🇷",
}

# 5SIM API'dan olingan davlat nomlari (kesh)
_VNUM_COUNTRY_NAMES: dict[str, str] = {}
_VNUM_COUNTRY_TS: float = 0.0


async def _vnum_country_names() -> dict[str, str]:
    """5SIM'dan barcha davlatlar nomini oladi (kuniga bir marta)."""
    global _VNUM_COUNTRY_NAMES, _VNUM_COUNTRY_TS
    if _VNUM_COUNTRY_NAMES and (time.time() - _VNUM_COUNTRY_TS < 86400):
        return _VNUM_COUNTRY_NAMES
    try:
        data = await fivesim_api.get_countries()
        if isinstance(data, dict) and not data.get("error"):
            names = {}
            for code, info in data.items():
                if isinstance(info, dict):
                    nm = info.get("text_en") or info.get("text") or code
                else:
                    nm = info
                nm = str(nm or code).strip()
                names[str(code)] = nm[:1].upper() + nm[1:]
            if names:
                _VNUM_COUNTRY_NAMES = names
                _VNUM_COUNTRY_TS = time.time()
    except Exception as e:
        logger.warning(f"5SIM countries olinmadi: {e}")
    return _VNUM_COUNTRY_NAMES


def _vnum_country_label(code: str) -> str:
    flag = _VNUM_FLAGS.get(code)
    name = _VNUM_COUNTRY_NAMES.get(code) or code.replace("_", " ").capitalize()
    if flag:
        return f"{flag} {name}"
    return f"🏳️ {name}"


def _vnum_price_uzs(cost_rub: float) -> int:
    """5SIM narxi (RUB) -> so'm + ustama, 100 so'mga yaxlitlangan."""
    uzs = cost_rub * config.RUB_TO_UZS * (1.0 + config.VNUM_MARKUP_PERCENT / 100.0)
    return max(1000, int(math.ceil(uzs / 100.0) * 100))


# Yopilgan virtual raqam buyurtmalari — pul ikki marta qaytarilmasligi uchun
_VNUM_DONE: set[int] = set()
# Buyurtma ID -> egasi (begona foydalanuvchi tegmasligi uchun)
_VNUM_OWNER: dict[int, int] = {}
# Bir vaqtda ikki marta sotib olishdan himoya
_VNUM_BUSY: set[int] = set()


def _vnum_products_kb() -> InlineKeyboardMarkup:
    rows = []
    pair: list[InlineKeyboardButton] = []
    for key, label in VNUM_PRODUCTS:
        pair.append(InlineKeyboardButton(text=label, callback_data=f"vnum:{key}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _vnum_maintenance_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✍️ Adminga yozish", url="https://t.me/wenzone72")]
        ]
    )


VNUM_MAINTENANCE_TEXT = (
    "🛠 <b>Virtual raqamlar — ta'mirlash ishlari</b>\n\n"
    "Hozircha bu bo'lim vaqtincha ishlamayapti.\n"
    "Biz raqam provayderini almashtiryapmiz — narxlar va mavjud raqamlar "
    "tekshirilmoqda.\n\n"
    "⏳ <b>Tez orada ishga tushadi.</b>\n\n"
    "Bu vaqt ichida SMM xizmatlarimiz (obunachilar, layklar, ko'rishlar) "
    "to'liq ishlayapti.\n\n"
    "Savolingiz bo'lsa, adminga yozing 👇"
)


@dp.message(F.text == "📞 Virtual raqam")
async def btn_virtual_numbers(message: types.Message, state: FSMContext):
    await state.clear()
    if config.VNUM_MAINTENANCE:
        await message.answer(
            VNUM_MAINTENANCE_TEXT,
            reply_markup=_vnum_maintenance_kb(),
            parse_mode="HTML",
        )
        return
    if not config.FIVESIM_API_KEY:
        await message.answer(
            "⚠️ <b>Virtual raqamlar hozircha o'chirilgan.</b>\n\n"
            "Admin <code>FIVESIM_API_KEY</code> ni sozlashi kerak.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return
    await message.answer(
        "📞 <b>Virtual raqamlar (SMS aktivatsiya)</b>\n\n"
        "Qaysi xizmat uchun raqam kerak?\n"
        "<i>Narxlar avtomatik hisoblanadi va balansingizdan yechiladi.</i>",
        reply_markup=_vnum_products_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("vnum:"))
async def cb_vnum_service(callback: types.CallbackQuery):
    if config.VNUM_MAINTENANCE:
        await callback.answer("🛠 Bo'lim ta'mirlashda.", show_alert=True)
        return
    product = callback.data.split(":", 1)[1]
    await callback.answer("⏳ Narxlar yuklanmoqda...")
    try:
        await _vnum_country_names()
    except Exception:
        pass
    net_error = False
    try:
        data = await fivesim_api.get_prices(product)
        if isinstance(data, dict) and data.get("error"):
            net_error = True
    except Exception as e:
        logger.exception(f"5SIM prices xato: {e}")
        data = {}
        net_error = True
    prod_data = data.get(product, {}) if isinstance(data, dict) else {}
    if not prod_data and isinstance(data, dict) and not data.get(product):
        # ba'zi javoblar to'g'ridan-to'g'ri davlatlar bilan keladi
        vals = [v for k, v in data.items() if k not in ("error", "message")]
        if vals and all(isinstance(v, dict) for v in vals):
            prod_data = {k: v for k, v in data.items() if k not in ("error", "message")}

    found = []
    for code, c_info in (prod_data or {}).items():
        min_cost_rub = None
        if isinstance(c_info, dict):
            for op_info in c_info.values():
                if not isinstance(op_info, dict):
                    continue
                try:
                    count = int(op_info.get("count", 0))
                except (TypeError, ValueError):
                    count = 0
                if count <= 0:
                    continue
                try:
                    cost = float(op_info.get("cost", 0))
                except (TypeError, ValueError):
                    cost = 0
                if cost > 0 and (min_cost_rub is None or cost < min_cost_rub):
                    min_cost_rub = cost
        if min_cost_rub is None:
            continue
        found.append((_vnum_price_uzs(min_cost_rub), code, min_cost_rub))

    # Arzonidan qimmatiga; Telegram bir xabarda 100 tugmadan ko'pini qabul qilmaydi
    found.sort(key=lambda x: x[0])
    total = len(found)
    max_rows = 60
    shown = found[:max_rows]

    label = dict(VNUM_PRODUCTS).get(product, product.capitalize())
    if not shown:
        if net_error:
            text = (
                f"⚠️ <b>5SIM serveriga ulanib bo'lmadi</b>\n\n"
                f"<i>Xizmat: {label}</i>\n\n"
                "Sabablari:\n"
                "• 5SIM API kaliti noto'g'ri yoki muddati tugagan\n"
                "• Server vaqtincha ishlamayapti\n\n"
                "Admin <code>/fivesim</code> buyrug'i bilan holatni tekshirsin."
            )
        else:
            text = (
                f"⚠️ <b>{label}</b> uchun hozircha bo'sh raqam yo'q.\n\n"
                "Boshqa xizmat yoki keyinroq urinib ko'ring."
            )
        await _safe_edit(
            callback.message,
            text,
            [[InlineKeyboardButton(text="🔙 Orqaga", callback_data="vnum_back")]],
        )
        return

    rows = []
    for uzs_price, code, _rub in shown:
        rows.append([
            InlineKeyboardButton(
                text=f"{_vnum_country_label(code)} — {fmt_uzs(uzs_price)} so'm",
                callback_data=f"vbuy:{product}:{code}",
            )
        ])
    rows.append([InlineKeyboardButton(text="🔙 Orqaga", callback_data="vnum_back")])

    text = (
        f"📞 <b>{label}</b> — davlatni tanlang\n\n"
        f"Mavjud davlatlar: <b>{total}</b> ta\n"
        f"<i>Eng arzonlari yuqorida. Narx ustama bilan.</i>"
    )
    await _safe_edit(callback.message, text, rows)


@dp.callback_query(F.data == "vnum_back")
async def cb_vnum_back(callback: types.CallbackQuery):
    if config.VNUM_MAINTENANCE:
        await _safe_edit(
            callback.message,
            VNUM_MAINTENANCE_TEXT,
            _vnum_maintenance_kb().inline_keyboard,
        )
        await callback.answer()
        return
    await _safe_edit(
        callback.message,
        "📞 <b>Virtual raqamlar (SMS aktivatsiya)</b>\n\n"
        "Qaysi xizmat uchun raqam kerak?",
        _vnum_products_kb().inline_keyboard,
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("vbuy:"))
async def cb_vnum_buy(callback: types.CallbackQuery):
    """Raqam sotib olish. NARX faqat serverda hisoblanadi — callback'ga ishonmaymiz."""
    parts = callback.data.split(":")
    if len(parts) < 3:
        await callback.answer("Xato so'rov.", show_alert=True)
        return
    product, country = parts[1], parts[2]
    user_id = callback.from_user.id

    if config.VNUM_MAINTENANCE:
        await callback.answer("🛠 Bo'lim ta'mirlashda. Tez orada ishga tushadi.", show_alert=True)
        return

    if not config.FIVESIM_API_KEY:
        await callback.answer("⚠️ Virtual raqamlar hozircha o'chirilgan (admin sozlashi kerak).", show_alert=True)
        return

    # --- NARXNI SERVERDA QAYTA HISOBLAYMIZ ---
    # Foydalanuvchi callback'idagi narxga HECH QACHON ishonmaymiz.
    try:
        prices = await fivesim_api.get_prices(product)
    except Exception as e:
        logger.warning(f"5SIM narx olish xato: {e}")
        await callback.answer("⚠️ Narxni tekshirib bo'lmadi. Keyinroq urinib ko'ring.", show_alert=True)
        return

    # Narx AYNAN tanlangan davlat uchun hisoblanadi (eng arzon davlat emas!)
    product_data = prices.get(product, {}) if isinstance(prices, dict) else {}
    country_data = product_data.get(country, {}) if isinstance(product_data, dict) else {}
    min_cost_rub = None
    for op_info in (country_data or {}).values():
        if not isinstance(op_info, dict):
            continue
        try:
            count = int(op_info.get("count", 0))
            cost = float(op_info.get("cost", 0))
        except (TypeError, ValueError):
            continue
        if count <= 0 or cost <= 0:
            continue
        if min_cost_rub is None or cost < min_cost_rub:
            min_cost_rub = cost

    if min_cost_rub is None:
        await callback.answer(
            "⚠️ Bu davlatda raqam tugagan. Boshqa davlat tanlang.", show_alert=True
        )
        return

    uzs_price = _vnum_price_uzs(min_cost_rub)

    # Ketma-ket ikki marta bosishdan himoya (ikki raqam sotib olinmasin)
    if user_id in _VNUM_BUSY:
        await callback.answer("⏳ Oldingi so'rov bajarilmoqda...", show_alert=True)
        return
    _VNUM_BUSY.add(user_id)
    try:
        bal = await db.get_balance(user_id)
        if bal < uzs_price:
            await callback.answer(
                f"❌ Balans yetarli emas! Kerak: {fmt_uzs(uzs_price)} so'm", show_alert=True
            )
            return

        try:
            res = await fivesim_api.buy_number(country, product)
        except Exception as e:
            logger.exception(f"5SIM buy xato: {e}")
            res = {"error": str(e)}

        if not isinstance(res, dict) or res.get("error") or not res.get("id"):
            err = ""
            if isinstance(res, dict):
                err = str(res.get("error") or "")
            alert = "⚠️ Hozircha bu davlatda bo'sh raqam yo'q. Boshqasini tanlang."
            if "no free phones" in err.lower() or "no numbers" in err.lower():
                alert = "⚠️ Bu davlatda raqam tugagan. Boshqa davlat tanlang."
            elif "balance" in err.lower():
                logger.error("5SIM balans tugadi")
                alert = "⚠️ Texnik xatolik. Admin xabardor qilindi."
                for aid in config.ADMIN_IDS:
                    try:
                        await bot.send_message(
                            aid,
                            "⚠️ 5SIM balans/xatolik. <code>/fivesim</code> bilan tekshiring.",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
            await callback.answer(alert, show_alert=True)
            return

        order_id = int(res["id"])
        phone = res.get("phone", "")
        if not await db.deduct_balance(user_id, uzs_price):
            try:
                await fivesim_api.cancel_order(order_id)
            except Exception:
                pass
            await callback.answer("❌ Balans yetarli emas!", show_alert=True)
            return

        # Egalikni eslab qolamiz — boshqa foydalanuvchi bu buyurtmaga tegmasin
        _VNUM_OWNER[order_id] = user_id
        try:
            await db.create_vnum_order(
                user_id, order_id, product, product, country, phone, uzs_price
            )
        except Exception as e:
            logger.warning(f"vnum_orders yozilmadi: {e}")

        ikb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="✅ Kod keldi / Tugatish", callback_data=f"vfinish:{order_id}")],
                [InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"vcancel:{order_id}")],
            ]
        )
        prod_label = dict(VNUM_PRODUCTS).get(product, product.capitalize())
        await callback.message.edit_text(
            f"✅ <b>Raqam olindi!</b>\n\n"
            f"📱 Xizmat: <b>{prod_label}</b>\n"
            f"🌍 Davlat: <b>{_vnum_country_label(country)}</b>\n"
            f"📞 Raqam: <code>{esc(phone)}</code>\n"
            f"💰 Narxi: <b>{fmt_uzs(uzs_price)} so'm</b>\n\n"
            "⏳ <i>SMS-kod kelishini kutyapman (avtomatik yuboriladi)...</i>\n"
            "<i>Kod kelgach «Tugatish» ni bosing yoki bekor qiling.</i>",
            reply_markup=ikb,
            parse_mode="HTML",
        )
        asyncio.create_task(_watch_vnum_sms(order_id, user_id, phone, uzs_price))
        await callback.answer()
    finally:
        _VNUM_BUSY.discard(user_id)


@dp.callback_query(F.data.startswith("vfinish:"))
async def cb_vnum_finish(callback: types.CallbackQuery):
    try:
        order_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Xato so'rov.", show_alert=True)
        return
    # Egalik: faqat o'z raqamingizni yakunlaysiz
    owner = _VNUM_OWNER.get(order_id)
    if owner is not None and owner != callback.from_user.id:
        await callback.answer("⛔ Bu raqam sizga tegishli emas.", show_alert=True)
        return
    if order_id in _VNUM_DONE:
        await callback.answer("Bu buyurtma allaqachon yopilgan.", show_alert=True)
        return
    _VNUM_DONE.add(order_id)  # watcher bekor qilingan deb pul qaytarmasin
    try:
        await fivesim_api.finish_order(order_id)
    except Exception:
        pass
    await callback.message.edit_text("✅ <b>Buyurtma yakunlandi.</b>\nRahmat!")
    await callback.answer()


@dp.callback_query(F.data.startswith("vcancel:"))
async def cb_vnum_cancel(callback: types.CallbackQuery):
    """Bekor qilish. Narx DB'dan olinadi — callback'ga ishonmaymiz.

    Xavfsizlik: avval narx callback'dan olinardi — foydalanuvchi istalgan
    summani yozib, cheksiz pul olardi. Endi faqat DB'dagi haqiqiy narx
    qaytariladi va faqat o'z buyurtmasi uchun.
    """
    try:
        order_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Xato so'rov.", show_alert=True)
        return
    user_id = callback.from_user.id

    if order_id in _VNUM_DONE:
        await callback.answer("Bu buyurtma allaqachon yopilgan.", show_alert=True)
        return

    # Egalik va narx — faqat DB'dan
    rec = None
    try:
        rec = await db.get_vnum_order(order_id)
    except Exception as e:
        logger.warning(f"vnum order o'qish xato: {e}")
    if rec is not None and int(rec["user_id"]) != user_id:
        await callback.answer("⛔ Bu raqam sizga tegishli emas.", show_alert=True)
        return

    _VNUM_DONE.add(order_id)  # watcher ikkinchi marta pul qaytarmasin
    try:
        res = await fivesim_api.cancel_order(order_id)
    except Exception as e:
        logger.exception(f"5SIM cancel xato: {e}")
        _VNUM_DONE.discard(order_id)
        await callback.answer("⚠️ Bekor qilishda xatolik. Keyinroq urinib ko'ring.", show_alert=True)
        return

    if isinstance(res, dict) and res.get("status") == "CANCELED":
        amount = int(rec["price_uzs"] or 0) if rec else 0
        refunded = False
        try:
            refunded = await db.refund_vnum_once(order_id, user_id, amount)
        except Exception as e:
            logger.exception(f"vnum refund xato: {e}")
        if refunded and amount > 0:
            text = (
                "♻️ <b>Buyurtma bekor qilindi.</b>\n\n"
                f"<b>{fmt_uzs(amount)} so'm</b> balansingizga qaytarildi."
            )
        elif refunded:
            text = "♻️ <b>Buyurtma bekor qilindi.</b>"
        else:
            text = (
                "♻️ <b>Buyurtma bekor qilindi.</b>\n\n"
                "<i>Agar pul yechilgan bo'lsa, admin tekshiradi.</i>"
            )
        await callback.message.edit_text(text)
    else:
        _VNUM_DONE.discard(order_id)
        await callback.answer(
            "⚠️ Bekor qilib bo'lmadi (kod kelgan yoki vaqt o'tgan bo'lishi mumkin).",
            show_alert=True,
        )


async def _watch_vnum_sms(order_id: int, user_id: int, phone: str, uzs_price: int):
    for _ in range(180):  # 15 daqiqa (har 5 soniyada)
        await asyncio.sleep(5)
        if order_id in _VNUM_DONE:
            return
        try:
            res = await fivesim_api.check_order(order_id)
            if order_id in _VNUM_DONE:
                return
            sms_list = res.get("sms") or []
            if sms_list:
                code = sms_list[-1].get("code") or sms_list[-1].get("text", "")
                try:
                    await db.update_vnum_status(order_id, "received", str(code)[:64])
                except Exception:
                    pass
                await bot.send_message(
                    user_id,
                    f"📩 <b>SMS-kod keldi!</b>\n\n"
                    f"📞 Raqam: <code>{esc(phone)}</code>\n"
                    f"🔑 Kod: <code>{esc(code)}</code>",
                    parse_mode="HTML",
                )
                return
            if res.get("status") in ("CANCELED", "TIMEOUT", "BANNED"):
                if order_id in _VNUM_DONE:
                    return
                _VNUM_DONE.add(order_id)
                refunded = False
                try:
                    refunded = await db.refund_vnum_once(order_id, user_id, uzs_price)
                except Exception as e:
                    logger.warning(f"vnum refund (watcher) xato: {e}")
                if refunded:
                    await bot.send_message(
                        user_id,
                        f"⌛ Vaqt tugadi ({esc(phone)}). <b>{fmt_uzs(uzs_price)} so'm</b> "
                        "balansingizga qaytarildi.",
                        parse_mode="HTML",
                    )
                return
        except Exception:
            pass


@dp.message(Command("fivesim"))
async def cmd_fivesim(message: types.Message):
    """5SIM holatini tekshirish (admin)."""
    if message.from_user.id not in config.ADMIN_IDS:
        return
    if not config.FIVESIM_API_KEY:
        await message.answer(
            "❌ <b>FIVESIM_API_KEY yo'q.</b>\n\n"
            "Render → Environment → <code>FIVESIM_API_KEY</code> qo'shing.\n"
            "Kalit: https://5sim.net → Profil → API",
            parse_mode="HTML",
        )
        return
    lines = ["📞 <b>5SIM holati</b>\n"]
    try:
        prof = await fivesim_api.get_balance()
        bal = prof.get("balance", "?")
        cur = prof.get("currency", "")
        lines.append(f"💰 Balans: <b>{bal} {cur}</b>")
        lines.append(f"📧 Email: <code>{prof.get('email', '?')}</code>")
        try:
            if float(bal) <= 0:
                lines.append("\n⚠️ <b>Balans 0!</b> Raqam sotib olib bo'lmaydi.")
        except (TypeError, ValueError):
            pass
    except Exception as e:
        lines.append(f"❌ Profil olinmadi: <code>{esc(e)}</code>")
    lines.append(f"\n💱 RUB_TO_UZS: <b>{config.RUB_TO_UZS}</b>")
    lines.append(f"📈 VNUM_MARKUP: <b>{config.VNUM_MARKUP_PERCENT}%</b>")
    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    st = await db.get_admin_stats()
    jap_bal = "Noma'lum"
    try:
        b = await jap_api.get_balance()
        jap_bal = f"${b.get('balance', '0')} {b.get('currency', 'USD')}"
    except Exception:
        pass
    await message.answer(
        "🔐 <b>@smmexo_bot Admin Panel</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{st['users']}</b>\n"
        f"📦 Jami buyurtmalar: <b>{st['orders']}</b>\n"
        f"💰 Tasdiqlangan to'lovlar: <b>{fmt_uzs(st['uzs_topups'])} so'm</b>\n"
        f"🛒 Buyurtmalar summasi: <b>{fmt_uzs(st['uzs_spent'])} so'm</b>\n"
        f"💵 JAP Panel balansi: <b>{jap_bal}</b>\n\n"
        "📢 Barchaga xabar yuborish: /rassilka\n"
        "👥 Foydalanuvchilar va kirimlar: /users\n"
        "💰 Balans qo'shish/ayirish: <code>/addbal ID SUMMA</code>\n"
        "🔄 Xizmatlarni yangilash: /sync\n"
        "⏱ Avtosinxronlash holati: /autosync\n"
        "🔍 API diagnostika: /diag",
        parse_mode="HTML",
    )


@dp.message(Command("sync"))
async def cmd_sync(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    await state.clear()
    status_msg = await message.answer("⏳ Panel API'dan barcha xizmatlar yuklanmoqda...")
    try:
        services = await reload_services()
    except Exception as e:
        logger.exception(f"sync error: {e}")
        await status_msg.edit_text(
            "⚠️ <b>Xizmatlarni yuklab bo'lmadi.</b>\n\n"
            f"<code>{esc(e)}</code>\n\n"
            "JAP_API_URL va JAP_API_KEY ni tekshiring.",
            parse_mode="HTML",
        )
        return
    if not services:
        await status_msg.edit_text(
            "⚠️ API <b>0 ta</b> xizmat qaytardi.\n"
            "Panel API manzili/kaliti yoki javob formati noto'g'ri bo'lishi mumkin.",
            parse_mode="HTML",
        )
        return
    cat_line = " · ".join(
        f"{c} ({sum(len(v) for v in _BY_PLATFORM_GROUP.get(c, {}).values())})"
        for c in _PLATFORMS[:10]
    )
    group_count = sum(len(v) for v in _BY_PLATFORM_GROUP.values())
    await status_msg.edit_text(
        f"✅ <b>Katalog yangilandi!</b>\n\n"
        f"📦 Xizmatlar: <b>{len(services)}</b> ta\n"
        f"🗂 Platformalar: <b>{len(_PLATFORMS)}</b> ta\n"
        f"📁 Bo'limlar: <b>{group_count}</b> ta\n\n"
        f"📋 {cat_line}\n\n"
        f"🔄 Avtomatik sinxronlash: <b>har {config.SYNC_INTERVAL_MINUTES:g} daqiqada</b>\n"
        "💾 Kesh <code>services_cache.json</code> ga saqlandi.",
        parse_mode="HTML",
    )


@dp.message(Command("autosync"))
async def cmd_autosync(message: types.Message):
    """Avtomatik sinxronlash holatini ko'rsatadi."""
    if message.from_user.id not in config.ADMIN_IDS:
        return
    if _SERVICES_TS:
        ago = int(time.time() - _SERVICES_TS)
        if ago < 60:
            last = f"{ago} soniya oldin"
        elif ago < 3600:
            last = f"{ago // 60} daqiqa oldin"
        else:
            last = f"{ago // 3600} soat oldin"
    else:
        last = "hali yuklanmagan"

    await message.answer(
        "🔄 <b>Avtomatik sinxronlash</b>\n\n"
        f"⏱ Interval: <b>har {config.SYNC_INTERVAL_MINUTES:g} daqiqada</b>\n"
        f"📦 Keshdagi xizmatlar: <b>{len(_SERVICES_CACHE)}</b> ta\n"
        f"🕐 Oxirgi yangilanish: <b>{last}</b>\n\n"
        "<i>Panelda narx yoki xizmat o'zgarsa, bot o'zi olib keladi — "
        "qo'lda /sync qilish shart emas.</i>",
        parse_mode="HTML",
    )


@dp.message(Command("diag"))
async def cmd_diag(message: types.Message, state: FSMContext):
    """API ulanishini va javob formatini tekshiradi (kalitni ko'rsatmaydi)."""
    if message.from_user.id not in config.ADMIN_IDS:
        return
    await state.clear()
    from urllib.parse import urlparse

    host = urlparse(config.JAP_API_URL).netloc or "(bo'sh)"
    lines = [
        "🔍 <b>API diagnostika</b>\n",
        f"🌐 Manzil: <code>{host}</code>",
        f"🔑 Kalit: {'bor ✅' if config.JAP_API_KEY else 'yo`q ❌'}",
        f"💱 PANEL_CURRENCY: <b>{config.PANEL_CURRENCY}</b>",
        f"📈 MARKUP_PERCENT: <b>{config.MARKUP_PERCENT}</b>",
        f"💵 USD_TO_UZS: <b>{config.USD_TO_UZS}</b>\n",
    ]
    try:
        raw = await jap_api.get_raw_services()
        if isinstance(raw, dict):
            lines.append(f"📦 Javob turi: <b>dict</b> ({len(raw)} kalit)")
            keys = list(raw.keys())[:5]
            lines.append(f"🔑 Kalitlar: <code>{keys}</code>")
            sample = next((v for v in raw.values() if isinstance(v, dict)), None)
        elif isinstance(raw, list):
            lines.append(f"📦 Javob turi: <b>list</b> ({len(raw)} element)")
            sample = raw[0] if raw else None
        else:
            lines.append(f"📦 Javob turi: <b>{type(raw).__name__}</b>")
            sample = None
        if isinstance(sample, dict):
            lines.append(f"🧩 Namuna maydonlar: <code>{list(sample.keys())[:10]}</code>")
            r = sample.get("rate", sample.get("price"))
            lines.append(f"💲 Namuna rate: <code>{r}</code>")
            try:
                detected = detect_panel_currency(float(r or 0))
                lines.append(f"🧭 Aniqlangan valyuta: <b>{detected}</b>")
                conv = calc_uzs_price(float(r or 0), 1000)
                lines.append(f"➡️ 1000 ta narxi (ustama bilan): <b>{fmt_uzs(conv)} so'm</b>")
            except (TypeError, ValueError):
                lines.append("➡️ Namuna rate raqam emas — formatni tekshirish kerak")

        # Haqiqiy (xom) kategoriya qiymatlari — guruhlashni tekshirish uchun
        rows = raw if isinstance(raw, list) else []
        if not rows and isinstance(raw, dict):
            rows = [v for v in raw.values() if isinstance(v, dict)]
        raw_cats: dict[str, int] = {}
        for item in rows[:400]:
            if not isinstance(item, dict):
                continue
            c = str(item.get("category") or "(bo'sh)")
            raw_cats[c] = raw_cats.get(c, 0) + 1
        top = sorted(raw_cats.items(), key=lambda kv: -kv[1])[:8]
        lines.append("\n🗂 <b>Panel kategoriyalari (xom):</b>")
        for c, n in top:
            lines.append(f"• <code>{c}</code> — {n} ta")
        if raw_cats:
            lines.append(f"\n🧭 Guruhlashdan keyin: <b>{len(_PLATFORMS)}</b> platforma")
            lines.append(
                "📋 " + ", ".join(
                    f"{c} ({sum(len(v) for v in _BY_PLATFORM_GROUP.get(c, {}).values())})"
                    for c in _PLATFORMS[:10]
                )
            )
    except Exception as e:
        lines.append(f"\n❌ Xato: <code>{esc(e)}</code>")

    try:
        bal = await jap_api.get_balance()
        lines.append(
            f"\n💰 Panel balansi: <b>{bal.get('balance', '?')} {bal.get('currency', '')}</b>"
        )
    except Exception as e:
        lines.append(f"\n💰 Panel balansi olinmadi: <code>{esc(e)}</code>")

    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("users"))
async def cmd_users(message: types.Message):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    users = await db.get_users_summary(limit=25)
    if not users:
        await message.answer("Foydalanuvchilar yo'q.")
        return
    lines = ["👥 <b>Top 25 foydalanuvchilar (kirim bo'yicha):</b>\n"]
    for u in users:
        uname = f"@{u['username']}" if u.get("username") else u.get("full_name", "Noma'lum")
        lines.append(
            f"• <code>{u['user_id']}</code> | {esc(uname)} | Balans: <b>{fmt_uzs(u['uzs_balance'])}</b> | Kirim: <b>{fmt_uzs(u['total_topup'])} so'm</b>"
        )
    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("addbal"))
async def cmd_addbal(message: types.Message):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    parts = message.text.split()
    if len(parts) != 3:
        await message.answer("Ishlatish: <code>/addbal USER_ID SUMMA</code>\nMasalan: <code>/addbal 123456789 5000</code>", parse_mode="HTML")
        return
    try:
        uid = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        await message.answer("❌ ID va summa raqam bo'lishi kerak.")
        return
    if amount == 0:
        await message.answer("❌ Summa 0 bo'lmasligi kerak.", parse_mode="HTML")
        return
    if amount > 0:
        await db.add_balance(uid, amount)
    else:
        # Ayirish: atomik, balans manfiyga tushmaydi
        if not await db.deduct_balance(uid, -amount):
            await message.answer(
                f"⚠️ <code>{uid}</code> balansida yetarli mablag' yo'q "
                f"(joriy: {fmt_uzs(await db.get_balance(uid))} so'm).",
                parse_mode="HTML",
            )
            return
    new_bal = await db.get_balance(uid)
    sign = "+" if amount > 0 else ""
    await message.answer(
        f"✅ <code>{uid}</code> balansi <b>{sign}{fmt_uzs(abs(amount))} so'm</b> o'zgardi.\n"
        f"💳 Yangi balans: <b>{fmt_uzs(new_bal)} so'm</b>",
        parse_mode="HTML",
    )


class AdminBroadcast(StatesGroup):
    waiting_message = State()


@dp.message(Command("rassilka"))
async def cmd_rassilka(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    await state.set_state(AdminBroadcast.waiting_message)
    await message.answer(
        "📢 <b>Rassilka</b>\n\n"
        "Barcha foydalanuvchilarga yuboriladigan xabarni (matn, rasm, video) yuboring.\n"
        "Bekor qilish uchun /cancel yozing.",
        parse_mode="HTML",
    )


@dp.message(AdminBroadcast.waiting_message)
async def process_rassilka(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    await state.clear()
    user_ids = await db.get_all_user_ids()
    sent, failed = 0, 0
    status_msg = await message.answer(f"⏳ Yuborilmoqda... (Jami: {len(user_ids)} ta)")
    for uid in user_ids:
        try:
            await message.copy_to(uid)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(
        f"✅ <b>Rassilka yakunlandi!</b>\n\n"
        f"📤 Yetib bordi: <b>{sent} ta</b>\n"
        f"🚫 Bloklagan / xato: <b>{failed} ta</b>",
        parse_mode="HTML",
    )


async def _watch_order_completion(jap_order_id: int, user_id: int, service_name: str, qty: int, uzs_paid: int = 0):
    """Buyurtma JAP da tugaguncha kuzatib boradi, tugagach xabar beradi, bekor bo'lsa pulni qaytaradi."""
    for _ in range(360):  # max 6 soat (har 60 soniyada)
        await asyncio.sleep(60)
        try:
            st = await jap_api.get_order_status(jap_order_id)
            status = str(st.get("status", "")).lower()
            if status == "completed":
                await db.update_order_status(jap_order_id, "completed")
                await bot.send_message(
                    user_id,
                    f"🎉 <b>To'liq xizmat bajarildi!</b>\n\n"
                    f"🆔 Buyurtma: <code>#{jap_order_id}</code>\n"
                    f"📌 Xizmat: {esc(service_name)}\n"
                    f"🔢 Miqdor: <b>{qty} ta</b>\n\n"
                    "🔥 <i>Natija yoqdimi? Sahifangizni yanada tezroq o'stirish va trendga chiqarish uchun yana buyurtma berishingiz mumkin!</i> 👇",
                    reply_markup=main_kb(),
                    parse_mode="HTML",
                )
                return
            if status in ("canceled", "refunded"):
                # Atomik va bir martalik qaytarish: ikki marta pul tushmaydi
                refunded = await db.refund_order_once(jap_order_id, user_id, uzs_paid)
                if not refunded:
                    # allaqachon yopilgan/qaytarilgan — xabar yubormaymiz
                    return
                if uzs_paid > 0:
                    refund_line = f"💰 <b>{fmt_uzs(uzs_paid)} so'm</b> balansingizga avtomatik qaytarildi."
                else:
                    refund_line = "🎁 Bu bepul buyurtma edi — pul yechilmagan."
                await bot.send_message(
                    user_id,
                    f"♻️ <b>Buyurtma bekor qilindi!</b>\n\n"
                    f"🆔 Buyurtma: <code>#{jap_order_id}</code>\n"
                    f"📌 Xizmat: {esc(service_name)}\n"
                    f"{refund_line}",
                    reply_markup=main_kb(),
                    parse_mode="HTML",
                )
                return
        except Exception:
            pass


async def handle_ping(request):
    return web.Response(text="smmexo_bot is alive!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    app.router.add_get("/ping", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", config.PORT)
    await site.start()


async def main():
    if bot is None:
        raise ValueError("BOT_TOKEN topilmadi! .env faylini tekshiring.")
    await start_web_server()
    await db.init_db()
    global _STYLE_OK
    try:
        me = await bot.get_me()
        logger.info(f"Bot API: @{me.username}")
    except Exception as e:
        logger.warning(f"get_me xato: {e}")
    # Bot qayta ishga tushganda tugallanmagan buyurtmalarni kuzatishni tiklaymiz
    try:
        pending = await db.get_pending_orders()
        for o in pending:
            asyncio.create_task(
                _watch_order_completion(
                    int(o["jap_order_id"]),
                    int(o["user_id"]),
                    str(o["service_name"]),
                    int(o["quantity"]),
                    int(o["uzs_paid"] or 0),
                )
            )
        if pending:
            logger.info(f"{len(pending)} ta tugallanmagan buyurtma kuzatuvga olindi")
    except Exception as e:
        logger.warning(f"pending buyurtmalarni tiklash xato: {e}")
    # Virtual raqam buyurtmalarini ham tiklaymiz (restart bo'lsa SMS/pul yo'qolmasin)
    try:
        vpending = await db.get_pending_vnum_orders()
        for o in vpending:
            oid = int(o["provider_order_id"])
            uid = int(o["user_id"])
            _VNUM_OWNER[oid] = uid
            asyncio.create_task(
                _watch_vnum_sms(oid, uid, str(o["phone"] or ""), int(o["price_uzs"] or 0))
            )
        if vpending:
            logger.info(f"{len(vpending)} ta virtual raqam kuzatuvga olindi")
    except Exception as e:
        logger.warning(f"vnum buyurtmalarni tiklash xato: {e}")
    # Katalogni panel bilan fonda avtomatik sinxronlash
    asyncio.create_task(auto_refresh_loop())
    logger.info(
        f"🔄 Avtomatik sinxronlash yoqildi (har {config.SYNC_INTERVAL_MINUTES:g} daqiqada)"
    )
    logger.info(f"@{config.BOT_USERNAME} ishga tushdi!")
    await dp.start_polling(bot, skip_updates=True)


if __name__ == "__main__":
    asyncio.run(main())
