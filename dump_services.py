"""Panel API'dan BARCHA xizmatlarni yuklab, to'liq ro'yxatni faylga saqlaydi.

Ishlatish (PowerShell / CMD):
    py -3 dump_services.py <API_KALIT>

Natija:
    services_dump.json  — barcha xizmatlar (keyingi tahlil uchun)
    Konsolga          — platforma va bo'limlar bo'yicha qisqa hisobot

Diqqat: API kalitni hech kimga yubormang. Skript uni faqat panelga uzatadi.
"""

import json
import re
import sys
import urllib.parse
import urllib.request

API_URL = "https://smmsb.uz/shox_smmbot/api/v2"

PLATFORM_PATTERNS = [
    ("Instagram", r"instagram|insta\b|инстаграм"),
    ("Telegram", r"telegram|\btg\b|telega|телеграм"),
    ("YouTube", r"youtube|you\s*tube|\byt\b|ютуб"),
    ("TikTok", r"tik\s*tok|douyin|тикток"),
    ("Facebook", r"facebook|\bfb\b|фейсбук"),
    ("Twitter / X", r"twitter|\bx\.com\b|твиттер"),
    ("WhatsApp", r"whats\s*app|ватсап"),
    ("VK", r"vkontakte|vk\.com|вконтакте|\bvk\b"),
    ("Odnoklassniki", r"odnoklassniki|ok\.ru|одноклассники"),
    ("Spotify", r"spotify|спотифай"),
    ("SoundCloud", r"soundcloud|саундклауд"),
    ("Discord", r"discord|дискорд"),
    ("Twitch", r"twitch|твич"),
    ("Snapchat", r"snapchat|снапчат"),
    ("Likee", r"likee|лайки"),
    ("Threads", r"threads\b|тредс"),
    ("LinkedIn", r"linkedin|линкедин"),
    ("Pinterest", r"pinterest|пинтерест"),
    ("Reddit", r"reddit|реддит"),
    ("Clubhouse", r"clubhouse|клубхаус"),
    ("Vimeo", r"vimeo|вимео"),
    ("Rutube", r"rutube|рутуб"),
    ("Yandex", r"yandex|яндекс"),
    ("Google", r"google|гугл"),
    ("Bigo", r"bigo|биго"),
    ("Tango", r"tango|танго"),
    ("Kwai", r"kwai|квай"),
    ("Patreon", r"patreon|патреон"),
    ("Boosty", r"boosty|бусти"),
]

GROUP_PATTERNS = [
    ("Obunachilar", r"follow|subscriber|subscrib|member|obunachi|участник|подписчик"),
    ("Layklar", r"\blike|layk|лайк"),
    ("Ko'rishlar", r"\bview|prosmotr|просмотр|ko'rish"),
    ("Reaksiyalar", r"reaction|reaksiya|реакци"),
    ("Kommentariya", r"comment|komment|коммент"),
    ("Share / Repost", r"share|repost|поделит|репост"),
    ("Premium", r"premium|премиум"),
    ("Boost / Start", r"boost|start|буст|старт"),
    ("Jonli efir", r"\blive\b|jonli|эфир"),
]


def detect(patterns, text):
    text = text or ""
    for name, pat in patterns:
        if re.search(pat, text, re.I):
            return name
    return None


def post(payload):
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(
        API_URL, data=data,
        headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main():
    if len(sys.argv) < 2:
        print("Ishlatish: py -3 dump_services.py <API_KALIT>")
        return 1
    key = sys.argv[1].strip()

    raw = post({"key": key, "action": "services"})
    if isinstance(raw, dict) and raw.get("error"):
        print(f"PANEL XATOSI: {raw['error']}")
        return 1

    items = raw if isinstance(raw, list) else [
        v for v in raw.values() if isinstance(v, dict)
    ] if isinstance(raw, dict) else []

    services = []
    for it in items:
        if not isinstance(it, dict):
            continue
        services.append({
            "service": it.get("service") or it.get("id"),
            "name": it.get("name") or it.get("title") or "",
            "category": it.get("category") or "",
            "rate": it.get("rate") or it.get("price"),
            "min": it.get("min"),
            "max": it.get("max"),
            "type": it.get("type"),
        })

    with open("services_dump.json", "w", encoding="utf-8") as f:
        json.dump(services, f, ensure_ascii=False, indent=1)

    print(f"\n===== JAMI: {len(services)} ta xizmat =====")
    print("services_dump.json ga saqlandi\n")

    # Panel qaytargan xom kategoriyalar
    raw_cats = {}
    for s in services:
        c = s["category"] or "(bo'sh)"
        raw_cats[c] = raw_cats.get(c, 0) + 1
    print("--- PANEL XOM KATEGORIYALARI ---")
    for c, n in sorted(raw_cats.items(), key=lambda x: -x[1]):
        print(f"  {n:>4} ta  {c}")
    print(f"  JAMI {len(raw_cats)} ta kategoriya\n")

    # Bizning aniqlash bilan
    tree = {}
    for s in services:
        plat = detect(PLATFORM_PATTERNS, s["category"]) or detect(PLATFORM_PATTERNS, s["name"]) or "Boshqa"
        grp = detect(GROUP_PATTERNS, s["name"]) or "Boshqa"
        tree.setdefault(plat, {}).setdefault(grp, []).append(s)

    print("--- PLATFORMA / BO'LIM BO'YICHA ---")
    for plat in sorted(tree, key=lambda p: -sum(len(v) for v in tree[p].values())):
        total = sum(len(v) for v in tree[plat].values())
        print(f"\n{plat}: {total} ta")
        for grp, arr in sorted(tree[plat].items(), key=lambda kv: -len(kv[1])):
            print(f"    {grp}: {len(arr)} ta")

    print("\n--- 'Boshqa' ga tushgan xizmatlar (birinchi 60) ---")
    others = tree.get("Boshqa", {})
    flat = [s for arr in others.values() for s in arr]
    for s in flat[:60]:
        print(f"  #{s['service']} | cat={s['category'][:20]!r} | {s['name'][:60]}")
    if len(flat) > 60:
        print(f"  ... yana {len(flat) - 60} ta")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"XATO: {e}")
        sys.exit(1)
