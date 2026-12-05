"""Panel API'dan BARCHA xizmatlarni bir yo'la yuklab, services_cache.json ga saqlaydi.

Ishlatish:
    python sync_services.py            # barcha xizmatlar
    python sync_services.py --list     # yuklab, ro'yxatni ko'rsatadi

Natija: services_cache.json — bot API ishlamasa ham shu katalogni ishlatadi.
"""

import asyncio
import sys
from collections import Counter

import jap_api


async def run(show_list: bool) -> int:
    services = await jap_api.get_services()
    if not services:
        print("Xizmatlar topilmadi. JAP_API_URL va JAP_API_KEY ni tekshiring.")
        return 1

    cats = Counter(str(s.get("category") or "Boshqa") for s in services)
    print(f"Jami xizmatlar: {len(services)} ta")
    print(f"Kategoriyalar: {len(cats)} ta")
    for cat, cnt in sorted(cats.items(), key=lambda x: x[0].lower()):
        print(f"  - {cat}: {cnt} ta")

    if show_list:
        print("\n--- Xizmatlar ---")
        for s in services:
            print(
                f"{s['service']:>8} | {s['category'][:24]:<24} | "
                f"{str(s['name'])[:50]:<50} | rate={s['rate']} | "
                f"{s['min']}-{s['max']}"
            )

    print(f"\nSaqlandi: {jap_api.CACHE_PATH}")
    return 0


if __name__ == "__main__":
    try:
        code = asyncio.run(run("--list" in sys.argv))
    except Exception as e:
        print(f"XATO: {e}")
        code = 1
    sys.exit(code)
