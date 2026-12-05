import json
import os

import aiohttp
import config

CACHE_PATH = os.path.join(os.path.dirname(__file__), "services_cache.json")


def _save_cache(services: list[dict]) -> None:
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(services, f, ensure_ascii=False)
    except Exception:
        pass


def _load_cache() -> list[dict]:
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


async def _post(payload: dict) -> dict | list:
    if not config.JAP_API_URL:
        raise RuntimeError("JAP_API_URL topilmadi! .env faylini tekshiring.")
    if not config.JAP_API_KEY:
        raise RuntimeError("JAP_API_KEY topilmadi! .env faylini tekshiring.")
    data = {"key": config.JAP_API_KEY, **payload}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        async with session.post(config.JAP_API_URL, data=data) as resp:
            resp.raise_for_status()
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "json" in ctype:
                return await resp.json(content_type=None)
            text = await resp.text()
            # Ba'zi panellar JSON javobni text/html bilan qaytaradi
            try:
                return json.loads(text)
            except Exception:
                raise RuntimeError(f"API JSON qaytarmadi (HTTP {resp.status}): {text[:200]}")


def _normalize_services(res) -> list[dict]:
    """Turli SMM panellar javobini yagona ko'rinishga keltiradi.

    Kutilgan maydonlar: service, name, category, rate, min, max.
    JAP odatda: {"1": {...}} yoki [...]. Ba'zilari {"services": [...]}.
    """
    items: list[dict] = []
    if isinstance(res, dict):
        if isinstance(res.get("services"), list):
            items = res["services"]
        elif isinstance(res.get("data"), list):
            items = res["data"]
        else:
            # {"1": {...}, "2": {...}} ko'rinishi: kalitni service ID sifatida ishlatamiz
            for key, val in res.items():
                if isinstance(val, dict):
                    val.setdefault("service", key)
                    items.append(val)
    elif isinstance(res, list):
        items = res

    out: list[dict] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        sid = raw.get("service", raw.get("service_id", raw.get("id")))
        try:
            sid = int(sid)
        except (TypeError, ValueError):
            continue
        if not sid:
            continue
        # rate ba'zan string, ba'zan list/dict bo'ladi
        rate = raw.get("rate", raw.get("price", 0))
        if isinstance(rate, dict):
            rate = rate.get("rate", rate.get("price", 0))

        def _to_int(val, default):
            try:
                return int(float(val))
            except (TypeError, ValueError):
                return default

        out.append(
            {
                "service": sid,
                "name": raw.get("name") or raw.get("title") or f"Xizmat {sid}",
                "category": raw.get("category") or raw.get("category_name") or "Boshqa xizmatlar",
                "rate": rate,
                "min": _to_int(raw.get("min"), 10),
                "max": _to_int(raw.get("max"), 100000),
                "refill": raw.get("refill", False),
            }
        )
    return out


async def get_balance() -> dict:
    res = await _post({"action": "balance"})
    return res if isinstance(res, dict) else {}


async def get_raw_services() -> dict | list:
    """API'dan xom javob — formatni tekshirish (diagnostika) uchun."""
    return await _post({"action": "services"})


async def get_services(strict: bool = False) -> list[dict]:
    """Xizmatlar ro'yxati.

    strict=False: API xato bersa, oxirgi saqlangan keshlan faylni qaytaradi.
    strict=True : xato bo'lsa yuqoriga uzatadi (fon yangilash uchun — 
                  eski ma'lumotni "yangi" deb hisoblamaslik kerak).
    """
    try:
        res = await _post({"action": "services"})
        if isinstance(res, dict) and res.get("error"):
            raise RuntimeError(f"Panel API xatosi: {res['error']}")
        services = _normalize_services(res)
        if not services:
            raise RuntimeError("Panel bo'sh ro'yxat qaytardi")
        _save_cache(services)
        return services
    except Exception:
        if strict:
            raise
        # API javob bermasa, oxirgi muvaffaqiyatli yuklangan katalogni ishlatamiz
        cached = _load_cache()
        if cached:
            return cached
        raise


async def add_order(service_id: int, link: str, quantity: int) -> dict:
    res = await _post({
        "action": "add",
        "service": service_id,
        "link": link,
        "quantity": quantity,
    })
    # Ba'zi panellar HTTP 200 bilan {"error": "..."} qaytaradi
    if isinstance(res, dict) and res.get("error"):
        raise RuntimeError(f"Panel add_order xatosi: {res['error']}")
    return res


async def get_order_status(order_id: int) -> dict:
    res = await _post({
        "action": "status",
        "order": order_id,
    })
    return res if isinstance(res, dict) else {}


async def refill_order(order_id: int) -> dict:
    res = await _post({
        "action": "refill",
        "order": order_id,
    })
    return res if isinstance(res, dict) else {}
