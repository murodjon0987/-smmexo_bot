import asyncio
import hashlib
import logging
import math
import os
import re
import time
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramBadRequest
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
    handlers=[logging.StreamHandler()],
)
# Log fayli IXTIYORIY: Render ba'zi rejimlarda fayl tizimini faqat o'qish
# uchun beradi. Faylni ochib bo'lmasa bot BUTUNLAY ishga tushmay qolmasligi
# kerak — shuning uchun faqat stderr'ga (Render logiga) yozamiz.
try:
    _file_handler = logging.FileHandler(
        os.path.join(os.path.dirname(__file__), "bot.log"), encoding="utf-8"
    )
    _file_handler.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    logging.getLogger().addHandler(_file_handler)
except Exception as _e:  # read-only FS, ruxsat yo'q va h.k.
    logging.getLogger(__name__).warning(
        f"bot.log faylini ochib bo'lmadi ({_e}); faqat konsolga yozamiz"
    )
logger = logging.getLogger(__name__)


# ==================== PREMIUM EMOJI (tg-emoji) ====================
# Telegram'ning rasmiy premium paketidagi custom emoji ID'lari.
# Xabar yuborilayotganda oddiy emoji avtomatik <tg-emoji> tegiga o'raladi —
# Telegram'da u ANIMATSIYALI premium stiker sifatida ko'rinadi.
#
# Cheklov (Telegram hujjati): custom emoji faqat bot Fragment'dan qo'shimcha
# username sotib olgan bo'lsa yoki bot egasida Telegram Premium bo'lsa ishlaydi.
# Ruxsat bo'lmasa — pastdagi zaxira mexanizmi tegni olib tashlab, oddiy
# emojini yuboradi (iOS'da baribir Apple'ning "sticker" uslubida chiqadi).
_PREMIUM_EMOJI: dict[str, str] = {
    "🎉": "5994502837327892086",
    "🎁": "6032937473162614352",
    "⭐": "5310224206732996002",
    "👑": "5807868868886009920",
    "🔥": "6008118472066732010",
    "✅": "5776375003280838798",
    "❌": "5778527486270770928",
    "⚠": "5881702736843511327",
    "🚀": "5445284980978621387",
    "💎": "5963312935148195483",
    "🎯": "5350460637182993292",
    "📊": "5877485980901971030",
    "🎲": "5960608239623082921",
    "📖": "5897850551156084824",
    "📡": "5321304062715517873",
    "⚙": "5877260593903177342",
    "🚫": "5872829476143894491",
    "🔖": "5843862283964390528",
    "🔁": "6005843436479975944",
    "👥": "5915556996215476302",
    "❤": "5992453811510186287",
    "👁": "5960714428394507968",
    "💬": "5886666250158870040",
    "📸": "5884290437459480896",
    "✈": "5875465628285931233",
    "▶": "5264919878082509254",
    "🎵": "5891249688933305846",
    "🎧": "6007938409857815902",
    "🎮": "5258508428212445001",
    "👻": "5897962422169243693",
    "💼": "5967389567781703494",
    "📌": "5908961403917570106",
    "🤖": "5931415565955503486",
    "🎙": "5897853622057700958",
    "🎬": "5375464961822695044",
    "🔎": "5874960879434338403",
    "📺": "5836749569014109509",
    "🌐": "5879585266426973039",
    "📦": "5924720918826848520",
    "🗂": "5875462364110787088",
    "💳": "5967548335542767952",
    "💰": "5811989245761426317",
    "🏦": "5264895611517300926",
    "💸": "5233326571099534068",
    "📥": "5877307202888273539",
    "📢": "5771695636411847302",
    "📅": "5967412305338568701",
    "🕒": "5778605968208170641",
    "⏲": "5877613700344450910",
    "⏰": "5985616167740379273",
    "🔑": "6005570495603282482",
    "🔗": "5877465816030515018",
    "📱": "5985833664884250583",
    "📞": "5897567714674741148",
    "☎": "5967591100532134862",
    "📧": "5406631276042002796",
    "📄": "5839323457015256759",
    "🆔": "5936017305585586269",
    "🛠": "5988023995125993550",
    "🔄": "5839200986022812209",
    "🔍": "5258274739041883702",
    "📈": "5776219138917668486",
    "💱": "5258296359907249075",
    "📭": "5352896944496728039",
    "🌍": "5399898266265475100",
    "🤝": "5357080225463149588",
    "👤": "5771887475421090729",
    "↩": "5875082500023258804",   # qaytarish strelkasi
    "🛒": "5258024802010026053",
    "🔔": "5909201569898827582",
    "🔒": "5832546462478635761",
    "⏳": "5451732530048802485",
    "👋": "5994750571041525522",
    "👇": "5470177992950946662",
    "✨": "5222108309795908493",
    "🛍": "5229064374403998351",
    "🐤": "5282786130285044165",
    "⚡": "5219943216781995020",
    "💙": "5449759615346548186",
    "💫": "5931621672846103580",
}

# Emoji + ixtiyoriy FE0F (variation selector) — "❤️" ham, "❤" ham bitta kalit.
_TG_EMOJI_TAG = re.compile(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>', re.S)
_CODE_BLOCK = re.compile(r"(<code>.*?</code>|<pre>.*?</pre>)", re.S)

# Bir marta ruxsat yo'qligi aniqlansa — qayta urinmaymiz (har xabarda xato chiqmasin).
_PREMIUM_EMOJI_OK = True


def strip_premium(text: str) -> str:
    """`<tg-emoji>` teglarini olib tashlab, ichidagi oddiy emojini qoldiradi."""
    return _TG_EMOJI_TAG.sub(r"\1", text or "")


def fancy_premium(text: str) -> str:
    """Xabardagi tanish emojilarni premium (animatsiyali) emojiga aylantiradi.

    `<code>` va `<pre>` ichidagi matn tegilmaydi — kod/havola buzilmasligi uchun.
    """
    if not text or not _PREMIUM_EMOJI_OK:
        return text or ""
    parts = _CODE_BLOCK.split(text)
    out = []
    for i, part in enumerate(parts):
        # toq indekslar — code/pre bloklari, ularga tegmaymiz
        if i % 2 == 1:
            out.append(part)
            continue
        buf: list[str] = []
        j = 0
        n = len(part)
        while j < n:
            ch = part[j]
            eid = _PREMIUM_EMOJI.get(ch)
            if eid:
                # "❤️" — variatsiya belgisi (FE0F) ham teg ichiga kiradi
                if j + 1 < n and part[j + 1] == "\ufe0f":
                    ch = ch + "\ufe0f"
                    j += 1
                buf.append(f'<tg-emoji emoji-id="{eid}">{ch}</tg-emoji>')
            else:
                buf.append(ch)
            j += 1
        out.append("".join(buf))
    return "".join(out)


def _method_text_fields(method) -> list[str]:
    """Telegram metodidagi HTML matn maydonlari nomlari (text, caption...).

    Faqat `parse_mode="HTML"` bo'lsa qaytaradi — aks holda `<tg-emoji>` tegi
    oddiy matn bo'lib ko'rinib qolardi.
    """
    pm = getattr(method, "parse_mode", None)
    if not isinstance(pm, str) or pm.upper() != "HTML":
        return []
    fields = []
    for name in ("text", "caption"):
        value = getattr(method, name, None)
        if isinstance(value, str) and value:
            fields.append(name)
    return fields


class PremiumEmojiSession(AiohttpSession):
    """Yuborishdan oldin emojilarni premiumga aylantiradi.

    Agar Telegram custom emoji'ga ruxsat bermasa (bot Fragment username'isiz
    va egasida Premium yo'q bo'lsa) — teg olib tashlanib, oddiy emoji bilan
    qayta yuboriladi. Foydalanuvchi hech qachon xato ko'rmaydi.

    Qo'shimcha himoya: tugma `style` maydoni eski API'da bo'lmasa, Telegram
    "unknown field" xatosi beradi — bu holda klaviatura uslubsiz qayta
    yuboriladi (tugmalar baribir ishlaydi, faqat rangsiz).
    """

    async def make_request(self, bot, method, timeout=None):
        try:
            return await self._request_with_premium(bot, method, timeout)
        except TelegramBadRequest as e:
            if "style" not in str(e).lower():
                raise
            # Tugma rangi qo'llab-quvvatlanmasa — uslubsiz qayta yuboramiz.
            # Tugmalar baribir ishlaydi, faqat rangsiz ko'rinadi.
            markup = getattr(method, "reply_markup", None)
            if markup is None or not hasattr(markup, "inline_keyboard"):
                raise
            logger.warning(f"tugma rangi qo'llab-quvvatlanmaydi, uslubsiz yuboriladi: {e}")
            for row in markup.inline_keyboard:
                for b in row:
                    try:
                        b.style = None
                    except Exception:
                        pass
            return await super().make_request(bot, method, timeout)

    async def _request_with_premium(self, bot, method, timeout=None):
        global _PREMIUM_EMOJI_OK
        fields = _method_text_fields(method) if _PREMIUM_EMOJI_OK else []
        if not fields:
            return await super().make_request(bot, method, timeout)

        originals = {f: getattr(method, f) for f in fields}
        changed = False
        for f in fields:
            new = fancy_premium(originals[f])
            # Telegram limitidan oshib ketmasin (1 emoji ≈ 50 belgi qo'shadi)
            limit = 1024 if f == "caption" else 4096
            if new != originals[f] and len(new) <= limit - 20:
                setattr(method, f, new)
                changed = True
        if not changed:
            return await super().make_request(bot, method, timeout)

        try:
            return await super().make_request(bot, method, timeout)
        except TelegramBadRequest as e:
            msg = str(e).lower()
            premium_issue = any(
                k in msg
                for k in (
                    "custom_emoji",
                    "custom emoji",
                    "premium",
                    "can't parse entities",
                    "unsupported start tag",
                )
            )
            if not premium_issue:
                raise
            _PREMIUM_EMOJI_OK = False
            logger.warning(f"premium emoji o'chirildi (oddiy emojiga o'tildi): {e}")
            for f, val in originals.items():
                setattr(method, f, strip_premium(val))
            return await super().make_request(bot, method, timeout)


bot = Bot(
    token=config.BOT_TOKEN,
    session=PremiumEmojiSession(),
) if config.BOT_TOKEN else None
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

# Platforma tugmalari: nom → ko'rinish. Rang BARCHA tugmalarda bir xil (BUTTON_STYLE).
# Emoji: har platformada BITTA, iPhone (Apple) uslubida chiroyli chiqadigan
# belgi. Ko'p emoji "spam" ko'rinadi — shuning uchun faqat bittasi.
_PLATFORM_META = {
    "Instagram": ("📸 INSTAGRAM", "primary"),
    "Telegram": ("✈️ TELEGRAM", "primary"),
    "YouTube": ("▶️ YOUTUBE", "primary"),
    "TikTok": ("🎵 TIKTOK", "primary"),
    "Facebook": ("💙 FACEBOOK", "primary"),
    "Twitter / X": ("🐤 TWITTER", "primary"),
    "WhatsApp": ("💬 WHATSAPP", "primary"),
    "VK": ("🌐 VK", "primary"),
    "Odnoklassniki": ("🌐 OK", "primary"),
    "Spotify": ("🎧 SPOTIFY", "primary"),
    "SoundCloud": ("🎧 SOUNDCLOUD", "primary"),
    "Discord": ("🎮 DISCORD", "primary"),
    "Twitch": ("🎮 TWITCH", "primary"),
    "Snapchat": ("👻 SNAPCHAT", "primary"),
    "Likee": ("🎵 LIKEE", "primary"),
    "Threads": ("🌐 THREADS", "primary"),
    "LinkedIn": ("💼 LINKEDIN", "primary"),
    "Pinterest": ("📌 PINTEREST", "primary"),
    "Reddit": ("🤖 REDDIT", "primary"),
    "Clubhouse": ("🎙 CLUBHOUSE", "primary"),
    "Vimeo": ("🎬 VIMEO", "primary"),
    "Rutube": ("🎬 RUTUBE", "primary"),
    "Yandex": ("🔎 YANDEX", "primary"),
    "Google": ("🔎 GOOGLE", "primary"),
    "Bigo": ("📺 BIGO", "primary"),
    "Tango": ("📺 TANGO", "primary"),
    "Kwai": ("🎬 KWAI", "primary"),
    "Patreon": ("💎 PATREON", "primary"),
    "Boosty": ("💎 BOOSTY", "primary"),
    "Boshqa xizmatlar": ("🌐 BOSHQA XIZMATLAR", "primary"),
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

# Ichki bo'limlar: (ko'rinish, rang) — har birida bitta emoji
_GROUP_META = {
    "Obunachilar": ("👥 Obunachilar", "primary"),
    "Layklar": ("❤️ Layklar", "primary"),
    "Ko'rishlar": ("👁 Ko'rishlar", "primary"),
    "Reaksiyalar": ("🔥 Reaksiyalar", "primary"),
    "Kommentariya": ("💬 Izohlar", "primary"),
    "Coment": ("💬 Izohlar", "primary"),
    "Share / Repost": ("🔁 Ulashishlar", "primary"),
    "Premium": ("👑 Premium", "primary"),
    "Boost / Start": ("🚀 Boost / Start", "primary"),
    "Jonli efir": ("📡 Jonli efir", "primary"),
    "Boshqa": ("📦 Boshqa", "primary"),
}

# Panel bo'limlaridagi inglizcha nomlar -> o'zbekcha (tugmada chiqadi)
_GROUP_NAME_ALIASES = {
    "comment": "izohlar",
    "comments": "izohlar",
    "coment": "izohlar",
    "like": "layklar",
    "likes": "layklar",
    "view": "ko'rishlar",
    "views": "ko'rishlar",
    "share": "ulashishlar",
    "shares": "ulashishlar",
    "followers": "obunachilar",
    "subscribers": "obunachilar",
    "members": "a'zolar",
}

# Panel bo'lim nomidagi kalit so'zlar -> (belgi, rang)
# TARTIB MUHIM: aniqroq nomlar oldin turadi.
# Har bo'limda bitta emoji — iPhone'da chiroyli, premium ko'rinadi.
_GROUP_KEYWORDS = [
    (("target",), ("🎯", "primary")),
    (("so'rovnoma", "sorovnoma", "poll"), ("📊", "primary")),
    (("random",), ("🎲", "primary")),
    (("gift", "hady", "sovg"), ("🎁", "primary")),
    (("star", "yulduz"), ("⭐️", "primary")),
    (("premium",), ("👑", "primary")),
    (("reaksiya", "reaction"), ("🔥", "primary")),
    (("story", "istoriya"), ("📖", "primary")),
    (("jonli", "live", "efir"), ("📡", "primary")),
    (("nakrutka", "tekin", "bepul", "free"), ("🎉", "primary")),
    (("avto",), ("⚙️", "primary")),
    (("boost", "voz"), ("🚀", "primary")),
    (("start",), ("🚀", "primary")),
    (("koment", "coment", "comment", "izoh"), ("💬", "primary")),
    (("shikoyat", "spam"), ("🚫", "primary")),
    (("saqlab", "save"), ("🔖", "primary")),
    (("ulash", "share", "repost", "tarqat"), ("🔁", "primary")),
    (("obunachi", "follow", "member", "baza", "subscriber"), ("👥", "primary")),
    (("like", "layk"), ("❤️", "primary")),
    (("ko'rish", "korish", "prasmotor", "prosmotr", "view"), ("👁", "primary")),
]

def _group_label(raw: str) -> tuple[str, str | None]:
    """Xom bo'lim nomini toza (emoji'siz) ko'rinishga aylantiradi."""
    if raw in _GROUP_META:
        return _GROUP_META[raw]
    low = (raw or "").lower()
    clean = _fix_group_typos(raw)
    for keys, (mark, style) in _GROUP_KEYWORDS:
        for k in keys:
            if k in low:
                return (f"{mark} {clean}".strip(), style)
    return (clean, None)


def _norm_quotes(text: str) -> str:
    """Turli apostrof belgilarini bitta standart `'` ga keltiradi.

    Panelda `‘` `’` `ʻ` `ʼ` aralash keladi — natijada matn notekis
    ko'rinadi va qidiruv ishlamaydi.
    """
    for ch in ("\u2018", "\u2019", "\u02bb", "\u02bc", "\u2032", "`", "\u00b4"):
        text = text.replace(ch, "'")
    return text


def _fix_group_typos(text: str) -> str:
    """Bo'lim nomidagi panel imlo xatolarini tuzatadi."""
    out = _norm_quotes(str(text or ""))
    # Panel bo'lim nomiga ham tannarxini yozadi
    # ("Butun umrlik obunachi 3.900 so'm yangi Baza") — olib tashlaymiz.
    out = strip_price_from_name(out)
    for wrong, right in _TYPO_FIXES:
        out = out.replace(wrong, right).replace(wrong.lower(), right)
    out = " ".join(out.split())
    # Butun so'z sifatida inglizcha nom kelsa — o'zbekchaga almashtiramiz
    for eng, uz in _GROUP_NAME_ALIASES.items():
        out = re.sub(rf"\b{eng}\b", uz, out, flags=re.I)
    # "Ko'rishlar ko'rishlar" / "Obunachi obunachilar" kabi takrorlarni yig'amiz
    words = out.split(" ")
    seen: set[str] = set()
    uniq: list[str] = []
    for w in words:
        key = w.lower().replace("‘", "'").replace("’", "'").replace("ʻ", "'")
        for suf in ("lar", "ler"):
            if key.endswith(suf) and len(key) > len(suf) + 2:
                key = key[: -len(suf)]
                break
        if key in seen:
            continue
        seen.add(key)
        uniq.append(w)
    out = " ".join(uniq)
    # birinchi harfni katta qilamiz
    return out[:1].upper() + out[1:] if out else out


def _group_display(group: str) -> tuple[str, str | None]:
    """Bo'lim nomiga mos ko'rinish va rang qaytaradi."""
    return _group_label(group)


def _group_render_order(group: str) -> tuple:
    """Bo'limlar tartibi: muhim turlar oldin, qolganlari alifbo bo'yicha.

    Tartib emoji emas, nomdagi kalit so'z bo'yicha aniqlanadi —
    shunda dizayn o'zgarganda ham tartib buzilmaydi.
    """
    label, _style = _group_display(group)
    low = (group or "").lower()
    for idx, keys in enumerate(_GROUP_DISPLAY_ORDER):
        if any(k in low for k in keys):
            return (0, idx, label.lower())
    return (1, 0, label.lower())


# Bo'limlar tartibi: kalit so'zlar guruhi (muhimlari oldin).
# Emoji ishlatilmaydi — faqat nom bo'yicha aniqlanadi.
_GROUP_DISPLAY_ORDER = [
    ("tekin", "bepul", "nakrutka", "free"),
    ("obunachi", "follow", "subscriber", "baza", "member"),
    ("ko'rish", "korish", "prosmotr", "prasmotor", "view"),
    ("like", "layk"),
    ("reaksiya", "reaction"),
    ("koment", "coment", "comment", "izoh"),
    ("share", "ulash", "repost", "tarqat"),
    ("save", "saqlab"),
    ("premium", "star", "yulduz"),
    ("boost", "start", "voz"),
    ("target",),
    ("random",),
    ("poll", "so'rovnoma", "sorovnoma"),
    ("avto",),
    ("story", "istoriya"),
    ("jonli", "live", "efir"),
    ("gift", "hady", "sovg"),
    ("shikoyat", "spam"),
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
# Katalog qurilgan vaqt — bepul xizmatlar keshi shunga bog'lanadi
_CATALOG_TS: float = 0.0
# BUTUN katalog valyutasi ("UZS"/"USD") — _build_catalog da bir marta aniqlanadi.
# Narx hisoblashda ishlatiladi: bitta arzon xizmat butun panelni "dollar"
# deb hisoblashiga yo'l qo'ymaydi.
_CATALOG_CURRENCY: str = "UZS"
# Panel `rate` ni o'qib bo'lmaganda ishlatiladigan belgi. Manfiy qiymat:
# `is_free_rate` uni BEPUL demaydi, `calc_uzs_price` esa 100 so'm qaytaradi.
INVALID_RATE: float = -1.0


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
    """Inline tugma — BARCHASI bir xil rangda (premium, bir tekis ko'rinish)."""
    global _STYLE_OK
    if _STYLE_OK:
        try:
            return InlineKeyboardButton(
                text=text, callback_data=callback_data, style=BUTTON_STYLE
            )
        except (TypeError, ValueError) as e:
            _STYLE_OK = False
            logger.warning(f"style qo'llab-quvvatlanmaydi: {e}")
    return InlineKeyboardButton(text=text, callback_data=callback_data)


def _url_btn(text: str, url: str) -> InlineKeyboardButton:
    """Havola tugmasi — katalogdagi tugmalar bilan bir xil rangda."""
    global _STYLE_OK
    if _STYLE_OK:
        try:
            return InlineKeyboardButton(text=text, url=url, style=BUTTON_STYLE)
        except (TypeError, ValueError) as e:
            _STYLE_OK = False
            logger.warning(f"style qo'llab-quvvatlanmaydi: {e}")
    return InlineKeyboardButton(text=text, url=url)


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
            [KeyboardButton(text="🛒 Buyurtma berish"), KeyboardButton(text="🎁 Tekin nakrutka")],
            [KeyboardButton(text="📞 Virtual raqam"), KeyboardButton(text="💳 Balans to'ldirish")],
            [KeyboardButton(text="📦 Buyurtmalarim"), KeyboardButton(text="👥 Do'st taklif qilish")],
            [KeyboardButton(text="👤 Profilim"), KeyboardButton(text="📖 Qo'llanma")],
            [KeyboardButton(text="☎️ Admin")],
        ],
        resize_keyboard=True,
    )


def back_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Orqaga")]],
        resize_keyboard=True,
    )


# Menyu tugmalari — holat (state) ichida ham ishlashi kerak,
# shuning uchun ularni "state filteridan ozod" qilamiz.
MENU_BUTTONS = (
    "🛒 Buyurtma berish",
    "🎁 Tekin nakrutka",
    "📞 Virtual raqam",
    "💳 Balans to'ldirish",
    "📦 Buyurtmalarim",
    "👥 Do'st taklif qilish",
    "👤 Profilim",
    "📖 Qo'llanma",
    "☎️ Admin",
    "Orqaga",
)

# OLDINGI (emoji'siz) menyu tugmalari.
# MUHIM: foydalanuvchining chatida eski klaviatura hali turibdi — deploy'dan
# keyin u tugmani bossa, bot javob berishi SHART. Aks holda tugma "olik"
# ko'rinadi va foydalanuvchi bot ishlamayapti deb o'ylaydi.
LEGACY_MENU_BUTTONS = {
    "Buyurtma berish": "🛒 Buyurtma berish",
    "Tekin nakrutka": "🎁 Tekin nakrutka",
    "Virtual raqam": "📞 Virtual raqam",
    "Balans to'ldirish": "💳 Balans to'ldirish",
    "Buyurtmalarim": "📦 Buyurtmalarim",
    "Do'st taklif qilish": "👥 Do'st taklif qilish",
    "Profilim": "👤 Profilim",
    "Qo'llanma": "📖 Qo'llanma",
    "Admin": "☎️ Admin",
}

# State ichida ham eski tugmalar "yutilib" ketmasligi kerak
ALL_MENU_TEXTS = tuple(MENU_BUTTONS) + tuple(LEGACY_MENU_BUTTONS)


def _norm_menu_text(text: str) -> str:
    """Eski tugma matnini yangisiga aylantiradi (emoji'siz -> emoji bilan)."""
    t = (text or "").strip()
    return LEGACY_MENU_BUTTONS.get(t, t)


def is_menu_button(text: str) -> bool:
    return _norm_menu_text(text) in MENU_BUTTONS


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
    global _BY_CAT, _PLATFORMS, _BY_PLATFORM_GROUP, _CATALOG_TS, _CATALOG_CURRENCY
    # Eslatma: _GROUP_IDS ni TOZALAMAYMIZ — ID guruh nomidan olinadi,
    # shuning uchun yangilanishdan keyin eski tugmalar ham ishlaydi.
    #
    # Valyutani BUTUN katalog bo'yicha bir marta aniqlaymiz — har bir
    # xizmat uchun alohida taxmin qilish narxni 12 800 barobar shishirib
    # yuborardi (20 so'mlik Reels ko'rishlar -> 435 200 so'm).
    _CATALOG_CURRENCY = detect_catalog_currency(services)
    # Diagnostika: katalog valyutasi va "aralash" ko'rinadigan arzon narxlar.
    _small = sum(1 for s in services if 0 < _srv_rate(s) < 100)
    if _small:
        logger.info(
            f"Katalog valyutasi: {_CATALOG_CURRENCY} (median asosida). "
            f"{_small} ta xizmat 100 dan arzon — ular ham {_CATALOG_CURRENCY} da hisoblanadi."
        )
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
    _CATALOG_TS = time.time()
    return _PLATFORMS


def _srv_rate(s: dict) -> float:
    """Xizmat `rate` ini xavfsiz float'ga aylantiradi.

    Noto'g'ri qiymat (matn, dict, list) uchun 0.0 EMAS, `INVALID_RATE`
    qaytariladi — aks holda katalog "BEPUL" ko'rsatib, `calc_uzs_price`
    esa 100 so'm yechardi. Ikkalasi bir xil qoidaga bo'ysunishi shart.
    """
    val = s.get("rate", 0)
    if val is None:
        return 0.0
    if isinstance(val, str) and not val.strip():
        return 0.0
    try:
        r = float(val)
    except (TypeError, ValueError):
        return INVALID_RATE
    if r != r or r in (float("inf"), float("-inf")):
        return INVALID_RATE
    return r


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


# Panel nomlarida tez-tez uchraydigan imlo xatolari (tartib muhim)
_TYPO_FIXES = [
    ("Prasmotor", "Ko'rishlar"),
    ("Proromotor", "Ko'rishlar"),
    ("Prsmotor", "Ko'rishlar"),
    ("Prosmotr", "Ko'rishlar"),
    ("Jnli", "Jonli"),
    ("Istoyaga", "Story"),
    ("Istoriya", "Story"),
    ("Vidio", "Video"),
    ("Bezminus", "Bez minus"),
    ("Ocrilgan", "Ochilgan"),
    ("xsob", "hisob"),
    ("butum", "butun"),
]

# Xizmat nomi uchun ruxsat etilgan belgilar (emoji butunlay olib tashlanadi)
_SVC_KEEP_RE = re.compile(r"[^\w\s'’‘ʻ\-+./()&%|,:#№]", re.UNICODE)

# Panel nomida YOZILGAN narxni topadi: "- 20 000.00 so'm", "20,000 soʻm",
# "3 900 so'm", "12 000 sum". Panel ko'pincha xizmat nomiga o'z tannarxini
# yozib qo'yadi; buni mijozga ko'rsatish MUMKIN EMAS — mijoz "20 000" deb
# o'qib, ustiga ustama qo'shilganini sezmaydi va keyin "narx nega oshib
# ketdi?" deb shikoyat qiladi (aynan shu holat yuz berdi).
_SVC_PRICE_RE = re.compile(
    r"""
    (?:
        \s*[-–—:|]\s*
      | \s+
    )?
    (?:
        \d{1,3}(?:[ \u00a0'.,]\d{3})+(?:[.,]\d{1,2})?
      | \d+(?:[.,]\d{1,2})?
    )
    \s*
    (?:so['’ʻ]?m|sum|soum|руб\.?|rub|uzs|сум|\$|₽)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Nom oxirida osilib qoladigan ajratgichlar
_SVC_TRAIL_RE = re.compile(r"[\s\-–—:|•·]+$")


def strip_price_from_name(name: str) -> str:
    """Xizmat nomidan panel tannarxini olib tashlaydi.

    "Instagram haqiqiy obunachi - 20 000.00 so'm" -> "Instagram haqiqiy obunachi"
    "IG - Erkak Obunachilar - 45 000 so'm"        -> "IG - Erkak Obunachilar"
    "BAG NAKRUTKA - 12 000 so'm"                  -> "BAG NAKRUTKA"

    Narx FAQAT valyuta belgisi bilan birga olib tashlanadi — "1000 ta",
    "(30 kun)", "5K/D" kabi muhim ma'lumotlarga tegmaydi.
    """
    text = str(name or "")
    if not text:
        return text
    prev = None
    # Bir necha marta: "IG - 45 000 so'm (chegirma - 5 000 so'm)"
    while prev != text:
        prev = text
        text = _SVC_PRICE_RE.sub(" ", text)
    text = " ".join(text.split())
    text = _SVC_TRAIL_RE.sub("", text)
    text = re.sub(r"\(\s*\)|\[\s*\]", "", text)
    text = re.sub(r"\s*([,.:;])\s*(?=[,.:;]|$)", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" -–—:|,.;")
    return text


def clean_service_name(name: str, with_emoji: bool = True) -> str:
    """Panel nomini premium, toza ko'rinishga keltiradi.

    MUHIM: panel ko'pincha xizmat nomiga O'Z TANNARXINI yozadi
    ("- 20 000.00 so'm"). Bu mijozga ko'rsatilsa, u 20 000 deb o'qib,
    ustiga ustama qo'shilganini sezmaydi — keyin "narx nega oshib
    ketdi?" degan shikoyat keladi. Shuning uchun narx nomdan olib
    tashlanadi.

    Panel nomlari emoji bilan to'ldirilgan bo'ladi
    ("😱Ig eng arzon obunachilari🤩"). Eski emojilar olib tashlanadi va
    xizmat turiga mos BITTA toza emoji qo'yiladi (premium ko'rinish).
    """
    text = translate_service_name(str(name or ""))
    text = _norm_quotes(text)
    # 1) Avval NARXni olib tashlaymiz (emoji tozalashdan oldin — narx
    #    atrofidagi emoji ham birga ketsin).
    text = strip_price_from_name(text)
    for wrong, right in _TYPO_FIXES:
        text = text.replace(wrong, right)
    text = _SVC_KEEP_RE.sub(" ", text)
    text = " ".join(text.split())
    # osilib qolgan tinish belgilari va takroriy bo'shliqlar
    text = re.sub(r"\s*([,.:;])\s*", r"\1 ", text)
    text = text.strip(" -–—+|/.,:;")
    text = re.sub(r"\s{2,}", " ", text).strip()
    # ketma-ket takrorlangan so'zlarni yig'amiz: "Obunachi Obunachi"
    words = text.split(" ")
    uniq: list[str] = []
    for w in words:
        if uniq and uniq[-1].lower() == w.lower():
            continue
        uniq.append(w)
    text = " ".join(uniq)
    # "Ko'rishlar ko'rishlar" kabi ildiz takrorini yig'amiz
    text = re.sub(r"\b(\w+)lar\s+\1lar\b", r"\1lar", text, flags=re.I)
    text = re.sub(r"\b(\w+)\s+\1lar\b", r"\1lar", text, flags=re.I)
    text = re.sub(r"\b(\w+)lar\s+\1\b", r"\1lar", text, flags=re.I)
    if not text:
        return "Xizmat"
    text = text[:1].upper() + text[1:]
    if with_emoji:
        # Har bir elementda BITTA emoji bo'lishi shart (dizayn talabi):
        # turi aniqlanmasa ham zaxira emoji qo'yiladi.
        mark = service_emoji(text) or _SERVICE_EMOJI_FALLBACK
        if mark:
            return f"{mark} {text}"
    return text


# Xizmat turi -> yagona emoji. Kalit so'z bo'yicha aniqlanadi.
# Tartib muhim: aniqroq (komment, story) turlar oldin turadi.
_SERVICE_EMOJI_RULES = [
    (("koment", "comment", "izoh"), "💬"),
    (("reaksiya", "reaction"), "❤️"),
    (("save", "saqlab"), "🔖"),
    (("share", "ulash", "repost", "tarqat"), "🔁"),
    (("story",), "📖"),
    (("jonli", "live", "efir"), "🔴"),
    (("premium", "star", "yulduz"), "⭐"),
    (("target",), "🎯"),
    (("so'rovnoma", "sorovnoma", "poll"), "📊"),
    (("random", "tasodifiy"), "🎲"),
    (("gift", "hady", "sovg"), "🎁"),
    (("boost", "voz", "start"), "🚀"),
    (("obunachi", "follow", "subscriber", "member", "a'zo", "azo", "baza"), "👤"),
    (("like", "layk", "yoqtir"), "👍"),
    (("ko'rish", "korish", "prosmotr", "prasmotor", "view"), "👁"),
    (("nakrutka", "tekin", "bepul", "free"), "🎉"),
    (("shikoyat", "spam", "firibgar", "zo'ravon", "pornograf", "giyohvand",
      "noqonuniy", "zararli", "taqlid"), "🚫"),
    # Telegram reaksiya "sovg'a"lari — aniq nomlar bo'yicha
    (("lentali yurak", "gulli yurak"), "💝"),
    (("ayiqcha", "ayiq"), "🧸"),
    (("atirgul", "rose", "guldasta", "gul"), "🌹"),
    (("tort", "tug'ilgan kun"), "🎂"),
    (("raketa",), "🚀"),
    (("kubok",), "🏆"),
    (("uzuk", "ring"), "💍"),
    (("olmos", "diamond"), "💎"),
    (("archa", "yangi yil"), "🎄"),
    (("quyon",), "🐰"),
    (("masqaraboz", "kloun"), "🤡"),
    (("do'kon", "lice", "akkaunt"), "🛍"),
]


def service_emoji(text: str) -> str:
    """Xizmat nomiga mos BITTA emoji qaytaradi (topilmasa — bo'sh)."""
    low = (text or "").lower()
    for keys, mark in _SERVICE_EMOJI_RULES:
        if any(k in low for k in keys):
            return mark
    return ""


# Zaxira: turi aniqlanmagan nomlar uchun ham emoji bo'lishi shart
# (har bir elementda bittadan emoji — dizayn talabi).
_SERVICE_EMOJI_FALLBACK = "✨"


def clean_service_name_plain(name: str) -> str:
    """Emoji'siz variant (matn ichida, tugma ichida ishlatish uchun)."""
    return clean_service_name(name, with_emoji=False)


def detect_panel_currency(rate_per_1000: float) -> str:
    """BITTA rate qiymatidan valyutani taxmin qiladi.

    ⚠️ Bu funksiya endi FAQAT /diag va nazorat uchun. Narx hisoblashda
    ishlatilmaydi — buning o'rniga `detect_catalog_currency()` butun
    katalog bo'yicha qaror qabul qiladi (quyida izohga qarang).

    Muammo shu yerda edi: bitta xizmatning narxi 1 000 dan kichik bo'lsa
    (masalan Reels ko'rishlar rate=20 so'm) u xato "USD" deb olinib,
    12 800 ga ko'paytirilardi va 34 so'm o'rniga 435 200 so'm chiqardi.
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


def detect_catalog_currency(services: list[dict]) -> str:
    """BUTUN katalog valyutasini aniqlaydi (bir panel = bir valyuta).

    NEGA KERAK: avval har bir xizmat alohida taxmin qilinardi. Panelda
    aksariyat narx so'mda (median 13 000) bo'lsa ham, bir nechta arzon
    xizmat (20, 30, 50 so'm) "dollar" deb olinib 12 800 ga ko'payardi.
    Foydalanuvchi 34 so'mlik xizmat uchun 435 200 so'm ko'rardi.

    Qoida: narxlarning MEDIANASI 1 000 dan katta bo'lsa — panel so'mda.
    Median tasodifiy arzon/qimmat xizmatlarga chidamli, shuning uchun
    ishonchli. PANEL_CURRENCY qo'lda "USD"/"UZS" qilib belgilansa —
    o'sha qiymat ustun, LEKIN faqat katalog unga ZID bo'lmasa.

    XAVFSIZLIK: agar PANEL_CURRENCY=USD berilgan bo'lsa-yu, katalog
    medianasi 1 000 dan katta bo'lsa (ya'ni narxlar aniq so'mda), biz
    USD'ni RAD ETAMIZ. Aks holda bitta xato env qiymati butun narxni
    12 800 barobar shishirib yuborardi — bu foydalanuvchini talon-taroj
    qilish bilan barobar. Xato tomonga og'ishdan ko'ra so'mda qolish
    xavfsiz: narx faqat shishmaydi, kamaymaydi.
    """
    setting = (config.PANEL_CURRENCY or "AUTO").upper()

    rates = []
    for s in services or []:
        try:
            r = float(s.get("rate", 0) or 0)
        except (TypeError, ValueError):
            continue
        if r > 0:
            rates.append(r)

    if not rates:
        # Katalog bo'sh — qo'lda berilgan qiymatga ishonamiz, aks holda UZS.
        return setting if setting in ("USD", "UZS") else "UZS"

    rates.sort()
    mid = rates[len(rates) // 2]
    auto = "UZS" if mid >= 1000 else "USD"

    if setting not in ("USD", "UZS"):
        return auto

    # Qo'lda berilgan qiymat katalogga zid bo'lsa — medianaga ishonamiz.
    if setting == "USD" and mid >= 1000:
        logger.warning(
            f"PANEL_CURRENCY=USD berilgan, lekin katalog medianasi {mid:.0f} "
            f"(aniq so'mda). Narx 12 800 ga shishib ketmasligi uchun UZS "
            f"ishlatiladi. Agar panel rostdan dollar bo'lsa, .env dagi "
            f"PANEL_CURRENCY ni tekshiring."
        )
        return "UZS"
    if setting == "UZS" and 0 < mid < 100:
        logger.warning(
            f"PANEL_CURRENCY=UZS berilgan, lekin katalog medianasi {mid:.2f} "
            f"(aniq dollarda). USD ishlatiladi."
        )
        return "USD"
    return setting


def calc_uzs_price(rate_per_1000: float, quantity: int, currency: str | None = None) -> int:
    """Panel narxini so'mga aylantiradi va MARKUP_PERCENT ustama qo'shadi.

    `currency` berilmasa — `_CATALOG_CURRENCY` (butun katalog bo'yicha bir
    marta aniqlangan) ishlatiladi. Bu eng muhim tuzatish: bitta xizmatning
    arzon narxi butun panelni "dollar" deb hisoblashiga yo'l qo'ymaydi.

    currency:
      - "USD" -> rate dollar, USD_TO_UZS ga ko'paytiriladi
      - "UZS" -> rate allaqachon so'mda

    Xatoga chidamli: panel `rate` uchun kutilmagan qiymat (matn, None,
    dict) qaytarsa ham crash bo'lmaydi — bunday xizmat BEPUL emas, balki
    narxi noma'lum deb olinadi va minimal narx qaytadi. Bu foydalanuvchiga
    "0 so'm" ko'rsatib, keyin pul yechishdan ko'ra xavfsizroq.
    """
    try:
        if rate_per_1000 is None or (
            isinstance(rate_per_1000, str) and not rate_per_1000.strip()
        ):
            rate = 0.0  # maydon yo'q — bepul deb qaraladi (eski xulq)
        else:
            rate = float(rate_per_1000)
    except (TypeError, ValueError):
        # rate ni o'qib bo'lmadi (masalan "abc", dict, list) — 0 (BEPUL) deb
        # hisoblash XAVFLI, chunki panel aslida pul yechadi. Shuning uchun
        # "noma'lum" = eng past to'lov chegarasi.
        logger.warning(f"calc_uzs_price: rate o'qilmadi ({rate_per_1000!r}), 100 so'm qaytarildi")
        return 100
    if rate != rate or rate in (float("inf"), float("-inf")):  # NaN / inf
        logger.warning(f"calc_uzs_price: rate noto'g'ri ({rate_per_1000!r})")
        return 100
    # Panelda narx 0.00 bo'lsa — bu haqiqiy BEPUL sinov xizmati.
    # Panel bizdan pul yechmaydi, demak foydalanuvchidan ham yechmaymiz.
    if rate == 0:
        return 0
    if rate < 0:
        # Manfiy narx — panel ma'lumotidagi xato. "BEPUL" deb qabul qilish
        # foydalanuvchini panel to'lovidan qochirishga olib keladi.
        logger.warning(f"calc_uzs_price: manfiy rate ({rate}), 100 so'm qaytarildi")
        return 100
    cur = (currency or _CATALOG_CURRENCY or "UZS").upper()
    if cur == "USD":
        rate *= config.USD_TO_UZS
    try:
        qty = int(quantity)
    except (TypeError, ValueError):
        qty = 0
    qty = max(1, qty)
    uzs_cost = (rate / 1000.0) * qty
    uzs_with_markup = uzs_cost * (1.0 + config.MARKUP_PERCENT / 100.0)
    return max(100, int(math.ceil(uzs_with_markup / 100.0) * 100))


def is_free_rate(rate) -> bool:
    """Panel narxi 0 — xizmat haqiqatan bepul.

    FAQAT aniq 0 bepul hisoblanadi. Manfiy yoki o'qib bo'lmaydigan qiymat
    "bepul" EMAS — aks holda katalog "BEPUL" ko'rsatib, `calc_uzs_price`
    esa pul yechardi (yoki aksi). Ikkalasi bir xil qoidaga bo'ysunishi shart.
    """
    if rate is None:
        return True
    if isinstance(rate, str) and not rate.strip():
        return True
    try:
        return float(rate) == 0
    except (TypeError, ValueError):
        return False


def fmt_price(uzs: int, suffix: str = "") -> str:
    """0 so'm -> «BEPUL», aks holda «12 300 so'm»."""
    if not uzs:
        return "BEPUL"
    return f"{fmt_uzs(uzs)} so'm{suffix}"


def fmt_uzs(amount: int) -> str:
    return f"{amount:,}".replace(",", " ")


def fmt_date(ts) -> str:
    """Unix timestamp -> «06.12.2026» ko'rinishidagi sana."""
    try:
        import datetime as _dt

        return _dt.datetime.fromtimestamp(int(ts)).strftime("%d.%m.%Y")
    except (TypeError, ValueError, OSError, OverflowError):
        return str(ts)


def esc(text) -> str:
    """HTML xavfsiz matn.

    Foydalanuvchi ismi, username'i yoki havolasi to'g'ridan-to'g'ri
    parse_mode="HTML" xabariga qo'yilsa, ular orqali `<a href=...>`
    kabi soxta havola yuborish mumkin. Bu funksiya buni to'sadi.
    """
    import html as _html

    return _html.escape(str(text if text is not None else ""), quote=False)


# ==================== PREMIUM DIZAYN ====================
# Barcha inline tugmalar BIR XIL rangda (bir xil ko'rinish).
BUTTON_STYLE = "primary"

# Bo'limlarni ajratuvchi chiziq — premium ko'rinish
DIVIDER = "━━━━━━━━━━━━━━━"
DIVIDER_SM = "▸▸▸▸▸▸▸▸▸▸▸▸"

# Instagram xizmatlari uchun ogohlantirish.
# ---------------------------------------------------------------
# TARIX (muhim — takrorlanmasin):
#   1-xato: "Sozlamalar → Funksiyalar/Badge → Bayroqni o'chiring".
#           Instagram'da bunday bo'lim YO'Q edi.
#   2-xato: "Account Status ham o'chirilyapti" deb o'ylash.
#           Yo'q — Account Status faqat NATIJANI ko'rsatadi (skrinshot:
#           "Your account meets all our guidelines" + 5 yashil ✓).
# HAQIQIY javob (Instagram Help Center, help.instagram.com/1542122179895279):
#   "Flag for review" HAQIQATAN BOR — lekin u:
#     • Privacy / Account Status ichida EMAS
#     • "Follow and invite friends" bo'limida
#     • Faqat MOBIL ilovada (veb versiyada YO'Q)
#     • Bosqichma-bosqich tarqatilmoqda — ba'zi akkauntlarda umuman
#       ko'rinmasligi mumkin (Instagram o'zi "may not be available to
#       you yet" deb yozgan)
# Panel aynan shu sozlamani nazarda tutadi: yoqilgan bo'lsa, panel
# yuborgan obunachilarning BIR QISMI "Flagged for review" navbatiga
# tushadi — ular son ko'rsatkichiga qo'shilmaydi.
#
# HALOL ANIQLIK: avval bu yerda "son oshmaydi" deb qat'iy yozilgan edi,
# bu NOTO'G'RI. Amalda ko'rinadi (mijoz #44033 da 18 ta o'sishni ko'rdi):
#   • Instagram HAMMA obunachini bir xil baholamaydi — faqat shubhali
#     profilni ushlaydi. Oddiy/real ko'rinadiganlar o'tib ketadi.
#   • Shuning uchun son TO'LIQ to'xtamaydi — o'sish SEKINLASHADI va
#     bir qismi navbatda qoladi.
#   • Navbatda qolganlar 30 kunda avtomatik rad etiladi (yo'qoladi).
# Ya'ni to'g'ri gap: "hech kim kelmaydi" EMAS, "kelganlarning bir qismi
# yo'qoladi". Mijozga buni aytish kerak — aks holda u 18 ta o'sishni
# ko'rib "bot yolg'on gapirdi" deb o'ylaydi.
#
# MUHIM: sozlama o'chirilgandan keyin ham NAVBATDA QOLGANLAR o'zi
# qo'shilmaydi! "30 kun ichida tasdiqlanmasa avtomatik rad etiladi".
# Shuning uchun 2-qadam sifatida navbatni TASDIQLASH ko'rsatiladi.
INSTAGRAM_NOTICE = (
    "<b>📖 INSTAGRAM OBUNACHI — TO'LIQ YO'RIQNOMA</b>\n"
    f"{DIVIDER}\n\n"
    "<i>Buyurtmadan oldin o'qib chiqing. 1 daqiqa vaqt oladi.</i>\n\n"
    # ---------- NEGA KERAK ----------
    "<b>🔍 NEGA BU MUHIM</b>\n"
    "Instagram'da <b>Flag for review</b> degan filtr bor.\n"
    "U yoqilgan bo'lsa, biz yuborgan obunachilar\n"
    "<b>bloklanmaydi</b> — lekin soningizga qo'shilmasdan\n"
    "<b>navbatga</b> tushadi.\n\n"
    "Ya'ni sozlama o'sishni <b>butunlay to'xtatmaydi</b>:\n"
    "• bir qismi o'tib, odatdagidek qo'shiladi\n"
    "• qolganlari navbatda kutadi\n"
    "• navbatdagilar <b>30 kundan keyin avtomatik\n"
    "  rad etiladi</b>\n"
    f"<i>Yo'qolgan obunachilaringiz aynan shu yerda.</i>\n\n"
    # ---------- 1-QADAM ----------
    "<b>🔴 1-QADAM — FILTRNI O'CHIRING</b>\n"
    "1. Instagram'ni oching <i>(faqat telefonda —\n"
    "   kompyuterda YO'Q)</i>\n"
    "2. Profilingizga kiring <i>(pastki o'ng)</i>\n"
    "3. Yuqori o'ngdagi <b>☰</b> ni bosing\n"
    "4. <b>Settings and privacy</b> ga kiring\n"
    "5. <b>Follow and invite friends</b> ni oching\n"
    "6. <b>Flag for review</b> ni bosing\n"
    "7. Uni <b>OFF</b> qiling\n\n"
    "✅ To'g'ri = tugma <b>KULRANG / CHAP</b> tomonda\n"
    "❌ Xato = tugma <b>QORA / O'NG</b> tomonda\n\n"
    "<i>Ruscha ilovada u «Пометить для проверки»,\n"
    "«Подписки и приглашения» ichida.</i>\n"
    "<i>O'zbekcha ilovada: «Obuna bo'lish va\n"
    "taklif qilish» → «Flag for review».</i>\n\n"
    "<i>Topa olmadingizmi? Settings ichidagi qidiruvga\n"
    "<b>flag</b> yoki <b>review</b> deb yozing.</i>\n"
    "<i>Agar umuman ko'rinmasa: Instagram bu funksiyani\n"
    "hali akkauntingizga bermagan. Bu sizning xatoingiz\n"
    "emas — 3-qadamga o'ting.</i>\n\n"
    # ---------- 2-QADAM ----------
    "<b>🟠 2-QADAM — NAVBATNI BO'SHATING</b>\n"
    "<b>Tugmani o'chirish YETMAYDI.</b>\n"
    "Avval ushlanganlarning hammasi navbatda qoladi va\n"
    "30 kunda avtomatik rad etiladi. Ularni tasdiqlash kerak.\n\n"
    "1. Profilingiz\n"
    "2. <b>Followers</b> ni bosing <i>(«Подписчики»)</i>\n"
    "3. <b>Potential spam</b> ni qidiring\n"
    "   <i>(«Потенциальный спам»)</i>\n"
    "4. Uni oching\n"
    "5. Har bir akkaunt yonidagi <b>Confirm</b> ni bosing\n"
    "   <i>(«Подтвердить»)</i>\n\n"
    "<i>«Confirm all» tugmasi YO'Q — bittadan\n"
    "tasdiqlaysiz. Tasdiqlagan sari son oshadi.</i>\n\n"
    # ---------- QOIDA ----------
    "<b>🔍 QAYSI PAPKA EKANINI QANDAY BILISH</b>\n"
    "Instagram papka nomini versiyaga qarab o'zgartiradi.\n"
    "<b>Papka NOMI muhim emas — TUGMASI muhim.</b>\n\n"
    "✅ <b>Confirm</b> / <b>Подтвердить</b> ko'rinsa\n"
    "   → bu TASDIQLASH papkasi. Bosing.\n\n"
    "⛔️ Faqat <b>Delete</b> / <b>Удалить</b> ko'rinsa\n"
    "   va <b>Confirm</b> bo'lmasa\n"
    "   → bu O'CHIRISH papkasi.\n"
    "   <b>HECH NARSANI BOSMANG.</b> Orqaga qayting.\n\n"
    "<b>⚠️ ENG XAVFLI XATO:</b>\n"
    "«Delete all» / «Удалить всех» — bu <b>«Confirm all»</b>\n"
    "EMAS. Uni bossangiz obunachilaringiz butunlay\n"
    "<b>O'CHIRILADI</b>. Qaytarib bo'lmaydi va pul ham\n"
    "qaytmaydi.\n\n"
    "<i>Papka nomlari har xil: «Potential spam»,\n"
    "«Flagged for review», «Flagged»,\n"
    "«Потенциальный спам», «Помечены для\n"
    "проверки» — ba'zida ular BITTA papka.</i>\n"
    "<i>Agar hech biri ko'rinmasa, «Follow requests» /\n"
    "«Запросы на подписку» ni tekshiring — belgilangan\n"
    "akkauntlardan yangi obunalar o'sha yerga tushadi.</i>\n\n"
    # ---------- 3-QADAM ----------
    "<b>🟢 3-QADAM — AKKAUNT TOZALIGINI TEKSHIRISH</b>\n"
    "Bu sahifada <b>o'chiriladigan tugma YO'Q</b> —\n"
    "u faqat natijani ko'rsatadi. Siz tekshirasiz, tuzatmaysiz.\n\n"
    "1. Profilingiz → <b>☰</b>\n"
    "2. <b>Settings and activity</b>\n"
    "3. <b>«Accounts Centre» EMAS</b>\n"
    "   <i>(u Meta'ning sozlamasi, Instagram'niki emas)</i>\n"
    "4. Pastga suring → <b>More info and support</b>\n"
    "5. <b>Account Status</b>\n\n"
    "✅ <i>«Your account meets all our guidelines»</i>\n"
    "   → akkaunt toza, tuzatadigan narsa yo'q.\n"
    "⚠️ Sariq yoki qizil ogohlantirish bo'lsa →\n"
    "   avval o'sha cheklovni hal qiling, keyin buyurtma bering.\n\n"
    # ---------- KEYIN ----------
    "<b>✅ KEYIN NIMA BO'LADI</b>\n"
    "• obunachilar yana qo'shila boshlaydi\n"
    "• navbatni tasdiqlagan sari son oshadi\n"
    "• yetkazish baribir tanlagan xizmatingizga bog'liq —\n"
    "  arzon xizmatlar shunchaki sekinroq\n\n"
    # ---------- YORDAM ----------
    "<b>☎️ HALI HAM CHIQOLMAYAPSIZMI?</b>\n"
    f"Adminga yozing: <b>@{config.SUPPORT_USERNAME}</b>\n"
    "<i>Ko'rib turgan papkangizning skrinshotini yuboring —\n"
    "javob kelguncha hech narsani bosmang.</i>"
)


# QAT'IY OGOHLANTIRISH — to'lovdan OLDIN ko'rsatiladi (o'zbek tilida).
# Faqat Instagram'dagi SOZLAMA NOMLARI inglizcha qoladi, chunki
# ilovada aynan shunday yozilgan — mijoz o'sha nomni izlaydi.
# Shuning uchun bu matn REKLAMA emas, OGOHLANTIRISH: qisqa, qat'iy,
# va pul yo'qotish xavfi birinchi o'ringa chiqarilgan.
# Admin username config'dan olinadi (hardcode emas) — admin o'zgarsa
# "Username not found" xatosi chiqmasin.
INSTAGRAM_RULE = (
    "<b>⛔️ BUYURTMADAN OLDIN — O'QIB CHIQING</b>\n"
    f"{DIVIDER_SM}\n\n"
    "Faqat Instagram uchun. Bu qat'iy qoida.\n\n"
    "<b>1️⃣ Avval shu sozlamani oching</b>\n"
    "Profil → <b>☰</b> <i>(yuqori o'ng)</i>\n"
    "→ <b>Follow and invite friends</b> ni oching\n"
    "→ <b>Flag for review</b> ni bosing\n\n"
    "<b>2️⃣ Yoqilgan bo'lsa — OFF qiling</b>\n"
    "Buyurtmadan oldin u <b>OFF (kulrang)</b>\n"
    "bo'lishi SHART.\n"
    "Yoqilgan bo'lsa, biz yuborgan obunachilar\n"
    "soningizga qo'shilmasdan <b>navbatga</b> tushadi.\n\n"
    "<b>⚠️ Agar yoqilgan bo'lib qolsa:</b>\n"
    "• buyurtmangiz <b>bekor bo'lishi mumkin</b>\n"
    "• va pulingiz <b>qaytarilmasligi mumkin</b>\n"
    "<i>Bu panelning o'z qoidasi — bizning emas.</i>\n\n"
    "<b>3️⃣ Navbatda obunachi bormi?</b>\n"
    "Followers ni bosing → <b>Potential spam</b> ga kiring\n"
    "→ <b>Confirm</b> ni bosing\n"
    "<i>(hech qachon «Delete all» — u o'chiradi)</i>\n\n"
    "<b>4️⃣ Sozlamani topa olmadingizmi?</b>\n"
    "<b>📖 Qo'llanma</b> → <b>5-bo'lim</b> ni oching\n"
    "yoki adminga murojaat qiling:\n"
    f"<b>@{config.SUPPORT_USERNAME}</b>\n\n"
    "<i>Uni o'chirish bepul va 30 soniya vaqt oladi.\n"
    "Iltimos, «Confirm» ni bosishdan OLDIN bajaring.</i>"
)


def is_instagram_service(name: str) -> bool:
    """Xizmat Instagram'ga tegishlimi (ogohlantirish kerakmi)."""
    low = (name or "").lower()
    return any(k in low for k in ("instagram", "insta", "ig ", "ig-", "инстаграм"))


# ============================================================
# KAFOLAT VA TEZLIK
# ============================================================
# MUHIM: panel API kafolat muddatini ham, tezlikni ham ALOHIDA maydon
# sifatida BERMAYDI. Ular faqat xizmat NOMI ichida yozilgan:
#   "IG HQ Obunachi (30 kun)"    -> 30 kun kafolat
#   "IG Obunachi ⭐ Butun umr 🔥" -> umrbod kafolat
#   "⚡️TEZKOR Obunachi⚡️"       -> tez xizmat
# Shuning uchun nomni tahlil qilamiz va mijozga ANIQ ko'rsatamiz.
# Taxmin qilmaymiz: nomda nima yozilgan bo'lsa, o'shani ko'rsatamiz.

# Kafolat muddati: (marta, birlik) -> nomda qanday yozilgani
_WARRANTY_DAYS_RE = re.compile(
    r"(\d+)\s*[-–]?\s*(\d+)?\s*(kun|kunlik|day|days)\b",
    re.I,
)
_WARRANTY_FOREVER_RE = re.compile(
    r"(butun\s*umr|umrbod|umr\s*bo'?yi|umrlik|lifetime|бессрочн|навсегда)",
    re.I,
)
# "NoRefill" / "No Refill" — panel ANIQ "kafolat yo'q" deb yozgan.
# Bu "ko'rsatilmagan" dan farq qiladi: bilsak, mijozga to'g'ri aytamiz.
_WARRANTY_NONE_RE = re.compile(
    r"(no\s*[-_]?\s*refill|norefill|kafolatsiz|без\s*гарант)",
    re.I,
)
# "4–YIL" / "4 yil" kabi yozuvlar
_WARRANTY_YEARS_RE = re.compile(r"(\d+)\s*[-–]?\s*(yil|year|лет)", re.I)
# "2 oy" / "3 oy" kabi
_WARRANTY_MONTHS_RE = re.compile(r"(\d+)\s*[-–]?\s*(oy|month)", re.I)


def get_warranty(name: str) -> str:
    """Xizmat nomidan kafolat muddatini ajratib oladi.

    Qaytaradi: "30 kun", "90 kun", "butun umr", "4 yil", "" (topilmadi).
    Nomda yozilmagan bo'lsa BO'SH qaytadi — taxmin qilmaymiz.
    "NoRefill" bo'lsa ham bo'sh qaytadi — uni `warranty_line` alohida
    "Kafolatsiz" deb ko'rsatadi.
    """
    n = str(name or "")
    if _WARRANTY_NONE_RE.search(n):
        return ""
    if _WARRANTY_FOREVER_RE.search(n):
        return "butun umr"
    m = _WARRANTY_DAYS_RE.search(n)
    if m:
        a = m.group(1)
        b = m.group(2)
        return f"{a}–{b} kun" if b else f"{a} kun"
    m = _WARRANTY_MONTHS_RE.search(n)
    if m:
        return f"{m.group(1)} oy"
    m = _WARRANTY_YEARS_RE.search(n)
    if m:
        return f"{m.group(1)} yil"
    return ""


def get_warranty_days(name: str) -> int:
    """Kafolatni KUNLARDA qaytaradi (solishtirish/saralash uchun).

    0 = kafolat yo'q yoki nomda yozilmagan.
    """
    n = str(name or "")
    if _WARRANTY_NONE_RE.search(n):
        return 0
    if _WARRANTY_FOREVER_RE.search(n):
        return 99999  # umrbod = eng yuqori
    m = _WARRANTY_DAYS_RE.search(n)
    if m:
        # "30-60 kun" -> eng kichigini olamiz (ehtiyotkorlik)
        return int(m.group(1))
    m = _WARRANTY_MONTHS_RE.search(n)
    if m:
        return int(m.group(1)) * 30
    m = _WARRANTY_YEARS_RE.search(n)
    if m:
        return int(m.group(1)) * 365
    return 0


# Tezlik toifalari — nomdagi kalit so'zlar bo'yicha.
# Tartib MUHIM: birinchi mos kelgani ishlatiladi.
# DIQQAT: "speed" so'zini ATAYLAB qo'shmadim — panel nomlarida u shunchaki
# maydon nomi ("Speed : 📍10K/D") bo'lib, xizmat tezligini bildirmaydi.
_SPEED_RULES = (
    # (kalit so'zlar, daraja, yorliq, emoji)
    (("juda tez", "super fast", "eng tezkor", "ultra fast", "instant", "darhol"),
     "fast", "Juda tez", "⚡️⚡️"),
    (("tezkor", "tez", "fast", "быстр", "скоро"),
     "medium", "Tezkor", "⚡️"),
    (("sekin", "slow", "медленн"),
     "slow", "Sekin", "🐢"),
)

# ANIQ tezlik: nom ichida "10K/D", "200K/kun", "5K/day" kabi yozilgan.
# Bu eng ishonchli ma'lumot — panel aynan shuni yozgan.
_EXPLICIT_SPEED_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*([KkMm])\s*(?:[\/•]\s*)?(?:kun|kunda|kuniga|day|d)\b",
    re.I,
)
# "500-1K/D" / "5,000-10,000/day" kabi oraliq
_EXPLICIT_RANGE_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*([KkMm])?\s*[-–]\s*(\d+(?:[.,]\d+)?)\s*([KkMm])\s*"
    r"(?:[\/•]\s*)?(?:kun|kunda|kuniga|day|d)\b",
    re.I,
)

# Boshlanish (start) vaqti — nom ichida yozilgan bo'lsa
_START_RULES = (
    (("instant", "darhol", "0-5min", "0-5 min"), "darhol"),
    (("0-10min", "0-10 min"), "0–10 daqiqa"),
    (("0-30min", "0-30 min"), "0–30 daqiqa"),
    (("0-1hr", "0-1 hr", "0-1h"), "0–1 soat"),
    (("0-6hr", "0-6 hr", "0-6h"), "0–6 soat"),
    (("0-12hr", "0-12 hr"), "0–12 soat"),
    (("0-24hr", "0-24 hr", "24hr"), "0–24 soat"),
)


def _fmt_speed_num(value: float, unit: str) -> str:
    """10000 -> '10K', 1_000_000 -> '1M'."""
    u = unit.upper()
    if u == "M":
        return f"{value:g}M"
    if u == "K":
        return f"{value:g}K"
    return f"{value:g}"


def get_explicit_speed(name: str) -> str:
    """Nomda ANIQ yozilgan tezlikni oladi: '10K/D' -> '10K / kun'.

    Panel tezlikni alohida maydonda bermaydi, lekin ba'zi xizmatlar
    nomida aniq yozib qo'yilgan. Bu eng ishonchli ma'lumot — taxmin emas.
    """
    n = str(name or "")
    m = _EXPLICIT_RANGE_RE.search(n)
    if m:
        lo, unit_l, hi, unit_hi = m.groups()
        unit = unit_hi or unit_l or "K"
        lo_s = _fmt_speed_num(float(lo.replace(",", ".")), unit if not unit_l else unit_l)
        hi_s = _fmt_speed_num(float(hi.replace(",", ".")), unit)
        return f"{lo_s}–{hi_s} / kun"
    m = _EXPLICIT_SPEED_RE.search(n)
    if m:
        val, unit = m.groups()
        return f"{_fmt_speed_num(float(val), unit)} / kun"
    return ""


def get_start_time(name: str) -> str:
    """Nomda yozilgan boshlanish vaqtini oladi: 'Instant' -> 'darhol'."""
    low = str(name or "").lower()
    for keys, label in _START_RULES:
        if any(k in low for k in keys):
            return label
    return ""


def get_speed(name: str) -> tuple[str, str, str]:
    """Xizmat nomidan tezlik toifasini aniqlaydi.

    Qaytaradi: (daraja, yorliq, emoji)
      ("fast",   "Juda tez", "⚡️⚡️")
      ("medium", "Tezkor",   "⚡️")
      ("slow",   "Sekin",    "🐢")
      ("",       "",         "")   <- nomda tezlik yozilmagan
    """
    low = str(name or "").lower()
    for keys, level, label, emoji in _SPEED_RULES:
        if any(k in low for k in keys):
            return level, label, emoji
    return "", "", ""


def speed_line(name: str, rate: float = 0, min_q: int = 0) -> str:
    """Mijozga ko'rsatiladigan TEZLIK qatori — FAQAT panel yozgani.

    Manba faqat IKKITA, ikkisi ham panelning O'Z yozuvi:
      1) Nomda aniq raqam: "10K/D", "200K/kun"  -> "10K / kun"
      2) Nomda sifat so'zi: "TEZKOR", "Juda tez" -> "Tezkor"

    NARX BO'YICHA TEZLIK TAXMIN QILINMAYDI. Avval bu yerda
    "arzon = sekin" qoidasi bilan `🐢 Sekin` / `⚡️ Tezroq` yozilardi.
    Bu to'qima ma'lumot edi:
      • panel tezlik maydonini umuman bermaydi;
      • #531 (3 900) va #476 (9 000) ning haqiqiy tezligi bir xil
        bo'lishi mumkin — narx buni isbotlamaydi;
      • mijoz "⚡️ Tezroq" ni o'qib buyurtma qilsa, 10 kun kutib
        qolsa — bu botning yolg'oni bo'lardi.
    Nomda tezlik haqida hech narsa yozilmagan bo'lsa — BO'SH qaytadi
    va ekranda umuman ko'rsatilmaydi. Ko'rsatmaslik noto'g'ri raqam
    ko'rsatishdan yaxshiroq.
    """
    expl = get_explicit_speed(name)
    if expl:
        return f"📈 <b>{expl}</b>"
    level, label, emoji = get_speed(name)
    if level:
        return f"{emoji} <b>{label}</b>"
    return ""


def warranty_line(name: str) -> str:
    """Mijozga ko'rsatiladigan KAFOLAT qatori (nomdan olinadi).

    Uch xil holat — uchtasi ham mijoz uchun FARQLI:
      • "30 kun"          -> kafolat bor, Refill ishlaydi
      • "Kafolatsiz"      -> panel ANIQ "NoRefill" deb yozgan
      • "ko'rsatilmagan"  -> nomda hech narsa yozilmagan (noma'lum)
    Oxirgi ikkisini bir xil ko'rsatish xato bo'lardi: birinchisida
    mijoz Refill'ni bekorga qidiradi, ikkinchisida esa umid qiladi.
    """
    w = get_warranty(name)
    if w:
        return f"♻️ <b>{w}</b>"
    if _WARRANTY_NONE_RE.search(str(name or "")):
        return "⛔️ <b>Kafolatsiz</b> <i>(Refill yo'q)</i>"
    return "❔ <b>Kafolat ko'rsatilmagan</b>"


def fancy(text: str) -> str:
    """Sarlavhalar uchun qalin (matematik) shrift.

    Faqat lotin harflari almashtiriladi — raqamlar, apostrof va
    tinish belgilari oddiy qoladi (o'qish va nusxalash oson bo'lishi uchun).
    """
    out = []
    for ch in str(text or ""):
        o = ord(ch)
        if 65 <= o <= 90:          # A-Z
            out.append(chr(0x1D5D4 + o - 65))
        elif 97 <= o <= 122:       # a-z
            out.append(chr(0x1D5EE + o - 97))
        else:
            out.append(ch)
    return "".join(out)


def TITLE(text: str) -> str:
    """Yagona sarlavha uslubi: qalin matematik shrift + ajratgich.

    Barcha ekranlarda bir xil ko'rinish bo'lishi uchun faqat shu
    funksiya orqali sarlavha qo'yiladi.
    """
    return f"<b>{fancy(text)}</b>\n{DIVIDER}"


# ==================== TEXNIK PAUZA ====================
# Butun botni to'xtatmasdan FAQAT yangi buyurtmalarni to'sadi.
# Balans to'ldirish, profil, eski buyurtmalar ishlab turadi — mijoz
# pulini yo'qotmaydi va bot "o'lik" ko'rinmaydi.
#
# Manba: config.MAINTENANCE_MODE (env). Qo'shimcha tezkor boshqaruv —
# admin uchun /maint buyrug'i (deploy qilmasdan yoqish/o'chirish).
_MAINT_OVERRIDE: bool | None = None


def maint_active() -> bool:
    """Texnik pauza yoqilganmi (env yoki admin buyrug'i)."""
    if _MAINT_OVERRIDE is not None:
        return _MAINT_OVERRIDE
    return bool(config.MAINTENANCE_MODE)


def maintenance_text() -> str:
    note = config.MAINTENANCE_NOTE
    tail = f"\n\n<b>🕒 {esc(note)}</b>" if note else ""
    return (
        f"<b>🛠 {fancy('TEXNIK ISHLAR')}</b>\n"
        f"{DIVIDER}\n\n"
        "<b>⏸ Buyurtmalar vaqtincha qabul qilinmayapti</b>\n\n"
        "Hozir botda texnik ishlar olib borilmoqda —\n"
        "xizmatlar tekshirilmoqda va yangilanmoqda.\n\n"
        "<b>💰 Balansingiz xavfsiz</b>\n"
        "Buyurtma qabul qilinmagani uchun\n"
        "<b>hech qanday pul yechilmaydi</b>.\n\n"
        "<b>✅ Nima ishlaydi</b>\n"
        "▸ Balans to'ldirish\n"
        "▸ Buyurtmalarim (eski buyurtmalar)\n"
        "▸ Profil va do'st taklif qilish\n\n"
        f"{DIVIDER_SM}\n"
        "<i>Ishlar tugagach shu botda xabar beramiz.</i>" + tail
    )


def maintenance_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[_url_btn("💬 Admin bilan bog'lanish", f"https://t.me/{config.SUPPORT_USERNAME}")]]
    )


async def _maint_notify(message, *, edit: bool = False) -> None:
    """Texnik pauza xabarini yuboradi (tahrirlash imkoni bo'lsa — tahrirlaydi)."""
    text = maintenance_text()
    if edit:
        try:
            await message.edit_text(
                text, reply_markup=maintenance_kb(), parse_mode="HTML"
            )
            return
        except Exception:
            pass
    try:
        await message.answer(
            text, reply_markup=maintenance_kb(), parse_mode="HTML"
        )
    except Exception as e:
        logger.warning(f"texnik pauza xabari yuborilmadi: {e}")


async def _maint_block_cb(callback: types.CallbackQuery) -> None:
    """Callback'ni to'sadi (eski inline tugmalar ham ishlamasin)."""
    try:
        await callback.answer("🛠 Texnik ishlar olib borilmoqda", show_alert=True)
    except Exception:
        pass
    if callback.message is not None:
        await _maint_notify(callback.message, edit=True)


# Kanal config'dan olinadi (config.SPONSOR_CHANNEL). Kodda hardcode YO'Q —
# kanal almashtirilsa faqat .env / Render Environment o'zgaradi.
# Bo'sh bo'lsa majburiy obuna butunlay o'chadi (bot kanalsiz ishlaydi).
# Bot bu kanalga HECH NARSA yozmaydi — faqat a'zolikni tekshiradi.
SPONSOR_CHANNEL = config.SPONSOR_CHANNEL
SPONSOR_URL = (
    f"https://t.me/{SPONSOR_CHANNEL.lstrip('@')}" if SPONSOR_CHANNEL else ""
)


async def _check_sub(user_id: int) -> bool:
    # Kanal sozlanmagan bo'lsa majburiy obuna yo'q — hamma o'tadi.
    if not SPONSOR_CHANNEL:
        return True
    try:
        member = await bot.get_chat_member(SPONSOR_CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        # Bot kanalda admin bo'lmasa yoki kanal topilmasa — mijozni
        # to'sib qo'ymaymiz (aks holda bot butunlay ishlamay qoladi).
        return True


def sub_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_url_btn("Kanalga obuna bo'lish", SPONSOR_URL)],
            [_btn("Obunani tekshirish", "check_sub")],
        ]
    )


@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(callback: types.CallbackQuery):
    if await _check_sub(callback.from_user.id):
        await callback.message.delete()
        await callback.message.answer(
            "Obuna tasdiqlandi. Endi botdan bemalol foydalanishingiz mumkin.",
            reply_markup=main_kb(),
        )
    else:
        await callback.answer("Siz hali kanalga obuna bo'lmadingiz.", show_alert=True)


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
            if await db.register_referral(message.from_user.id, ref_id):
                # Bonus odatda to'lovdan keyin beriladi. Eski rejim
                # (REFERRAL_REQUIRE_TOPUP=0) uchun darhol beramiz.
                if not config.REFERRAL_REQUIRE_TOPUP:
                    try:
                        await db.claim_referral_bonus(
                            message.from_user.id,
                            bonus_uzs=config.REFERRAL_BONUS_UZS,
                            require_paid=False,
                        )
                    except Exception as e:
                        logger.warning(f"referal bonus xato: {e}")
                try:
                    if config.REFERRAL_REQUIRE_TOPUP:
                        _txt = (
                            "<b>🤝 Yangi do'st qo'shildi</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n\n"
                            "Do'stingiz havolangiz orqali botga kirdi.\n\n"
                            f"<b>💰 {fmt_uzs(config.REFERRAL_BONUS_UZS)} so'm</b> bonus "
                            "<b>birinchi marta balans to'ldirilganda</b> "
                            "balansingizga tushadi."
                        )
                    else:
                        _txt = (
                            "<b>🤝 Yangi do'st qo'shildi</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n\n"
                            f"Hisobingizga <b>+{fmt_uzs(config.REFERRAL_BONUS_UZS)} so'm</b> "
                            "bonus qo'shildi."
                        )
                    await bot.send_message(ref_id, _txt, parse_mode="HTML")
                except Exception:
                    pass
    if not await _check_sub(message.from_user.id):
        await message.answer(
            "<b>Botdan foydalanish uchun avval\nkanalimizga obuna bo'ling.</b>",
            reply_markup=sub_kb(),
            parse_mode="HTML",
        )
        return
    await message.answer(
        _start_text(message.from_user.full_name, u["uzs_balance"]),
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


def _start_text(name: str, balance) -> str:
    """Bosh sahifa matni — preview va real bot bir xil ko'rsin."""
    maint_line = (
        f"<b>🛠 {fancy('TEXNIK ISHLAR')}</b>\n"
        "Hozir yangi buyurtmalar qabul qilinmayapti.\n"
        "Balans, profil va eski buyurtmalar ishlaydi.\n"
        f"{DIVIDER_SM}\n\n"
        if maint_active()
        else ""
    )
    return (
        f"<b>👋 Xush kelibsiz, {esc(name)}</b>\n"
        f"{DIVIDER}\n\n"
        f"{maint_line}"
        f"<b>🚀 @{esc(config.BOT_USERNAME)}</b>\n"
        "<i>Telegram · Instagram · TikTok · YouTube uchun\n"
        "tezkor SMM xizmatlari</i>\n\n"
        f"<b>💰 Balansingiz</b>\n{fmt_uzs(balance)} so'm\n\n"
        f"{DIVIDER_SM}\n"
        "<i>Bepul xizmatlar ham mavjud — katalogdagi\n"
        "«Tekin nakrutka» tugmasini bosing.</i>\n\n"
        "👇 Kerakli bo'limni tanlang:"
    )


@dp.message(F.text == "Orqaga")
@dp.message(Command("cancel"))
async def cmd_back(message: types.Message, state: FSMContext):
    await state.clear()
    # main_kb() qaytariladi — foydalanuvchi klaviaturasi yangilanadi
    # (eski emoji'siz menyudan avtomatik yangisiga o'tadi).
    await message.answer(
        f"<b>🏠 {fancy('BOSH MENYU')}</b>\n{DIVIDER}",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "👥 Do'st taklif qilish")
@dp.message(F.text == "Do'st taklif qilish")  # eski klaviatura
async def btn_referral(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    cnt = await db.get_referral_count(uid)
    ref_link = f"https://t.me/{config.BOT_USERNAME}?start=ref_{uid}"
    title = fancy("DO'ST TAKLIF QILING")
    if config.REFERRAL_REQUIRE_TOPUP:
        rules = (
            f"Har bir do'stingiz uchun <b>+{fmt_uzs(config.REFERRAL_BONUS_UZS)} so'm</b>\n"
            "<i>Shart:</i> do'stingiz botga kirib,\n"
            "<b>birinchi marta balans to'ldirsa</b> — bonus darhol\n"
            "balansingizga tushadi.\n\n"
            f"<i>Kunlik chegara: {config.REFERRAL_DAILY_BONUS_LIMIT} ta</i>"
        )
    else:
        rules = (
            "Har bir taklif qilgan do'stingiz uchun\n"
            f"balansingizga <b>+{fmt_uzs(config.REFERRAL_BONUS_UZS)} so'm</b> bonus tushadi."
        )
    await message.answer(
        f"<b>🤝 {title}</b>\n"
        f"{DIVIDER}\n\n"
        f"{rules}\n\n"
        "<b>🔗 Sizning havolangiz</b>\n"
        f"<code>{ref_link}</code>\n\n"
        f"👥 Taklif qilganlar: <b>{cnt} kishi</b>\n\n"
        f"{DIVIDER_SM}\n"
        "<i>Havolani do'stlaringizga yuboring.</i>",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.message(F.text == "👤 Profilim")
@dp.message(F.text == "Profilim")  # eski klaviatura
async def btn_profile(message: types.Message, state: FSMContext):
    await state.clear()
    u = await db.get_or_create_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    cnt = await db.get_referral_count(message.from_user.id)
    await message.answer(
        f"<b>👤 {fancy('PROFILIM')}</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>🆔 ID</b>\n<code>{u['user_id']}</code>\n\n"
        f"<b>💳 Balans</b>\n{fmt_uzs(u['uzs_balance'])} so'm\n\n"
        f"<b>👥 Taklif qilganlar</b>\n{cnt} kishi\n\n"
        f"<b>📅 Ro'yxatdan o'tgan</b>\n{fmt_date(u['created_at'])}\n\n"
        f"{DIVIDER_SM}\n"
        "<i>Bepul xizmatlardan foydalanishni unutmang.</i>",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


# --- KARTA ORQALI BALANS TO'LDIRISH (CHEK BILAN) ---

@dp.message(F.text == "💳 Balans to'ldirish")
@dp.message(F.text == "Balans to'ldirish")  # eski klaviatura
async def btn_topup(message: types.Message, state: FSMContext):
    await state.set_state(TopupStates.waiting_for_receipt)
    cards_text = (
        f"<b>{config.CARD_1_BANK}</b>\n"
        f"<code>{config.CARD_1_NUMBER}</code>\n"
        f"{config.CARD_1_OWNER}\n"
    )
    if config.CARD_2_NUMBER:
        cards_text += (
            f"\n<b>{config.CARD_2_BANK}</b>\n"
            f"<code>{config.CARD_2_NUMBER}</code>\n"
            f"{config.CARD_2_OWNER}\n"
        )
    price_line = f"\n<b>{fmt_uzs(config.TOPUP_MIN_UZS)} so'm</b> dan\n" if config.TOPUP_MIN_UZS else "\n"
    topup_title = fancy("BALANS TO'LDIRISH")
    await message.answer(
        f"<b>💳 {topup_title}</b>\n"
        f"{DIVIDER}\n\n"
        f"{cards_text}"
        f"{price_line}"
        f"{DIVIDER_SM}\n\n"
        "1️⃣ Yuqoridagi kartaga o'tkazma qiling\n"
        "2️⃣ To'lov chekini shu yerga yuboring\n\n"
        "<i>Chek admin tomonidan tekshiriladi va\n"
        "balansingizga pul tushadi.</i>",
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
            f"<b>Iltimos, {wait} soniyadan keyin\nqayta yuboring.</b>\n\n"
            "Chekingiz ko'rib chiqilmoqda.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return
    _TOPUP_LAST[user_id] = now

    pay_id = await db.create_topup(user_id, 0)
    await state.clear()

    await message.answer(
        f"<b>📄 {fancy('CHEK QABUL QILINDI')}</b>\n"
        f"{DIVIDER}\n\n"
        "Admin chekni ko'rib chiqmoqda.\n\n"
        "Tasdiqlangach balansingizga pul tushadi\n"
        "va sizga xabar beriladi.",
        reply_markup=main_kb(),
        parse_mode="HTML",
    )

    adm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _btn("Tasdiqlash", f"adm_pay_custom:{pay_id}"),
                _btn("Rad etish", f"adm_pay_no:{pay_id}"),
            ]
        ]
    )
    caption = (
        f"<b>Yangi to'lov cheki #{pay_id}</b>\n\n"
        f"<b>Foydalanuvchi</b> {esc(username)} (<code>{user_id}</code>)\n\n"
        "Chekdagi summani ko'rib, tasdiqlang."
    )
    for admin_id in config.ADMIN_IDS:
        try:
            if message.photo:
                await bot.send_photo(admin_id, message.photo[-1].file_id, caption=caption, reply_markup=adm_kb, parse_mode="HTML")
            elif message.document:
                await bot.send_document(admin_id, message.document.file_id, caption=caption, reply_markup=adm_kb, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Admin {admin_id} ga chek yuborishda xato: {e}")


@dp.message(TopupStates.waiting_for_receipt, ~F.text.in_(ALL_MENU_TEXTS))
async def step_topup_wrong(message: types.Message, state: FSMContext):
    """Chek kutilyapti, lekin rasm emas — foydalanuvchini yo'naltirmiz."""
    await message.answer(
        "<b>📄 Iltimos, to'lov chekining rasmini\n(skrinshotini) yuboring.</b>\n\n"
        "Chekni rasm yoki fayl sifatida yuboring.\n"
        "Bekor qilish uchun «Orqaga» tugmasini bosing.",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("adm_pay_custom:"))
async def cb_admin_approve_custom(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in config.ADMIN_IDS:
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return
    pay_id = int(callback.data.split(":", 1)[1])
    await state.set_state(AdminTopupStates.waiting_for_pay_amount)
    await state.update_data(pay_id=pay_id)
    await callback.answer()
    await callback.message.reply(
        f"<b>📄 Chek #{pay_id}</b>\n\n"
        "Foydalanuvchi balansiga qancha summa\n"
        "qo'shamiz? (so'mda)\n\n"
        "Masalan: <code>15000</code>",
        parse_mode="HTML",
    )


@dp.message(AdminTopupStates.waiting_for_pay_amount, F.text, ~F.text.in_(ALL_MENU_TEXTS))
async def step_admin_enter_amount(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    raw = message.text.replace(" ", "").replace(",", "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("Faqat musbat raqam kiriting. Masalan: <code>15000</code>", parse_mode="HTML")
        return
    amount_uzs = int(raw)
    data = await state.get_data()
    pay_id = data.get("pay_id")
    await state.clear()

    # Atomik: status 'pending' -> 'approved' + balansga qo'shish.
    # Bir chek ikki marta tasdiqlansa ham balans ikki marta qo'shilmaydi.
    approved = await db.approve_topup(pay_id, amount_uzs)
    if not approved:
        await message.answer("Bu chek allaqachon ko'rib chiqilgan.")
        return
    user_id = approved["user_id"]
    credited = amount_uzs

    # Referal bonusi: FAQAT birinchi haqiqiy to'lovda, bir marta.
    # Soxta akkaunt bilan esa pul ishlab bo'lmaydi — pul to'lash shart.
    if config.REFERRAL_REQUIRE_TOPUP and approved.get("first_topup"):
        try:
            referrer = await db.claim_referral_bonus(
                user_id, bonus_uzs=config.REFERRAL_BONUS_UZS
            )
            if referrer:
                try:
                    await bot.send_message(
                        referrer,
                        "<b>💰 Referal bonusi</b>\n"
                        "━━━━━━━━━━━━━━━━━━\n\n"
                        "Taklif qilgan do'stingiz birinchi marta\n"
                        "balans to'ldirdi.\n\n"
                        f"Hisobingizga <b>+{fmt_uzs(config.REFERRAL_BONUS_UZS)} so'm</b> "
                        "qo'shildi.",
                        reply_markup=main_kb(),
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"referal bonus xato: {e}")

    await message.answer(
        f"Chek #{pay_id} tasdiqlandi.\n"
        f"Foydalanuvchi <code>{user_id}</code> balansiga\n"
        f"<b>+{fmt_uzs(credited)} so'm</b> tushdi.",
        parse_mode="HTML",
    )
    try:
        await bot.send_message(
            user_id,
            "<b>To'lovingiz tasdiqlandi</b>\n\n"
            f"Balansingizga <b>+{fmt_uzs(credited)} so'm</b> qo'shildi.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("adm_pay_no:"))
async def cb_admin_reject_pay(callback: types.CallbackQuery):
    if callback.from_user.id not in config.ADMIN_IDS:
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return
    pay_id = int(callback.data.split(":", 1)[1])
    topup = await db.get_topup(pay_id)
    if not topup or not await db.set_topup_status(pay_id, "rejected"):
        await callback.answer("Bu chek allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    user_id = topup["user_id"]
    await callback.answer("Rad etildi.")
    try:
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + "\n\n<b>RAD ETILDI</b>",
            parse_mode="HTML",
        )
    except Exception:
        pass
    try:
        await bot.send_message(
            user_id,
            "<b>To'lovingiz rad etildi.</b>\n\n"
            "Agar xatolik bo'lsa, adminga murojaat qiling.",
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
        nav.append(_btn("← Oldingi", f"catpage:{page-1}"))
    if page < pages - 1:
        nav.append(_btn("Keyingi →", f"catpage:{page+1}"))
    if nav:
        rows.append(nav)

    # TEKIN NAKRUTKA — har sahifada doim ko'rinadi
    if _free_services():
        rows.append([_btn("🎉 TEKIN NAKRUTKA — BEPUL", "freecat")])

    text = (
        f"<b>🗂 {fancy('XIZMATLAR')}</b>\n"
        f"{DIVIDER}\n\n"
        "Ijtimoiy tarmoqni tanlang.\n"
        f"<i>Sahifa {page+1}/{pages}</i>"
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


@dp.errors()
async def global_error_handler(event: types.ErrorEvent):
    """Kutilmagan xatoni ushlaydi — foydalanuvchi "jim qolib" ketmasligi uchun.

    Handler ichida xato bo'lsa ham foydalanuvchi javob oladi va bot ishlashda
    davom etadi. Xato to'liq logga yoziladi (traceback bilan).
    """
    e = event.exception
    logger.exception(f"Handler xatosi: {type(e).__name__}: {e}")
    upd = event.update
    user_id = None
    if upd.message and upd.message.from_user:
        user_id = upd.message.from_user.id
    elif upd.callback_query and upd.callback_query.from_user:
        user_id = upd.callback_query.from_user.id

    # Tugma "osilib" qolmasligi uchun callback'ni yopamiz (ixtiyoriy qadam).
    if upd.callback_query:
        try:
            await upd.callback_query.answer(
                "Kutilmagan xato. Qaytadan urinib ko'ring.", show_alert=True
            )
        except Exception:
            pass

    if user_id:
        try:
            await bot.send_message(
                user_id,
                f"<b>⚠️ {fancy('KUTILMAGAN XATO')}</b>\n"
                f"{DIVIDER}\n\n"
                "Xizmat vaqtincha javob bermadi.\n"
                "Qaytadan urinib ko'ring yoki\n"
                "adminga murojaat qiling.",
                reply_markup=main_kb(),
                parse_mode="HTML",
            )
        except Exception as send_err:
            logger.warning(f"xato xabarini yuborib bo'lmadi: {send_err}")
    return True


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
            # Rangni olib tashlaymiz, lekin boshqa maydonlar (url, copy_text...)
            # saqlanib qoladi — aks holda havola tugmalari ishlamay qoladi.
            mk = InlineKeyboardMarkup(
                inline_keyboard=[
                    [b.model_copy(update={"style": None}) for b in row]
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
    if maint_active():
        await _maint_notify(target, edit=edit)
        return
    try:
        services = await get_cached_services()
    except Exception as e:
        logger.exception(f"Services fetch error: {e}")
        msg = (
            f"<b>⚠️ {fancy('XIZMATLAR YUKLANMADI')}</b>\n"
            f"{DIVIDER}\n\n"
            "Panel bilan aloqa vaqtincha uzildi.\n"
            "Birozdan so'ng qayta urinib ko'ring.\n\n"
            f"{DIVIDER_SM}\n"
            "<i>Muammo davom etsa — adminga yozing.</i>"
        )
        if edit:
            await target.edit_text(msg, parse_mode="HTML")
        else:
            await target.answer(msg, reply_markup=main_kb(), parse_mode="HTML")
        return
    if not _PLATFORMS:
        _build_catalog(services)
    if not _PLATFORMS:
        msg = (
            f"<b>⚠️ {fancy('XIZMATLAR TOPILMADI')}</b>\n"
            f"{DIVIDER}\n\n"
            "Hozircha katalog bo'sh.\n"
            "Birozdan so'ng qayta urinib ko'ring."
        )
        if edit:
            await target.edit_text(msg, parse_mode="HTML")
        else:
            await target.answer(msg, reply_markup=main_kb(), parse_mode="HTML")
        return
    text, ikb = _categories_view(page)
    await _safe_markup(target, text, ikb.inline_keyboard, edit=edit)


@dp.message(F.text == "🎁 Tekin nakrutka")
@dp.message(F.text == "Tekin nakrutka")  # eski klaviatura
async def btn_free(message: types.Message, state: FSMContext):
    """Menyudagi TEKIN NAKRUTKA tugmasi — bepul xizmatlar."""
    await state.clear()
    if maint_active():
        await _maint_notify(message)
        return
    services = _free_services()
    if not services:
        await message.answer(
            "<b>Hozircha bepul xizmat yo'q.</b>\n\n"
            "Panelda narxi 0 bo'lgan xizmat paydo bo'lsa, avtomatik shu yerda chiqadi.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return

    rows = []
    for s in services:
        sid = int(s.get("service", 0))
        name = clean_service_name(str(s.get("name", "Xizmat")))
        label = f"{_trim(name, 42)} · BEPUL"
        rows.append([_btn(_trim(label, 60), f"srv:{sid}")])

    await message.answer(
        f"<b>🎉 {fancy('TEKIN NAKRUTKA')}</b>\n"
        f"{DIVIDER}\n\n"
        f"🎁 Bepul xizmatlar: <b>{len(services)}</b> ta\n\n"
        "Bu xizmatlar uchun balansingizdan\n"
        "<b>hech qanday pul yechilmaydi</b>.\n\n"
        "<i>Miqdor cheklangan — har bir xizmatda\n"
        "min/max ko'rsatilgan.</i>\n\n"
        "Xizmatni tanlang:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML",
    )


@dp.message(F.text == "🛒 Buyurtma berish")
@dp.message(F.text == "Buyurtma berish")  # eski klaviatura
async def btn_order(message: types.Message, state: FSMContext):
    await state.clear()
    if maint_active():
        await _maint_notify(message)
        return
    if not await _check_sub(message.from_user.id):
        await message.answer(
            "<b>Botdan foydalanish uchun avval\nkanalimizga obuna bo'ling.</b>",
            reply_markup=sub_kb(),
            parse_mode="HTML",
        )
        return
    await _send_categories(message, 0)


@dp.callback_query(F.data.startswith("catpage:"))
async def cb_cat_page(callback: types.CallbackQuery):
    if maint_active():
        await _maint_block_cb(callback)
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Katalog yangilandi, qaytadan oching.", show_alert=True)
        return
    await _send_categories(callback.message, page, edit=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("plat:"))
async def cb_platform(callback: types.CallbackQuery):
    """Platforma tanlandi -> ichki bo'limlar (Obunachilar, Layklar, ...)."""
    if maint_active():
        await _maint_block_cb(callback)
        return
    try:
        idx = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Katalog yangilandi, qaytadan oching.", show_alert=True)
        return
    await _show_platform(callback.message, idx, edit=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("cat:"))
async def cb_category_legacy(callback: types.CallbackQuery):
    """Eski tugmalar uchun (chat tarixida qolgan bo'lsa)."""
    if maint_active():
        await _maint_block_cb(callback)
        return
    try:
        idx = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Katalog yangilandi, qaytadan oching.", show_alert=True)
        return
    await _show_platform(callback.message, idx, edit=True)
    await callback.answer()


_FREE_CACHE: list[dict] = []
_FREE_CACHE_TS: float = 0.0


def _is_free_group_name(group: str) -> bool:
    """Bo'lim nomi «Tekin/Bepul/Free» ekanini bildiradi."""
    low = (group or "").lower()
    return any(k in low for k in ("tekin", "bepul", "nakrutka", "free"))


def _free_services() -> list[dict]:
    """Barcha platformalardagi narxi 0 bo'lgan xizmatlar (keshlangan)."""
    global _FREE_CACHE, _FREE_CACHE_TS
    # Katalog qurilganda yangilanadi — har chaqiriqda qayta hisoblamaymiz
    if _FREE_CACHE_TS >= _CATALOG_TS:
        return _FREE_CACHE
    out: list[dict] = []
    for plat in _PLATFORMS:
        for svcs in _BY_PLATFORM_GROUP.get(plat, {}).values():
            for s in svcs:
                if is_free_rate(_srv_rate(s)):
                    out.append(s)
    _FREE_CACHE = out
    _FREE_CACHE_TS = time.time()
    return out


@dp.callback_query(F.data == "freecat")
async def cb_free_category(callback: types.CallbackQuery):
    """🎁 TEKIN NAKRUTKA — bepul xizmatlar ro'yxati."""
    if maint_active():
        await _maint_block_cb(callback)
        return
    services = _free_services()
    if not services:
        await callback.answer("Hozircha bepul xizmat yo'q.", show_alert=True)
        return

    rows = []
    for s in services:
        sid = int(s.get("service", 0))
        name = clean_service_name(str(s.get("name", "Xizmat")))
        label = f"{_trim(name, 42)} · BEPUL"
        rows.append([_btn(_trim(label, 60), f"srv:{sid}")])
    rows.append([_btn("← Orqaga", "catpage:0")])

    text = (
        f"<b>🎉 {fancy('TEKIN NAKRUTKA')}</b>\n"
        f"{DIVIDER}\n\n"
        f"🎁 Bepul xizmatlar: <b>{len(services)}</b> ta\n\n"
        "Bu xizmatlar uchun balansingizdan\n"
        "<b>hech qanday pul yechilmaydi</b>.\n\n"
        "<i>Miqdor cheklangan — har bir xizmatda\n"
        "min/max ko'rsatilgan.</i>"
    )
    await _safe_markup(callback.message, text, rows, edit=True)
    await callback.answer()


async def _show_platform(message, idx: int, edit: bool = True, page: int = 0):
    if idx < 0 or idx >= len(_PLATFORMS):
        await message.answer("Katalog eskirgan. Qaytadan oching: «Buyurtma berish»")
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
        nav.append(_btn("← Oldingi", f"platp:{idx}:{page-1}"))
    if page < pages - 1:
        nav.append(_btn("Keyingi →", f"platp:{idx}:{page+1}"))
    if nav:
        rows.append(nav)
    # TEKIN NAKRUTKA — platformada bepul xizmat bor bo'lsa ko'rinadi.
    # Agar bepul bo'lim shu sahifada turgan bo'lsa, takrorlash shart emas.
    has_free = any(
        is_free_rate(_srv_rate(s))
        for svcs in groups.values()
        for s in svcs
    )
    if has_free and not any(_is_free_group_name(g) for g in chunk):
        rows.append([_btn("🎉 TEKIN NAKRUTKA — BEPUL", "freecat")])
    rows.append([_btn("← Orqaga", "catpage:0")])

    text = (
        f"<b>{esc(label)}</b>\n"
        f"{DIVIDER}\n\n"
        f"📦 Xizmatlar: <b>{total}</b> · Bo'limlar: <b>{len(names)}</b>\n"
        f"Sahifa: <b>{page+1}/{pages}</b>\n\n"
        "Kerakli bo'limni tanlang:"
    )
    await _safe_markup(message, text, rows, edit=edit)


@dp.callback_query(F.data.startswith("platp:"))
async def cb_platform_page(callback: types.CallbackQuery):
    if maint_active():
        await _maint_block_cb(callback)
        return
    parts = callback.data.split(":")
    idx = int(parts[1])
    page = int(parts[2]) if len(parts) > 2 else 0
    await _show_platform(callback.message, idx, edit=True, page=page)
    await callback.answer()


@dp.callback_query(F.data.startswith("grp:"))
async def cb_group(callback: types.CallbackQuery):
    """Bo'lim tanlandi -> xizmatlar ro'yxati (sahifalab)."""
    if maint_active():
        await _maint_block_cb(callback)
        return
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
        name = clean_service_name(str(s.get("name", "Xizmat")))
        rate = _srv_rate(s)
        price = calc_uzs_price(rate, 1000)
        # Tugmada "1000 ta narxi" ko'rsatilsa, mijoz panelning minimal
        # miqdorini bilmay "arzon" deb o'ylaydi. Minimal buyurtma summasi
        # muhimroq — shuni ko'rsatamiz (lekin 1000 ta bilan bir xil bo'lsa,
        # ortiqcha yozmaymiz).
        try:
            mn = int(float(s.get("min") or 0))
        except (TypeError, ValueError):
            mn = 0
        if mn > 1000:
            min_total = calc_uzs_price(rate, mn)
            price_txt = "BEPUL" if min_total == 0 else f"{fmt_uzs(min_total)} so'm"
            price_txt += f"/{fmt_uzs(mn)}ta"
        else:
            price_txt = "BEPUL" if price == 0 else f"{fmt_uzs(price)} so'm"
        label = f"{price_txt} · {name}"
        rows.append([_btn(_trim(label, 62), f"srv:{sid}")])

    g_label, g_style = _group_display(group)
    nav = []
    if page > 0:
        nav.append(_btn("← Oldingi", f"grp:{pidx}:{gid}:{page-1}"))
    if page < pages - 1:
        nav.append(_btn("Keyingi →", f"grp:{pidx}:{gid}:{page+1}"))
    if nav:
        rows.append(nav)
    rows.append([_btn("← Orqaga", f"plat:{pidx}")])

    text = (
        f"<b>{esc(g_label)}</b>\n"
        f"{DIVIDER}\n\n"
        f"📦 Xizmatlar: <b>{len(services)}</b> · Sahifa: <b>{page+1}/{pages}</b>\n"
        f"🌐 Platforma: {esc(plat)}\n\n"
        "<i>Narx — MINIMAL buyurtma summasi</i>\n"
        "Xizmatni tanlang:"
    )
    await _safe_markup(callback.message, text, rows, edit=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("srv:"))
async def cb_service(callback: types.CallbackQuery, state: FSMContext):
    if maint_active():
        await _maint_block_cb(callback)
        return
    try:
        sid = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Xizmat topilmadi.", show_alert=True)
        return
    srv = None
    try:
        services = await get_cached_services()
        srv = next((x for x in services if int(x.get("service", 0)) == sid), None)
    except Exception as e:
        logger.exception(f"Service lookup error: {e}")
    if not srv:
        await callback.answer("Xizmat topilmadi.", show_alert=True)
        return

    uz_name = clean_service_name(str(srv.get("name", "")))
    raw_rate = srv.get("rate", 0)
    uzs_1k = calc_uzs_price(raw_rate, 1000)

    # min/max ham buzuq bo'lishi mumkin (panel matn/dict qaytarishi mumkin)
    def _safe_int(val, default):
        try:
            n = int(float(val))
        except (TypeError, ValueError):
            return default
        return n if n > 0 else default

    min_q = _safe_int(srv.get("min"), 10)
    max_q = _safe_int(srv.get("max"), 10000)
    if max_q < min_q:
        # Panel ma'lumotida min/max teskari — almashtiramiz (foydalanuvchi
        # hech qanday miqdorni kirita olmay qolmasin).
        logger.warning(f"#{sid}: min({min_q}) > max({max_q}), almashtirildi")
        min_q, max_q = max_q, min_q

    await state.set_state(OrderStates.waiting_for_quantity)
    await state.update_data(
        service_id=sid,
        service_name=uz_name,
        rate=raw_rate,
        min_q=min_q,
        max_q=max_q,
    )
    # MUHIM: mijoz 1000 ta narxini ko'rib "arzon" deb o'ylaydi, lekin
    # panelning MINIMAL miqdori baland bo'lsa — haqiqiy to'lov bir necha
    # barobar ko'p chiqadi. Avval aynan shu narsa tushunmovchilik va
    # shikoyatga sabab bo'lgan. Shuning uchun minimal buyurtma SUMMASI
    # aniq ko'rsatiladi.
    min_total = calc_uzs_price(raw_rate, min_q)
    if uzs_1k == 0:
        price_line = "<b>BEPUL</b> — sinov uchun tekin xizmat"
    else:
        price_line = f"<b>1 000 ta narxi</b>\n{fmt_uzs(uzs_1k)} so'm"
        if min_q != 1000:
            price_line += (
                f"\n\n<b>Minimal buyurtma</b>\n"
                f"{fmt_uzs(min_q)} ta = <b>{fmt_uzs(min_total)} so'm</b>"
            )
    # ---- KAFOLAT VA TEZLIK ----
    # Panel bu ma'lumotlarni ALOHIDA bermaydi — faqat nom ichida yozilgan.
    # Shuning uchun nomdan ajratamiz va mijozga aniq ko'rsatamiz: mijoz
    # "kafolat bormi? qancha?" deb so'ramasin.
    _raw_name = str(srv.get("name", ""))
    warranty = warranty_line(_raw_name)
    speed_txt = speed_line(_raw_name, raw_rate, min_q)
    start_txt = get_start_time(_raw_name)
    info_rows = []
    if speed_txt:
        info_rows.append(f"<b>Tezlik</b> {speed_txt}")
    if start_txt:
        info_rows.append(f"<b>Boshlanish</b> 🔜 {start_txt}")
    if warranty:
        info_rows.append(f"<b>Kafolat</b> {warranty}")
    info_block = ("\n".join(info_rows) + "\n\n") if info_rows else ""

    # Refill (qayta tiklash) faqat kafolat bo'lsa mantiqiy
    refill_hint = ""
    if get_warranty_days(_raw_name) > 0:
        refill_hint = (
            "♻️ <i>Kafolat muddatida obunachi tushsa —\n"
            "«Buyurtmalarim» → Refill orqali bepul tiklanadi.</i>\n\n"
        )

    await callback.message.answer(
        f"<b>{esc(uz_name)}</b>\n"
        f"{DIVIDER}\n\n"
        f"{info_block}"
        f"{price_line}\n\n"
        f"<b>Minimal</b> <code>{min_q}</code>\n"
        f"<b>Maksimal</b> <code>{max_q}</code>\n\n"
        # DIQQAT: panel API tezlik/boshlanish vaqti haqida MA'LUMOT
        # bermaydi. Avval bu yerda "0-1 soat" va "10K-100K / kun" deb
        # yozilgan edi — bu to'qima raqamlar edi va mijozni aldardi:
        # arzon xizmat aslida 24 soatdan keyin ham boshlanishi mumkin.
        # Endi faqat nomda HAQIQATAN yozilgan ma'lumot ko'rsatiladi.
        f"{DIVIDER_SM}\n"
        f"{refill_hint}"
        "<b>1-QADAM</b>\n"
        "Miqdorni yozing:\n"
        f"<code>{min_q}</code> – <code>{max_q}</code>\n\n"
        # Tezlik haqida yozuv SHARTGA bog'liq: panel tezlik bermasa,
        # "tezlik panel ma'lumotidan" deyish yolg'on bo'lardi.
        + (
            "<i>Tezlik va kafolat — panel yozgan ma'lumotdan.</i>"
            if speed_txt
            else
            "<i>Panel bu xizmat uchun tezlik ma'lumotini\n"
            "bermaydi — shuning uchun tezlik ko'rsatilmadi.\n"
            "Aniq vaqtni va'da qilmaymiz.</i>"
        )
        + "\n<i>Buyurtma holatini «Buyurtmalarim» da kuzatib boring.</i>"
        + (
            # Instagram uchun panel talabini OLDINDAN aytamiz.
            "\n\n"
            f"{DIVIDER_SM}\n"
            "<b>⚠️ Instagram uchun</b>\n"
            "1) <b>Flag for review</b> → OFF:\n"
            "   Profil → ☰ → <i>Follow and invite friends</i>\n"
            "   → <b>Flag for review</b> → o'chirish\n"
            "   <i>(ru: «Пометить для проверки»)</i>\n"
            "2) <b>Followers</b> → «Potential spam»\n"
            "   → <b>«Confirm»</b> (ru: «Подтвердить»)\n"
            "   <i>Papka nomi boshqacha bo'lsa ham:\n"
            "   «Confirm» bor papkani oling.\n"
            "   Faqat «Delete/Удалить» bo'lsa —\n"
            "   BOSMANG, o'chirib yuboradi!</i>\n"
            "3) <i>Account Status</i> — tekshiruv\n"
            "   (o'chiriladigan tugma yo'q)\n\n"
            "1-2 bajarilmasa — obunachilarning bir qismi\n"
            "navbatda qolib, 30 kunda rad etiladi."
            if is_instagram_service(uz_name)
            else ""
        ),
        reply_markup=back_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@dp.message(OrderStates.waiting_for_quantity, F.text, ~F.text.in_(ALL_MENU_TEXTS))
async def step_quantity(message: types.Message, state: FSMContext):
    if maint_active():
        await state.clear()
        await _maint_notify(message)
        return
    if not message.text.strip().isdigit():
        await message.answer("Faqat raqam kiriting.")
        return
    qty = int(message.text.strip())
    data = await state.get_data()
    if qty < data["min_q"] or qty > data["max_q"]:
        await message.answer(
            f"Miqdor <b>{data['min_q']}</b> dan <b>{data['max_q']}</b> gacha bo'lishi kerak.",
            parse_mode="HTML",
        )
        return

    uzs_needed = calc_uzs_price(data["rate"], qty)
    await state.update_data(quantity=qty, uzs_needed=uzs_needed)
    await state.set_state(OrderStates.waiting_for_link)
    if uzs_needed == 0:
        price_line = "<b>BEPUL</b>\n<i>Balansingizdan pul yechilmaydi</i>"
    else:
        price_line = (
            f"<b>Aniq narx</b>\n{fmt_uzs(uzs_needed)} so'm <i>({qty} ta uchun)</i>"
        )
    await message.answer(
        f"{price_line}\n"
        f"{DIVIDER_SM}\n\n"
        "<b>2-QADAM</b>\n"
        "Havolani yuboring:\n\n"
        "<code>https://t.me/kanal</code>\n"
        "<code>https://instagram.com/...</code>",
        reply_markup=back_kb(),
        parse_mode="HTML",
    )


@dp.message(OrderStates.waiting_for_link, F.text, ~F.text.in_(ALL_MENU_TEXTS))
async def step_link(message: types.Message, state: FSMContext):
    if maint_active():
        await state.clear()
        await _maint_notify(message)
        return
    link = message.text.strip()
    if not (link.startswith("http://") or link.startswith("https://") or link.startswith("@")):
        await message.answer(
            "To'g'ri havola yuboring.\n"
            "Masalan: <code>https://t.me/kanal</code> yoki <code>@kanal</code>",
            parse_mode="HTML",
        )
        return
    data = await state.get_data()
    qty = data["quantity"]
    uzs_needed = data["uzs_needed"]
    await state.update_data(link=link)
    confirm_label = (
        "TASDIQLASH — BEPUL"
        if uzs_needed == 0
        else f"TASDIQLASH — {fmt_uzs(uzs_needed)} so'm"
    )
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            # TARTIB MUHIM: avval qo'llanma va admin, KEYIN to'lov.
            # Mijoz "Confirm" tugmasini ko'rib, ogohlantirishni o'qimasdan
            # bosib yuborardi. Endi pul tugmasi eng pastda turadi.
            [
                _btn("📖 Qo'llanma (5-bo'lim)", "guide"),
                _url_btn("☎️ Admin", f"https://t.me/{config.SUPPORT_USERNAME}"),
            ],
            [_btn(confirm_label, "confirm_order")],
            # "Bekor qilish" ataylab YO'Q: mijoz buyurtmani har safar
            # bekordan-bekor qilib, panelda "bekor qilish" tarixi
            # to'planib qolardi (panel buni akkauntga nisbatan salbiy
            # baholaydi). Chiqish uchun pastdagi «Orqaga» tugmasi bor —
            # u state'ni tozalaydi va hech qanday pul yechilmaydi.
            [_btn("← Orqaga", "back_home")],
        ]
    )
    sum_line = (
        "<b>BEPUL</b> · 0 so'm"
        if uzs_needed == 0
        else f"<b>{fmt_uzs(uzs_needed)} so'm</b>"
    )
    # Instagram xizmatlari uchun panelning RASMIY ogohlantirishi.
    # Mijoz buni oldindan bilishi shart — keyin "bekor bo'ldi" degan
    # shikoyat kelmasin.
    notice = (
        f"\n\n{INSTAGRAM_RULE}"
        if is_instagram_service(str(data.get("service_name", "")))
        else ""
    )
    await message.answer(
        f"<b>📄 {fancy('BUYURTMA TASDIQLASH')}</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>📦 Xizmat</b>\n{esc(data['service_name'])}\n\n"
        f"<b>🔢 Miqdor</b> {qty} ta\n\n"
        f"<b>🔗 Havola</b>\n<code>{esc(link)}</code>\n\n"
        f"{DIVIDER_SM}\n"
        f"{sum_line}\n\n"
        "Tasdiqlaysizmi?"
        f"{notice}",
        reply_markup=ikb,
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "back_home")
async def cb_back_home(callback: types.CallbackQuery, state: FSMContext):
    """Tasdiqlashdan xavfsiz chiqish — hech qanday pul yechilmaydi.

    «Bekor qilish» tugmasi olib tashlandi (mijoz uni takror-takror bosib,
    panelda salbiy tarix qoldirardi). «Orqaga» esa shunchaki state'ni
    tozalaydi — buyurtma yaratilmaydi va pul tegilmaydi.
    """
    await state.clear()
    await callback.answer("Bekor qilindi.")
    await callback.message.edit_text(
        f"<b>🏠 {fancy('BOSH MENYU')}</b>\n{DIVIDER}\n\n"
        "<i>Buyurtma berilmadi — pul yechilmadi.</i>"
    )


@dp.callback_query(F.data == "cancel_order")
async def cb_cancel_order(callback: types.CallbackQuery, state: FSMContext):
    """ESKI tugma uchun (mijozda avvaldan qolgan xabarlar ishlashi kerak)."""
    await state.clear()
    await callback.answer("Bekor qilindi.")
    await callback.message.edit_text("Buyurtma bekor qilindi.")


@dp.callback_query(F.data == "confirm_order")
async def cb_confirm_order(callback: types.CallbackQuery, state: FSMContext):
    # ENG MUHIM TO'SIQ: texnik pauza paytida pul HECH QACHON yechilmasin.
    # Bundan oldingi tekshiruvlar eskirgan tugma / eski state uchun
    # etarli bo'lmasligi mumkin (foydalanuvchi tasdiqlash xabarini
    # pauza boshlanishidan oldin olgan bo'lishi mumkin).
    if maint_active():
        await state.clear()
        await _maint_block_cb(callback)
        return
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
            "<b>Bu xizmat endi mavjud emas.</b>\n\n"
            "Panelda o'chirilgan bo'lishi mumkin. Katalogni qaytadan oching.",
            parse_mode="HTML",
        )
        return

    current_rate = fresh.get("rate", 0)
    current_price = calc_uzs_price(current_rate, qty)
    if current_price != uzs_needed:
        await state.update_data(rate=current_rate, uzs_needed=current_price)
        if current_price == 0:
            new_line = "🎉 <b>Endi BEPUL.</b>"
        elif current_price > uzs_needed:
            new_line = (
                f"<b>Narx oshdi</b>\n{fmt_uzs(uzs_needed)} so'm → "
                f"<b>{fmt_uzs(current_price)} so'm</b>"
            )
        else:
            new_line = (
                f"<b>Narx tushdi</b>\n{fmt_uzs(uzs_needed)} so'm → "
                f"<b>{fmt_uzs(current_price)} so'm</b>"
            )
        ikb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    _btn(
                        (
                            f"YANGI NARXDA TASDIQLASH — BEPUL"
                            if current_price == 0
                            else f"YANGI NARX — {fmt_uzs(current_price)} so'm"
                        ),
                        "confirm_order",
                    )
                ],
                [_btn("← Orqaga", "back_home")],
            ]
        )
        await callback.answer()
        await callback.message.edit_text(
            f"{new_line}\n"
            f"{DIVIDER}\n\n"
            f"<b>Xizmat</b>\n{esc(data['service_name'])}\n\n"
            f"<b>Miqdor</b> {qty} ta\n\n"
            f"{DIVIDER_SM}\n"
            "<i>Panel narxi o'zgargani uchun yangilandi.\n"
            "Tasdiqlaysizmi?</i>",
            reply_markup=ikb,
            parse_mode="HTML",
        )
        return

    u = await db.get_or_create_user(user_id, callback.from_user.username, callback.from_user.full_name)
    # Bepul xizmat (0 so'm) — balans umuman tekshirilmaydi va yechilmaydi
    if uzs_needed > 0 and u["uzs_balance"] < uzs_needed:
        await state.clear()
        await callback.answer("Balans yetarli emas.", show_alert=True)
        await callback.message.answer(
            f"<b>⚠️ {fancy('BALANS YETARLI EMAS')}</b>\n"
            f"{DIVIDER}\n\n"
            f"<b>💳 Kerak</b> {fmt_uzs(uzs_needed)} so'm\n"
            f"<b>💰 Sizda</b> {fmt_uzs(u['uzs_balance'])} so'm\n\n"
            f"{DIVIDER_SM}\n"
            "«Balans to'ldirish» tugmasi orqali\n"
            "balansni to'ldiring.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return

    if uzs_needed > 0 and not await db.deduct_balance(user_id, uzs_needed):
        await state.clear()
        await callback.answer("Balans yetarli emas.", show_alert=True)
        return

    await callback.answer("Buyurtma yuborilmoqda...")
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
            extra = f"\n\n<b>Panel buyurtma ID</b> <code>{jap_order_id}</code>\nAdminga xabar bering."
        refund_note = (
            "balansingiz qaytarildi"
            if uzs_needed > 0
            else "bepul buyurtma edi, pul yechilmagan"
        )
        await callback.message.edit_text(
            f"<b>⚠️ {fancy('BUYURTMA YUBORILMADI')}</b>\n"
            f"{DIVIDER}\n\n"
            f"<b>💳 To'lov</b> {refund_note}\n\n"
            f"{DIVIDER_SM}\n"
            "<i>Birozdan so'ng qayta urinib ko'ring.</i>" + extra,
            parse_mode="HTML",
        )
        return

    await state.clear()
    asyncio.create_task(_watch_order_completion(jap_order_id, user_id, data["service_name"], qty, uzs_needed))
    price_line = (
        "<b>BEPUL</b> · 0 so'm"
        if uzs_needed == 0
        else f"<b>{fmt_uzs(uzs_needed)} so'm</b>"
    )
    await callback.message.edit_text(
        f"<b>✅ {fancy('BUYURTMA QABUL QILINDI')}</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>🆔 ID</b>\n<code>#{jap_order_id}</code>\n\n"
        f"<b>🔢 Miqdor</b> {qty} ta\n"
        f"<b>💳 To'lov</b> {price_line}\n\n"
        f"{DIVIDER_SM}\n"
        "<i>Bajarilishi bilan xabar beramiz.</i>",
        parse_mode="HTML",
    )


@dp.message(F.text == "📦 Buyurtmalarim")
@dp.message(F.text == "Buyurtmalarim")  # eski klaviatura
async def btn_my_orders(message: types.Message, state: FSMContext):
    await state.clear()
    orders = await db.get_user_orders(message.from_user.id, limit=10)
    if not orders:
        await message.answer(
            f"<b>📦 {fancy('BUYURTMALARIM')}</b>\n"
            f"{DIVIDER}\n\n"
            "Sizda hali buyurtmalar yo'q.\n\n"
            "<i>«Buyurtma berish» tugmasi orqali\n"
            "birinchi buyurtmangizni bering.</i>",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return
    lines = [f"<b>📦 {fancy('BUYURTMALARIM')}</b>\n{DIVIDER}\n"]
    refill_btns = []
    has_pending = False
    for o in orders:
        paid_txt = fmt_price(int(o["uzs_paid"] or 0))
        if str(o["status"]) == "pending":
            has_pending = True
        lines.append(
            f"<code>#{o['jap_order_id']}</code> · {esc(str(o['service_name'])[:24])}\n"
            f"{o['quantity']} ta · {paid_txt} · {_status_label(o['status'])}"
        )
        refill_btns.append(
            _btn(f"Refill #{o['jap_order_id']}", f"refill:{o['jap_order_id']}")
        )
    ikb_rows = [refill_btns[i : i + 2] for i in range(0, len(refill_btns), 2)]
    # Jonli holat tekshirish — faqat kutilayotgan buyurtma bo'lsa foydali.
    if has_pending:
        ikb_rows.append([_btn("🔄 Holatni yangilash", "stchk")])
    lines.append(f"\n{DIVIDER_SM}\n<i>Muammo bo'lsa — Refill tugmasini bosing.</i>")
    await message.answer(
        "\n\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=ikb_rows) if ikb_rows else main_kb(),
        parse_mode="HTML",
    )


def _status_label(status) -> str:
    """Ichki status -> mijozga tushunarli o'zbekcha ko'rinish (bitta emoji).

    Panel statusni turli ko'rinishda yuboradi: `in progress`, `inprogress`,
    `in_progress`, `active`. Hammasi bitta ma'noni bildiradi — avval
    noma'lum status `ℹ️ inprogress` bo'lib chiqardi.
    """
    s = str(status or "pending").strip().lower().replace("_", " ")
    s = " ".join(s.split())  # "in  progress" -> "in progress"
    return {
        "pending": "⏳ Kutilmoqda",
        "waiting": "⏳ Kutilmoqda",
        "queued": "⏳ Navbatda",
        "in progress": "🔄 Bajarilmoqda",
        "inprogress": "🔄 Bajarilmoqda",
        "processing": "🔄 Bajarilmoqda",
        "active": "🔄 Bajarilmoqda",
        "completed": "✅ Bajarildi",
        "complete": "✅ Bajarildi",
        "done": "✅ Bajarildi",
        "partial": "⚠️ Qisman bajarildi",
        "canceled": "↩️ Bekor qilindi",
        "cancelled": "↩️ Bekor qilindi",
        "refunded": "↩️ Pul qaytarildi",
        "fail": "❌ Xatolik",
        "failed": "❌ Xatolik",
    }.get(s, f"ℹ️ {s}")


@dp.callback_query(F.data == "stchk")
async def cb_status_check(callback: types.CallbackQuery):
    """Panelga JONLI so'rov: kutilayotgan buyurtmalarning haqiqiy holati.

    NEGA KERAK: mijoz 1 soat kutib "nega obunachi tushmadi?" deb so'raydi.
    Avval faqat DB'dagi "pending" ko'rinardi — bu panel holatini aks
    ettirmasdi. Endi panelga to'g'ridan-to'g'ri so'rov yuboriladi.
    """
    user_id = callback.from_user.id
    orders = await db.get_user_orders(user_id, limit=10)
    if not orders:
        await callback.answer("Buyurtmalar yo'q.", show_alert=True)
        return
    await callback.answer("Tekshirilmoqda...")
    lines = [f"<b>🔄 {fancy('JONLI HOLAT')}</b>\n{DIVIDER}\n"]
    checked = 0
    for o in orders:
        oid = int(o["jap_order_id"])
        local = str(o["status"] or "pending")
        # Yakunlangan buyurtmalarni qayta so'ramaymiz (panel yukini tejash).
        if local in ("completed", "canceled", "refunded", "partial"):
            lines.append(
                f"<code>#{oid}</code> · {esc(str(o['service_name'])[:22])}\n"
                f"{_status_label(local)}"
            )
            continue
        try:
            st = await jap_api.get_order_status(oid)
            live = _panel_status(st)
            checked += 1
            # TARTIB MUHIM: pulni AVVAL qaytaramiz. `refund_order_once`
            # status 'pending' bo'lishini talab qiladi; agar oldin status
            # yangilansa, qaytarish jim muvaffaqiyatsiz bo'lardi.
            if live in ("canceled", "refunded") and local not in (
                "canceled", "refunded", "completed", "partial"
            ):
                await db.refund_order_once(oid, user_id, int(o["uzs_paid"] or 0))
            if live and live != local:
                await db.update_order_status(oid, live)
            # Mijozga ENG MUHIM raqam: qancha yetkazildi.
            prog = ""
            try:
                q = int(st.get("quantity") or o.get("quantity") or 0)
                rem = int(st.get("remains"))
                if q and rem is not None:
                    done = max(0, q - rem)
                    prog = f"\n<i>{done} / {q} ta yetkazildi</i>"
            except (TypeError, ValueError):
                prog = ""
            lines.append(
                f"<code>#{oid}</code> · {esc(str(o['service_name'])[:22])}\n"
                f"{_status_label(live or local)}{prog}"
            )
        except Exception as e:
            logger.warning(f"stchk: #{oid} holat so'rovi xato: {e}")
            lines.append(
                f"<code>#{oid}</code> · {esc(str(o['service_name'])[:22])}\n"
                f"{_status_label(local)} <i>(panel javob bermadi)</i>"
            )
    lines.append(f"\n{DIVIDER_SM}\n<i>Panelga so'rov yuborildi ({checked} ta).</i>")
    try:
        await callback.message.edit_text("\n\n".join(lines), parse_mode="HTML")
    except TelegramBadRequest:
        await callback.message.answer("\n\n".join(lines), parse_mode="HTML")


@dp.callback_query(F.data.startswith("refill:"))
async def cb_refill_order(callback: types.CallbackQuery):
    # Refill ham panelga so'rov yuboradi — texnik ishlar paytida to'samiz.
    if maint_active():
        await _maint_block_cb(callback)
        return
    try:
        jap_order_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Xato so'rov.", show_alert=True)
        return
    # Egalik tekshiruvi: faqat o'z buyurtmangizni tiklaysiz
    order = await db.get_order(jap_order_id)
    if not order or int(order["user_id"]) != callback.from_user.id:
        await callback.answer("Bu buyurtma sizga tegishli emas.", show_alert=True)
        return
    try:
        res = await jap_api.refill_order(jap_order_id)
        if isinstance(res, dict) and res.get("error"):
            await callback.answer("Bu buyurtma uchun Refill mavjud emas yoki muddati tugagan.", show_alert=True)
        else:
            await callback.answer("Qayta tiklash so'rovi yuborildi.", show_alert=True)
    except Exception:
        await callback.answer("Refill so'rovida xatolik yuz berdi.", show_alert=True)


@dp.message(F.text == "📖 Qo'llanma")
@dp.message(F.text == "Qo'llanma")  # eski klaviatura
async def btn_guide(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        GUIDE_TEXT,
        reply_markup=main_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "guide")
async def cb_guide(callback: types.CallbackQuery, state: FSMContext):
    """Tasdiqlash ekranidagi «📖 Qo'llanma» tugmasi.

    MUHIM: bu yerda state TOZALANMAYDI va buyurtma YO'QOLMAYDI —
    mijoz shunchaki qo'llanmani o'qib, orqaga qaytib buyurtmani
    davom ettirishi kerak. Aks holda u "qo'llanmani ochdim,
    buyurtmam yo'q bo'lib qoldi" deb shikoyat qilardi.
    """
    await callback.answer()
    await callback.message.answer(GUIDE_TEXT, parse_mode="HTML")
    await callback.message.answer(
        "<i>⬆️ Yuqoridagi qo'llanma. Buyurtmangiz bekor bo'lmadi —\n"
        "orqaga qaytib «TASDIQLASH» ni bosishingiz mumkin.</i>",
        parse_mode="HTML",
    )


GUIDE_TEXT = (
    f"<b>📖 {fancy('QO\'LLANMA')}</b>\n"
    f"{DIVIDER}\n\n"
        "<b>1️⃣ Havola qanday olinadi?</b>\n"
        "Telegram: kanal/post ustiga bosib\n"
        "<i>Havolani nusxalash</i>\n"
        "Instagram / TikTok / YouTube: ⋮ →\n"
        "<i>Ulashish → Havolani nusxalash</i>\n\n"
        "<b>2️⃣ Buyurtma qachon boshlanadi?</b>\n"
        "Xizmatga qarab farq qiladi — arzon\n"
        "xizmatlar sekinroq boshlanadi.\n"
        "Aniq holatni «Buyurtmalarim» →\n"
        "«🔄 Holatni yangilash» da ko'rasiz.\n\n"
        "<b>3️⃣ Kafolat (Refill) nima?</b>\n"
        "30/60/90/365 kun yoki umrbod.\n"
        "Obunachi tushsa, «Buyurtmalarim» dagi\n"
        "Refill tugmasi orqali bepul tiklanadi.\n"
        "Arzon / kafolatsiz xizmatlar tiklanmaydi.\n\n"
        "<b>4️⃣ Buyurtma bekor bo'lsa?</b>\n"
        "Pul avtomatik balansingizga qaytadi.\n\n"
        "<b>5️⃣ Instagram: «Flag for review» sozlamasi</b>\n"
        "Bu — panel aytgan «bayroq». Yoqilgan bo'lsa,\n"
        "kelgan obunachilar <b>navbatga</b> tushadi.\n\n"
        "<b>Nima bo'ladi (aniq):</b>\n"
        "• Obunachilar <b>kelishda davom etadi</b>,\n"
        "  lekin navbatda turadi;\n"
        "• Son <b>to'liq to'xtamaydi</b> — bir qismi\n"
        "  o'tadi, bir qismi ushlanadi;\n"
        "• Navbatda qolganlar <b>30 kunda</b> rad etiladi.\n"
        "Ya'ni «hech kim kelmaydi» emas —\n"
        "<b>kelganlarning bir qismi yo'qoladi</b>.\n\n"
        "<b>A) Sozlamani o'chirish (ASOSIY)</b>\n"
        "1. Instagram'ni oching\n"
        "   <i>(faqat telefonda — kompyuterda YO'Q)</i>\n"
        "2. Profilingizga kiring <i>(pastki o'ng)</i>\n"
        "3. Yuqori o'ngdagi <b>☰</b> ni bosing\n"
        "4. <b>Settings and privacy</b> ga kiring\n"
        "5. <b>Follow and invite friends</b> ni oching\n"
        "   <i>(uz: «Obuna bo'lish va taklif qilish»)</i>\n"
        "   <i>(ru: «Подписки и приглашения»)</i>\n"
        "6. <b>Flag for review</b> ni bosing\n"
        "   <i>(ru: «Пометить для проверки»)</i>\n"
        "7. Uni <b>OFF</b> qiling\n"
        "   <i>tugma KULRANG / CHAP tomonda bo'lsin</i>\n\n"
        "<i>Topa olmadingizmi? Settings ichidagi\n"
        "qidiruvga <b>flag</b> yoki <b>review</b> deb yozing.</i>\n"
        "<i>Umuman ko'rinmasa — Instagram bu funksiyani\n"
        "hali akkauntingizga bermagan. Bu sizning\n"
        "xatoingiz emas.</i>\n\n"
        "<b>B) Navbatni bo'shatish (Juda muhim!)</b>\n"
        "Sozlamani o'chirish YETMAYDI —\n"
        "avval yuborilganlar navbatda QOLADI.\n\n"
        "1. Profilingizga kiring\n"
        "2. <b>Followers</b> ni bosing <i>(«Подписчики»)</i>\n"
        "3. <b>Potential spam</b> ni qidiring\n"
        "   <i>(«Потенциальный спам»)</i>\n"
        "4. Uni oching\n"
        "5. Har bir akkaunt yonidagi <b>Confirm</b> ni bosing\n"
        "   <i>(«Подтвердить»)</i>\n\n"
        "<i>«Confirm all» tugmasi YO'Q — bittadan\n"
        "tasdiqlaysiz. Tasdiqlagan sari son oshadi.</i>\n\n"
        "<i>🔍 QAYSI PAPKA EKANINI QANDAY BILISH:\n"
        "Instagram papka nomini versiyaga qarab\n"
        "o'zgartiradi. Papka NOMI emas, TUGMASI muhim:\n\n"
        "✅ «Confirm» / «Подтвердить» bor\n"
        "   -> bu TASDIQLASH papkasi, bosing.\n\n"
        "⛔️ Faqat «Delete» / «Удалить» bor,\n"
        "   «Confirm» YO'Q -> bu O'CHIRISH papkasi.\n"
        "   HECH NARSANI BOSMANG, orqaga qayting!</i>\n\n"
        "<i>⚠️ ENG XAVFLI XATO:\n"
        "«Delete all» / «Удалить всех» — bu «Confirm all»\n"
        "EMAS. Uni bossangiz obunachilar butunlay\n"
        "O'CHIRILADI — qaytarib bo'lmaydi, pul ham\n"
        "qaytmaydi.</i>\n\n"
        "<i>Papka nomi har xil: «Potential spam»,\n"
        "«Flagged for review», «Flagged»,\n"
        "«Потенциальный спам», «Помечены для\n"
        "проверки» — ba'zida BITTA papka.</i>\n\n"
        "<i>✅ «Потенциальный спам» da «Подтвердить»\n"
        "bosilsa — navbatdagilar qo'shiladi.\n"
        "30 kun ichida tasdiqlamasangiz\n"
        "avtomatik rad etiladi — pul behuda ketadi.</i>\n\n"
        "<b>C) Akkaunt tozaligini tekshirish</b>\n"
        "Bu sahifada o'chiriladigan tugma YO'Q —\n"
        "u faqat natijani ko'rsatadi. Siz tekshirasiz.\n\n"
        "1. Profilingizga kiring → <b>☰</b> ni bosing\n"
        "2. <b>Settings and activity</b> ga kiring\n"
        "3. <b>«Accounts Centre» EMAS!</b>\n"
        "   <i>(u Meta'ning sozlamasi)</i>\n"
        "4. Pastga suring →\n"
        "   <b>More info and support</b> ni oching\n"
        "5. <b>Account Status</b> ni bosing\n\n"
        "<i>Bu sahifada o'chiriladigan tugma YO'Q —\n"
        "u faqat natijani ko'rsatadi:\n"
        "✅ «Your account meets all our guidelines»\n"
        "— hammasi joyida.\n"
        "⚠️ Sariq/qizil ogohlantirish bo'lsa —\n"
        "avval o'sha cheklovni hal qiling.</i>\n\n"
        f"{DIVIDER_SM}\n"
        "<i>Bepul xizmatlar ham bor —\n"
        "«Tekin nakrutka» tugmasini bosing.</i>"
)


@dp.message(F.text == "☎️ Admin")
@dp.message(F.text == "Admin")  # eski klaviatura
async def btn_admin_contact(message: types.Message, state: FSMContext):
    await state.clear()
    ikb = InlineKeyboardMarkup(
        inline_keyboard=[
            [_url_btn("📝 Adminga yozish", f"https://t.me/{config.SUPPORT_USERNAME}")]
        ]
    )
    await message.answer(
        f"<b>☎️ {fancy('ADMIN BILAN ALOQA')}</b>\n"
        f"{DIVIDER}\n\n"
        "Savol, taklif yoki muammo bo'lsa\n"
        "adminga murojaat qiling.\n\n"
        f"{DIVIDER_SM}\n"
        f"<b>@{config.SUPPORT_USERNAME}</b>",
        reply_markup=ikb,
        parse_mode="HTML",
    )


VNUM_PRODUCTS = [
    ("telegram", "Telegram"),
    ("whatsapp", "WhatsApp"),
    ("instagram", "Instagram"),
    ("tiktok", "TikTok"),
    ("facebook", "Facebook"),
    ("twitter", "Twitter / X"),
    ("google", "Google / Gmail"),
    ("youtube", "YouTube"),
    ("discord", "Discord"),
    ("tinder", "Tinder"),
    ("uber", "Uber"),
    ("amazon", "Amazon"),
    ("paypal", "PayPal"),
    ("line", "Line"),
    ("viber", "Viber"),
    ("signal", "Signal"),
    ("snapchat", "Snapchat"),
    ("microsoft", "Microsoft"),
    ("openai", "OpenAI / ChatGPT"),
    ("steam", "Steam"),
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
    return f"{flag} {name}" if flag else name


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
        pair.append(_btn(label, f"vnum:{key}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _vnum_maintenance_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_url_btn("📝 Adminga yozish", f"https://t.me/{config.SUPPORT_USERNAME}")]
        ]
    )


VNUM_MAINTENANCE_TEXT = (
    f"<b>📞 {fancy('VIRTUAL RAQAMLAR')}</b>\n"
    f"{DIVIDER}\n\n"
    "<b>🛠 Ta'mirlash ishlari davom etmoqda</b>\n\n"
    "Hozircha bu bo'lim vaqtincha ishlamayapti.\n"
    "Biz raqam provayderini almashtiryapmiz —\n"
    "narxlar va mavjud raqamlar tekshirilmoqda.\n\n"
    "<b>⏳ Tez orada ishga tushadi.</b>\n\n"
    f"{DIVIDER_SM}\n"
    "Bu vaqt ichida SMM xizmatlarimiz\n"
    "(obunachilar, layklar, ko'rishlar)\n"
    "<b>to'liq ishlayapti</b>.\n\n"
    "Savolingiz bo'lsa, adminga yozing."
)


@dp.message(F.text == "📞 Virtual raqam")
@dp.message(F.text == "Virtual raqam")  # eski klaviatura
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
            "<b>⚠️ Virtual raqamlar hozircha o'chirilgan.</b>\n\n"
            "Admin <code>FIVESIM_API_KEY</code> ni sozlashi kerak.",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
        return
    await message.answer(
        f"<b>📞 {fancy('VIRTUAL RAQAMLAR')}</b>\n"
        f"{DIVIDER}\n\n"
        "SMS-aktivatsiya uchun raqam oling.\n\n"
        "Qaysi xizmat uchun raqam kerak?\n\n"
        "<i>Narxlar avtomatik hisoblanadi va\n"
        "balansingizdan yechiladi.</i>",
        reply_markup=_vnum_products_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("vnum:"))
async def cb_vnum_service(callback: types.CallbackQuery):
    if config.VNUM_MAINTENANCE:
        await callback.answer("Bo'lim ta'mirlashda.", show_alert=True)
        return
    product = callback.data.split(":", 1)[1]
    await callback.answer("Narxlar yuklanmoqda...")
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
                f"<b>⚠️ 5SIM serveriga ulanib bo'lmadi</b>\n\n"
                f"<i>Xizmat: {label}</i>\n\n"
                "Sabablari:\n"
                "• 5SIM API kaliti noto'g'ri yoki muddati tugagan\n"
                "• Server vaqtincha ishlamayapti\n\n"
                "Admin <code>/fivesim</code> buyrug'i bilan holatni tekshirsin."
            )
        else:
            text = (
                f"<b>📭 {label}</b> uchun hozircha bo'sh raqam yo'q.\n\n"
                "Boshqa xizmat yoki keyinroq urinib ko'ring."
            )
        await _safe_edit(
            callback.message,
            text,
            [[_btn("Orqaga", "vnum_back")]],
        )
        return

    rows = []
    for uzs_price, code, _rub in shown:
        rows.append([
            _btn(
                f"{_vnum_country_label(code)} — {fmt_uzs(uzs_price)} so'm",
                f"vbuy:{product}:{code}",
            )
        ])
    rows.append([_btn("Orqaga", "vnum_back")])

    text = (
        f"<b>🌍 {fancy(label)}</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>Mavjud davlatlar</b> {total} ta\n\n"
        "<i>Eng arzonlari yuqorida.\n"
        "Narx ustama bilan hisoblangan.</i>\n\n"
        "Davlatni tanlang:"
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
        f"<b>📞 {fancy('VIRTUAL RAQAMLAR')}</b>\n"
        f"{DIVIDER}\n\n"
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
        await callback.answer("Bo'lim ta'mirlashda. Tez orada ishga tushadi.", show_alert=True)
        return

    if not config.FIVESIM_API_KEY:
        await callback.answer("Virtual raqamlar hozircha o'chirilgan (admin sozlashi kerak).", show_alert=True)
        return

    # --- NARXNI SERVERDA QAYTA HISOBLAYMIZ ---
    # Foydalanuvchi callback'idagi narxga HECH QACHON ishonmaymiz.
    try:
        prices = await fivesim_api.get_prices(product)
    except Exception as e:
        logger.warning(f"5SIM narx olish xato: {e}")
        await callback.answer("Narxni tekshirib bo'lmadi. Keyinroq urinib ko'ring.", show_alert=True)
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
            "Bu davlatda raqam tugagan. Boshqa davlat tanlang.", show_alert=True
        )
        return

    uzs_price = _vnum_price_uzs(min_cost_rub)

    # Ketma-ket ikki marta bosishdan himoya (ikki raqam sotib olinmasin)
    if user_id in _VNUM_BUSY:
        await callback.answer("Oldingi so'rov bajarilmoqda...", show_alert=True)
        return
    _VNUM_BUSY.add(user_id)
    try:
        bal = await db.get_balance(user_id)
        if bal < uzs_price:
            await callback.answer(
                f"Balans yetarli emas. Kerak: {fmt_uzs(uzs_price)} so'm", show_alert=True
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
            alert = "Hozircha bu davlatda bo'sh raqam yo'q. Boshqasini tanlang."
            if "no free phones" in err.lower() or "no numbers" in err.lower():
                alert = "Bu davlatda raqam tugagan. Boshqa davlat tanlang."
            elif "balance" in err.lower():
                logger.error("5SIM balans tugadi")
                alert = "Texnik xatolik. Admin xabardor qilindi."
                for aid in config.ADMIN_IDS:
                    try:
                        await bot.send_message(
                            aid,
                            "5SIM balans/xatolik. <code>/fivesim</code> bilan tekshiring.",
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
            await callback.answer("Balans yetarli emas.", show_alert=True)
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
                [_btn("Kod keldi · Tugatish", f"vfinish:{order_id}")],
                [_btn("Bekor qilish", f"vcancel:{order_id}")],
            ]
        )
        prod_label = dict(VNUM_PRODUCTS).get(product, product.capitalize())
        await callback.message.edit_text(
            f"<b>📱 {fancy('RAQAM OLINDI')}</b>\n"
            f"{DIVIDER}\n\n"
            f"<b>📦 Xizmat</b> {prod_label}\n"
            f"<b>🌍 Davlat</b> {_vnum_country_label(country)}\n"
            f"<b>☎️ Raqam</b>\n<code>{esc(phone)}</code>\n"
            f"<b>💳 Narxi</b> {fmt_uzs(uzs_price)} so'm\n\n"
            f"{DIVIDER_SM}\n"
            "<i>SMS-kod kelishini kutyapman.\n"
            "Kod kelgach «Tugatish» ni bosing\n"
            "yoki bekor qiling.</i>",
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
        await callback.answer("Bu raqam sizga tegishli emas.", show_alert=True)
        return
    if order_id in _VNUM_DONE:
        await callback.answer("Bu buyurtma allaqachon yopilgan.", show_alert=True)
        return
    _VNUM_DONE.add(order_id)  # watcher bekor qilingan deb pul qaytarmasin
    try:
        await fivesim_api.finish_order(order_id)
    except Exception:
        pass
    await callback.message.edit_text(
        f"<b>✅ {fancy('BUYURTMA YAKUNLANDI')}</b>\n"
        f"{DIVIDER}\n\n"
        "Rahmat! Xizmatimizdan foydalanganingiz uchun\n"
        "tashakkur.",
        parse_mode="HTML",
    )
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
        await callback.answer("Bu raqam sizga tegishli emas.", show_alert=True)
        return

    _VNUM_DONE.add(order_id)  # watcher ikkinchi marta pul qaytarmasin
    try:
        res = await fivesim_api.cancel_order(order_id)
    except Exception as e:
        logger.exception(f"5SIM cancel xato: {e}")
        _VNUM_DONE.discard(order_id)
        await callback.answer("Bekor qilishda xatolik. Keyinroq urinib ko'ring.", show_alert=True)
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
                f"<b>✅ {fancy('BEKOR QILINDI')}</b>\n"
                f"{DIVIDER}\n\n"
                f"<b>💰 {fmt_uzs(amount)} so'm</b>\n"
                "balansingizga qaytarildi."
            )
        elif refunded:
            text = (
                f"<b>✅ {fancy('BEKOR QILINDI')}</b>\n"
                f"{DIVIDER}\n\n"
                "Buyurtma yopildi."
            )
        else:
            text = (
                f"<b>✅ {fancy('BEKOR QILINDI')}</b>\n"
                f"{DIVIDER}\n\n"
                "<i>Agar pul yechilgan bo'lsa,\n"
                "admin tekshiradi.</i>"
            )
        await callback.message.edit_text(text, parse_mode="HTML")
    else:
        _VNUM_DONE.discard(order_id)
        await callback.answer(
            "Bekor qilib bo'lmadi (kod kelgan yoki vaqt o'tgan bo'lishi mumkin).",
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
                    f"<b>💬 {fancy('SMS KOD KELDI')}</b>\n"
                    f"{DIVIDER}\n\n"
                    f"<b>☎️ Raqam</b>\n<code>{esc(phone)}</code>\n"
                    f"<b>🔑 Kod</b>\n<code>{esc(code)}</code>",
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
                        f"<b>⏰ {fancy('VAQT TUGADI')}</b>\n"
                        f"{DIVIDER}\n\n"
                        f"<b>☎️</b> <code>{esc(phone)}</code>\n\n"
                        f"<b>💰 {fmt_uzs(uzs_price)} so'm</b>\n"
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
            "<b>FIVESIM_API_KEY yo'q.</b>\n\n"
            "Render → Environment → <code>FIVESIM_API_KEY</code> qo'shing.\n"
            "Kalit: https://5sim.net → Profil → API",
            parse_mode="HTML",
        )
        return
    lines = [f"<b>📞 5SIM HOLATI</b>\n{DIVIDER}\n"]
    try:
        prof = await fivesim_api.get_balance()
        bal = prof.get("balance", "?")
        cur = prof.get("currency", "")
        lines.append(f"<b>💰 Balans</b> {bal} {cur}")
        lines.append(f"<b>📧 Email</b> <code>{prof.get('email', '?')}</code>")
        try:
            if float(bal) <= 0:
                lines.append("\n<b>⚠️ Balans 0.</b> Raqam sotib olib bo'lmaydi.")
        except (TypeError, ValueError):
            pass
    except Exception as e:
        lines.append(f"<b>❌ Profil olinmadi</b> <code>{esc(e)}</code>")
    lines.append(f"\n<b>💱 RUB_TO_UZS</b> {config.RUB_TO_UZS}")
    lines.append(f"<b>📈 VNUM_MARKUP</b> {config.VNUM_MARKUP_PERCENT}%")
    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("order"))
async def cmd_order(message: types.Message):
    """Admin: buyurtmaning HAQIQIY holatini panelda tekshirish.

    Ishlatish: /order 44033

    MUHIM: avval bu buyruq "Xizmat"ni bo'sh, "Miqdor"ni `None ta` deb
    ko'rsatardi — `db.get_order()` faqat 3 ta ustun qaytarardi. Endi
    to'liq ma'lumot + panelning HAQIQIY yetkazilgan soni ko'rsatiladi:

        Qolgan 1982  ->  demak 2000 tadan 18 tasi yetkazilgan.
    """
    if message.from_user.id not in config.ADMIN_IDS:
        return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer(
            "<b>❓ Ishlatish</b>\n<code>/order 44033</code>\n\n"
            "Buyurtmaning panel holatini ko'rsatadi.",
            parse_mode="HTML",
        )
        return
    oid = int(parts[1])
    local = await db.get_order(oid)
    lines = [f"<b>🔎 {fancy('BUYURTMA TEKSHIRUVI')}</b>\n{DIVIDER}\n"]
    if local:
        qty_db = int(local.get("quantity") or 0)
        paid = int(local.get("uzs_paid") or 0)
        lines.append(
            f"<b>👤 Egasi</b> <code>{local['user_id']}</code>\n"
            f"<b>📦 Xizmat</b> {esc(str(local.get('service_name') or '—')[:40])}\n"
            f"<b>🔢 Miqdor</b> {qty_db} ta\n"
            f"<b>💳 To'lov</b> {fmt_price(paid)}\n"
            f"<b>🗄 DB holati</b> {_status_label(local.get('status'))}"
        )
    else:
        qty_db, paid = 0, 0
        lines.append("<i>Bu buyurtma bizning bazada yo'q.</i>")
    try:
        st = await jap_api.get_order_status(oid)
        if not isinstance(st, dict) or not st:
            lines.append("\n<b>⚠️ Panel bo'sh javob qaytardi.</b>")
        elif st.get("error"):
            lines.append(f"\n<b>❌ Panel xatosi</b> <code>{esc(st['error'])}</code>")
        else:
            # Panel turli panellarda statusni turli nom bilan beradi.
            live = ""
            for k in ("status", "order_status", "status_name"):
                if st.get(k):
                    live = str(st[k]).strip().lower()
                    break
            # Miqdor: panel bermasa — DB'dan olamiz (avval `—` chiqardi).
            try:
                qty = int(st.get("quantity") or qty_db or 0)
            except (TypeError, ValueError):
                qty = qty_db
            try:
                remains = int(st.get("remains"))
            except (TypeError, ValueError):
                remains = None
            try:
                started_cnt = int(st.get("start_count"))
            except (TypeError, ValueError):
                started_cnt = None

            lines.append(f"\n<b>🌐 Panel holati</b> {_status_label(live)}")
            # ENG MUHIM RAQAM: qancha yetkazildi.
            if remains is not None and qty:
                done = max(0, qty - remains)
                pct = (done * 100.0 / qty) if qty else 0.0
                lines.append(
                    f"<b>✅ Yetkazildi</b> {done} / {qty} ta "
                    f"({pct:.1f}%)\n"
                    f"<b>📊 Qolgan</b> {remains} ta"
                )
                if done == 0:
                    lines.append(
                        "<i>⚠️ Panel hali BITTA ham yetkazmagan — "
                        "buyurtma navbatda turibdi.</i>"
                    )
            else:
                lines.append(f"<b>📊 Qolgan</b> {st.get('remains', '—')} ta")
            if started_cnt is not None:
                lines.append(
                    f"<b>▶️ Boshlashdagi obunachi</b> {started_cnt} "
                    "<i>(buyurtmadan oldingi son)</i>"
                )
            # Qancha vaqt o'tgani — "2 soat bo'ldi" degan shikoyatga javob.
            if local and local.get("created_at"):
                mins = max(0, int((time.time() - int(local["created_at"])) / 60))
                h, m = divmod(mins, 60)
                elapsed = (f"{h} soat {m} daqiqa" if h else f"{m} daqiqa")
                lines.append(f"<b>⏱ O'tgan vaqt</b> {elapsed}")
            charge = st.get("charge")
            if charge is not None:
                lines.append(f"<b>💰 Panel tannarxi</b> {charge}")
                try:
                    cost = float(charge)
                    if paid and cost > 0:
                        lines.append(
                            f"<b>📈 Sof foyda</b> {fmt_price(int(paid - cost))}"
                        )
                except (TypeError, ValueError):
                    pass
            # Panel "in progress" bo'lsa, DB'ni ham yangilaymiz —
            # mijoz "Buyurtmalarim"da haqiqiy holatni ko'rsin.
            if live and local and live != str(local.get("status")):
                await db.update_order_status(oid, live)
                lines.append(
                    f"\n<i>DB holati «{_status_label(live)}» ga yangilandi.</i>"
                )
    except Exception as e:
        lines.append(f"\n<b>❌ Panelga ulanib bo'lmadi</b>\n<code>{esc(e)}</code>")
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
        "<b>🛠 @smmexo_bot · ADMIN PANEL</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>👥 Foydalanuvchilar</b> {st['users']}\n"
        f"<b>📦 Jami buyurtmalar</b> {st['orders']}\n"
        f"<b>✅ Tasdiqlangan to'lovlar</b> {fmt_uzs(st['uzs_topups'])} so'm\n"
        f"<b>💸 Buyurtmalar summasi</b> {fmt_uzs(st['uzs_spent'])} so'm\n"
        f"<b>🏦 Panel balansi</b> {jap_bal}\n"
        f"<b>🛠 Texnik pauza</b> {'🔴 YOQILGAN' if maint_active() else '🟢 o‘chiq'}\n\n"
        f"{DIVIDER_SM}\n"
        "<b>Buyruqlar</b>\n"
        "/maint — texnik pauza (on/off)\n"
        "/order ID — buyurtma holatini panelda tekshirish\n"
        "/rassilka — barchaga xabar\n"
        "/users — foydalanuvchilar va kirimlar\n"
        "/addbal ID SUMMA — balans o'zgartirish\n"
        "/sync — xizmatlarni yangilash\n"
        "/autosync — avtosinxronlash holati\n"
        "/diag — API diagnostika",
        parse_mode="HTML",
    )


@dp.message(Command("maint"))
async def cmd_maint(message: types.Message):
    """Texnik pauzani deploy qilmasdan yoqish/o'chirish (faqat admin).

    /maint          — holat
    /maint on       — yoqish
    /maint off      — o'chirish
    """
    global _MAINT_OVERRIDE
    if message.from_user.id not in config.ADMIN_IDS:
        return
    arg = ""
    try:
        arg = (message.text or "").split(maxsplit=1)[1].strip().lower()
    except IndexError:
        arg = ""
    if arg in ("on", "1", "yes", "yoq"):
        _MAINT_OVERRIDE = True
    elif arg in ("off", "0", "no", "och"):
        _MAINT_OVERRIDE = False
    elif arg in ("reset", "auto", "default"):
        _MAINT_OVERRIDE = None

    active = maint_active()
    src = (
        "admin buyrug'i"
        if _MAINT_OVERRIDE is not None
        else f"env (MAINTENANCE_MODE={int(config.MAINTENANCE_MODE)})"
    )
    await message.answer(
        f"<b>🛠 {fancy('TEXNIK PAUZA')}</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>Holat</b> {'🔴 YOQILGAN' if active else '🟢 O‘CHIRILGAN'}\n"
        f"<b>Manba</b> {esc(src)}\n\n"
        f"{DIVIDER_SM}\n"
        "<b>Buyruqlar</b>\n"
        "<code>/maint on</code> — to'xtatish\n"
        "<code>/maint off</code> — davom ettirish\n"
        "<code>/maint reset</code> — env qiymatiga qaytish\n\n"
        f"{DIVIDER_SM}\n"
        "<i>Pauza paytida faqat yangi buyurtmalar to'siladi.\n"
        "Balans, profil va eski buyurtmalar ishlaydi.</i>",
        parse_mode="HTML",
    )


@dp.message(Command("sync"))
async def cmd_sync(message: types.Message, state: FSMContext):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    await state.clear()
    status_msg = await message.answer("Panel API'dan barcha xizmatlar yuklanmoqda...")
    try:
        services = await reload_services()
    except Exception as e:
        logger.exception(f"sync error: {e}")
        await status_msg.edit_text(
            "<b>❌ Xizmatlarni yuklab bo'lmadi.</b>\n\n"
            f"<code>{esc(e)}</code>\n\n"
            "JAP_API_URL va JAP_API_KEY ni tekshiring.",
            parse_mode="HTML",
        )
        return
    if not services:
        await status_msg.edit_text(
            "API <b>0 ta</b> xizmat qaytardi.\n"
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
        f"<b>✅ Katalog yangilandi</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>📦 Xizmatlar</b> {len(services)} ta\n"
        f"<b>🌐 Platformalar</b> {len(_PLATFORMS)} ta\n"
        f"<b>🗂 Bo'limlar</b> {group_count} ta\n\n"
        f"{cat_line}\n\n"
        f"{DIVIDER_SM}\n"
        f"Avtomatik sinxronlash: har {config.SYNC_INTERVAL_MINUTES:g} daqiqada\n"
        "Kesh <code>services_cache.json</code> ga saqlandi.",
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
        f"<b>🔄 {fancy('AVTOMATIK SINXRONLASH')}</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>⏲ Interval</b> har {config.SYNC_INTERVAL_MINUTES:g} daqiqada\n"
        f"<b>📦 Keshdagi xizmatlar</b> {len(_SERVICES_CACHE)} ta\n"
        f"<b>🕒 Oxirgi yangilanish</b> {last}\n\n"
        f"{DIVIDER_SM}\n"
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
        f"<b>🔍 {fancy('API DIAGNOSTIKA')}</b>\n",
        f"<b>🌐 Manzil</b> <code>{host}</code>",
        f"<b>🔑 Kalit</b> {'bor' if config.JAP_API_KEY else 'yo`q'}",
        f"<b>PANEL_CURRENCY</b> {config.PANEL_CURRENCY}",
        f"<b>MARKUP_PERCENT</b> {config.MARKUP_PERCENT}",
        f"<b>USD_TO_UZS</b> {config.USD_TO_UZS}",
        f"<b>MAINTENANCE_MODE</b> {'🔴 YOQILGAN' if maint_active() else '🟢 o‘chiq'}",
        "<i>Boshqarish: /maint on | /maint off</i>\n",
    ]
    try:
        raw = await jap_api.get_raw_services()
        if isinstance(raw, dict):
            lines.append(f"<b>Javob turi</b> dict ({len(raw)} kalit)")
            keys = list(raw.keys())[:5]
            lines.append(f"<b>Kalitlar</b> <code>{keys}</code>")
            sample = next((v for v in raw.values() if isinstance(v, dict)), None)
        elif isinstance(raw, list):
            lines.append(f"<b>Javob turi</b> list ({len(raw)} element)")
            sample = raw[0] if raw else None
        else:
            lines.append(f"<b>Javob turi</b> {type(raw).__name__}")
            sample = None
        if isinstance(sample, dict):
            lines.append(f"<b>Namuna maydonlar</b> <code>{list(sample.keys())[:10]}</code>")
            r = sample.get("rate", sample.get("price"))
            lines.append(f"<b>Namuna rate</b> <code>{r}</code>")
            try:
                # Valyuta BUTUN katalog bo'yicha aniqlanadi (bitta xizmat
                # namunasidan emas) — aks holda arzon xizmat butun panelni
                # "dollar" deb ko'rsatib, narxni 12 800 ga shishirardi.
                items = raw if isinstance(raw, list) else [
                    v for v in raw.values() if isinstance(v, dict)
                ] if isinstance(raw, dict) else []
                norm = [
                    {"rate": (it.get("rate", it.get("price", 0)) if isinstance(it, dict) else 0)}
                    for it in items
                ]
                detected = detect_catalog_currency(norm) if norm else detect_panel_currency(float(r or 0))
                lines.append(f"<b>Aniqlangan valyuta</b> {detected} <i>(butun katalog bo'yicha)</i>")
                conv = calc_uzs_price(float(r or 0), 1000, currency=detected)
                lines.append(f"<b>1000 ta narxi</b> {fmt_uzs(conv)} so'm")
            except (TypeError, ValueError):
                lines.append("Namuna rate raqam emas — formatni tekshirish kerak")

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
        lines.append("\n<b>Panel kategoriyalari (xom)</b>")
        for c, n in top:
            lines.append(f"• <code>{c}</code> — {n} ta")
        if raw_cats:
            lines.append(f"\n<b>Guruhlashdan keyin</b> {len(_PLATFORMS)} platforma")
            lines.append(
                "· " + ", ".join(
                    f"{c} ({sum(len(v) for v in _BY_PLATFORM_GROUP.get(c, {}).values())})"
                    for c in _PLATFORMS[:10]
                )
            )
    except Exception as e:
        lines.append(f"\n<b>Xato</b> <code>{esc(e)}</code>")

    try:
        bal = await jap_api.get_balance()
        lines.append(
            f"\n<b>Panel balansi</b> {bal.get('balance', '?')} {bal.get('currency', '')}"
        )
    except Exception as e:
        lines.append(f"\n<b>Panel balansi olinmadi</b> <code>{esc(e)}</code>")

    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("users"))
async def cmd_users(message: types.Message):
    if message.from_user.id not in config.ADMIN_IDS:
        return
    users = await db.get_users_summary(limit=25)
    if not users:
        await message.answer("Foydalanuvchilar yo'q.")
        return
    lines = [f"<b>👥 {fancy('TOP 25 FOYDALANUVCHI')}</b>", DIVIDER, ""]
    for u in users:
        uname = f"@{u['username']}" if u.get("username") else u.get("full_name", "Noma'lum")
        lines.append(
            f"<code>{u['user_id']}</code> · {esc(uname)}\n"
            f"💳 Balans {fmt_uzs(u['uzs_balance'])} · 📥 Kirim {fmt_uzs(u['total_topup'])} so'm\n"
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
        await message.answer("ID va summa raqam bo'lishi kerak.")
        return
    if amount == 0:
        await message.answer("Summa 0 bo'lmasligi kerak.", parse_mode="HTML")
        return
    if amount > 0:
        await db.add_balance(uid, amount)
    else:
        # Ayirish: atomik, balans manfiyga tushmaydi
        if not await db.deduct_balance(uid, -amount):
            await message.answer(
                f"<code>{uid}</code> balansida yetarli mablag' yo'q "
                f"(joriy: {fmt_uzs(await db.get_balance(uid))} so'm).",
                parse_mode="HTML",
            )
            return
    new_bal = await db.get_balance(uid)
    sign = "+" if amount > 0 else ""
    await message.answer(
        f"<code>{uid}</code> balansi <b>{sign}{fmt_uzs(abs(amount))} so'm</b> o'zgardi.\n"
        f"<b>Yangi balans</b> {fmt_uzs(new_bal)} so'm",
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
        "<b>Rassilka</b>\n\n"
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
    status_msg = await message.answer(f"Yuborilmoqda... (jami: {len(user_ids)} ta)")
    for uid in user_ids:
        try:
            await message.copy_to(uid)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(
        f"<b>📢 {fancy('RASSILKA YAKUNLANDI')}</b>\n"
        f"{DIVIDER}\n\n"
        f"<b>✅ Yetib bordi</b> {sent} ta\n"
        f"<b>⚠️ Bloklagan / xato</b> {failed} ta",
        parse_mode="HTML",
    )


def _panel_status(st: dict) -> str:
    """Panel javobidan statusni o'qiydi — turli panellar turli maydon beradi.

    Ba'zi panellar `status`, ba'zilari `order_status` / `status_name`
    qaytaradi. Avval faqat `status` o'qilardi — boshqa nom bilan kelgan
    panelda kuzatuvchi holatni umuman ko'rmasdi.
    """
    if not isinstance(st, dict):
        return ""
    for k in ("status", "order_status", "status_name"):
        v = st.get(k)
        if v is not None and str(v).strip():
            return str(v).strip().lower()
    return ""


async def _watch_order_completion(
    jap_order_id: int,
    user_id: int,
    service_name: str,
    qty: int,
    uzs_paid: int = 0,
    sleep_sec: int = 60,
):
    """Buyurtma JAP da tugaguncha kuzatib boradi.

    Xulq:
      - `completed`          -> mijozga "bajarildi" xabari
      - `canceled/refunded`  -> pul AYNAN BIR MARTA qaytariladi
      - `partial`            -> qisman bajarildi deb xabar beriladi
      - 6 soat ichida tugamasa -> mijozga "kuzatishda davom etamiz"
        xabari yuboriladi (avval jim chiqib ketardi).
    Xatolar JIM yutilmaydi: logga yoziladi, ketma-ket 5 ta xatodan keyin
    mijozga "holatni tekshira olmadik" xabari yuboriladi.
    """
    fail_streak = 0
    started_notified = False
    for _ in range(360):  # max 6 soat (har 60 soniyada)
        await asyncio.sleep(sleep_sec)
        try:
            st = await jap_api.get_order_status(jap_order_id)
            status = _panel_status(st)
            fail_streak = 0
            if status in ("completed", "complete", "done"):
                await db.update_order_status(jap_order_id, "completed")
                await bot.send_message(
                    user_id,
                    f"<b>✅ {fancy('XIZMAT BAJARILDI')}</b>\n"
                    f"{DIVIDER}\n\n"
                    f"<b>🆔 Buyurtma</b> <code>#{jap_order_id}</code>\n"
                    f"<b>📦 Xizmat</b>\n{esc(service_name)}\n"
                    f"<b>🔢 Miqdor</b> {qty} ta\n\n"
                    f"{DIVIDER_SM}\n"
                    "<i>Natija yoqdimi? Yana buyurtma berib,\n"
                    "sahifangizni yanada o'stiring.</i>",
                    reply_markup=main_kb(),
                    parse_mode="HTML",
                )
                return
            if status == "partial":
                # Panel qisman bajarilganini aytdi — mijoz buni bilishi shart.
                await db.update_order_status(jap_order_id, "partial")
                await bot.send_message(
                    user_id,
                    f"<b>⚠️ {fancy('QISMAN BAJARILDI')}</b>\n"
                    f"{DIVIDER}\n\n"
                    f"<b>🆔 Buyurtma</b> <code>#{jap_order_id}</code>\n"
                    f"<b>📦 Xizmat</b>\n{esc(service_name)}\n"
                    f"<b>🔢 Miqdor</b> {qty} ta\n\n"
                    f"{DIVIDER_SM}\n"
                    "<i>Buyurtma qisman bajarildi —\n"
                    "qolgan qismi uchun adminga murojaat qiling.</i>",
                    reply_markup=main_kb(),
                    parse_mode="HTML",
                )
                return
            if status in ("canceled", "cancelled", "refunded"):
                # Atomik va bir martalik qaytarish: ikki marta pul tushmaydi
                refunded = await db.refund_order_once(jap_order_id, user_id, uzs_paid)
                if not refunded:
                    # allaqachon yopilgan/qaytarilgan — xabar yubormaymiz
                    return
                if uzs_paid > 0:
                    refund_line = f"<b>{fmt_uzs(uzs_paid)} so'm</b>\nbalansingizga qaytarildi."
                else:
                    refund_line = "<i>Bu bepul buyurtma edi —\npul yechilmagan.</i>"
                await bot.send_message(
                    user_id,
                    f"<b>↩️ {fancy('BUYURTMA BEKOR QILINDI')}</b>\n"
                    f"{DIVIDER}\n\n"
                    f"<b>🆔 Buyurtma</b> <code>#{jap_order_id}</code>\n"
                    f"<b>📦 Xizmat</b>\n{esc(service_name)}\n\n"
                    f"{DIVIDER_SM}\n"
                    f"{refund_line}",
                    reply_markup=main_kb(),
                    parse_mode="HTML",
                )
                return
            # "pending" / "in progress" / "processing" — davom etamiz
            # MUHIM: mijoz "hali urilmadida" deb so'raydi. Panel yetkazishni
            # boshlaganda BIR MARTA xabar beramiz — mijoz kutish o'rniga
            # aniq raqamni ko'radi.
            if not started_notified and status in (
                "in progress", "inprogress", "processing", "active"
            ):
                try:
                    q_panel = int(st.get("quantity") or qty or 0)
                    rem = int(st.get("remains"))
                    done = max(0, q_panel - rem) if q_panel else 0
                except (TypeError, ValueError):
                    done, q_panel = 0, qty
                if done > 0:
                    started_notified = True
                    try:
                        await bot.send_message(
                            user_id,
                            f"<b>🚀 {fancy('BUYURTMA BOSHLANDI')}</b>\n"
                            f"{DIVIDER}\n\n"
                            f"<b>🆔 Buyurtma</b> <code>#{jap_order_id}</code>\n"
                            f"<b>📦 Xizmat</b>\n{esc(service_name)}\n"
                            f"<b>✅ Yetkazildi</b> {done} / {q_panel} ta\n\n"
                            f"{DIVIDER_SM}\n"
                            "<i>Jarayon davom etmoqda — tugagach\n"
                            "yana xabar beramiz.</i>",
                            parse_mode="HTML",
                        )
                    except Exception as e:
                        logger.debug(f"#{jap_order_id} boshlanish xabari yuborilmadi: {e}")
            logger.debug(
                f"#{jap_order_id} holat: {status or 'noma`lum'} (kuzatishda)"
            )
        except Exception as e:
            fail_streak += 1
            # Xato JIM yutilmaydi: logga yozamiz. Ketma-ket ko'p xato bo'lsa
            # (panel uzoq vaqt javob bermasa) — mijozga xabar beramiz.
            logger.warning(
                f"#{jap_order_id} holat so'rovida xato "
                f"({fail_streak}-marta): {type(e).__name__}: {e}"
            )
            if fail_streak == 5:
                try:
                    await bot.send_message(
                        user_id,
                        f"<b>⚠️ {fancy('HOLAT TEKSHIRILMADI')}</b>\n"
                        f"{DIVIDER}\n\n"
                        f"<b>🆔 Buyurtma</b> <code>#{jap_order_id}</code>\n\n"
                        "Panel bilan aloqa uzildi — buyurtma holatini\n"
                        "«Buyurtmalarim» orqali keyinroq tekshiring.\n\n"
                        "<i>Pul yechilgan bo'lsa ham qaytariladi.</i>",
                        reply_markup=main_kb(),
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
    # 6 soat o'tdi, panel hali tugatmadi — JIM chiqmaymiz.
    logger.warning(f"#{jap_order_id} 6 soat ichida tugamadi — kuzatuv yakunlandi")
    try:
        await bot.send_message(
            user_id,
            f"<b>⏳ {fancy('HALI BAJARILMOQDA')}</b>\n"
            f"{DIVIDER}\n\n"
            f"<b>🆔 Buyurtma</b> <code>#{jap_order_id}</code>\n"
            f"<b>📦 Xizmat</b>\n{esc(service_name)}\n"
            f"<b>🔢 Miqdor</b> {qty} ta\n\n"
            f"{DIVIDER_SM}\n"
            "<i>Buyurtma hali yakunlanmadi. Holatni\n"
            "«Buyurtmalarim» da tekshirib turing.\n"
            "Muammo bo'lsa — Refill yoki adminga murojaat.</i>",
            reply_markup=main_kb(),
            parse_mode="HTML",
        )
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
        raise ValueError(
            "BOT_TOKEN topilmadi! Render → Environment → BOT_TOKEN ni kiriting."
        )

    # --- Ishga tushishdagi muhim tekshiruvlar ---
    # Jimgina ishlamay qolishning oldini olamiz: muammo bo'lsa logga aniq yozamiz.
    if not config.ADMIN_IDS:
        logger.error(
            "ADMIN_IDS bo'sh! Hech kim to'lov chekini tasdiqlay olmaydi — "
            "foydalanuvchilar balans to'ldira olmaydi. Render'da ADMIN_IDS kiriting."
        )
    if not config.JAP_API_KEY or not config.JAP_API_URL:
        logger.error(
            "JAP_API_URL yoki JAP_API_KEY yo'q! Katalog yuklanmaydi. "
            "Render Environment'ga qo'shing."
        )
    if not config.DATABASE_URL:
        logger.warning(
            "DATABASE_URL bo'sh — SQLite ishlatiladi. Render'da doimiy disk bo'lmasa "
            "har deploy'da foydalanuvchilar, balanslar va buyurtmalar YO'QOLADI. "
            "Postgres ulash tavsiya etiladi."
        )
    await start_web_server()
    await db.init_db()
    global _STYLE_OK
    try:
        me = await bot.get_me()
        logger.info(f"Bot API: @{me.username}")
    except Exception as e:
        logger.warning(f"get_me xato: {e}")

    # Postgres ishlamay SQLite'ga tushib qolgan bo'lsa — admin darhol bilsin.
    # Aks holda bot ishlayotgandek tuyuladi, lekin ma'lumot saqlanmaydi.
    if config.DATABASE_URL and not db.USE_PG:
        logger.critical(
            "DIQQAT: Postgres ishlamadi, bot SQLite'da (VAQTINCHALIK) ishlayapti. "
            "Ma'lumotlar deploy/restart'da yo'qoladi!"
        )
        for _admin in list(config.ADMIN_IDS)[:3]:
            try:
                await bot.send_message(
                    int(_admin),
                    "<b>⚠️ DIQQAT: BAZA ULANMADI</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n\n"
                    "Postgres javob bermadi — bot <b>vaqtinchalik SQLite</b>da "
                    "ishlayapti.\n\n"
                    "<b>Natija:</b> yangi balanslar va buyurtmalar "
                    "<b>saqlanmaydi</b> (restart'da yo'qoladi).\n\n"
                    "<b>Nima qilish kerak:</b> Render → Databases holatini "
                    "tekshiring, keyin <b>Manual Deploy</b> qiling.",
                    parse_mode="HTML",
                )
            except Exception:
                pass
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
