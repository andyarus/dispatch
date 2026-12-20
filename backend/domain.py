"""Deterministic direct-delivery simulator. All business time is Moscow time."""
from datetime import datetime, timedelta, timezone
from random import Random

MSK = timezone(timedelta(hours=3))
NOW = datetime(2026, 12, 20, 12, tzinfo=MSK)
STAGES = ("created", "sorting", "transit", "pickup", "courier", "failed", "delivered")
CITIES = ("Москва", "Санкт-Петербург", "Екатеринбург", "Казань", "Новосибирск",
          "Уфа", "Пермь", "Самара", "Омск", "Иркутск", "Тюмень", "Челябинск",
          "Красноярск", "Воронеж", "Нижний Новгород", "Краснодар")
PRIORITY = {"stuck": "high", "overdue": "high", "mismatch": "high", "storage": "low",
            "failed": "medium", "address": "medium", "missing": "medium", "damage": "high"}
ADVICE = {
    "stuck": {
        "reason": "После приёмки на сортировке прошло не менее 24 часов. Следующей отметки нет.",
        "action": "Запросите у смены сортировочного центра скан выхода и номер рейса.",
        "draft": "Здравствуйте! Последняя отметка по отправлению — сортировка. Время отправки со склада пока не подтверждено.",
    },
    "overdue": {
        "reason": "Плановый срок доставки прошёл. Подтверждения вручения нет.",
        "action": "Уточните местоположение у диспетчера рейса. Согласуйте новый срок перед ответом.",
        "draft": "Здравствуйте! Плановый срок доставки прошёл. Приносим извинения за задержку. Новое время доставки пока не подтверждено.",
    },
    "mismatch": {
        "reason": "Город последнего сканирования на этапе выдачи отличается от города назначения.",
        "action": "Сверьте маршрут с накладной и запросите повторное сканирование штрихкода.",
        "draft": "Здравствуйте! В данных о пункте получения есть расхождение. Пожалуйста, дождитесь подтверждения места выдачи.",
    },
    "storage": {
        "reason": "До конца хранения в пункте выдачи осталось не более суток.",
        "action": "Сверьте часы работы пункта и напомните получателю о сроке хранения.",
        "draft": "Здравствуйте! Отправление ждёт вас в пункте выдачи. Срок хранения подходит к концу. Проверьте время работы пункта перед визитом.",
    },
    "failed": {
        "reason": "Курьер зарегистрировал неудачную попытку вручения.",
        "action": "Уточните причину у курьера и согласуйте удобное окно повторной доставки.",
        "draft": "Здравствуйте! Передать отправление при последней попытке не получилось. Подскажите, когда вам удобно принять доставку?",
    },
    "address": {
        "reason": "При обработке отправления отмечена ошибка адреса.",
        "action": "Сверьте адрес в защищённой карточке заказа и запросите уточнение через личный кабинет.",
        "draft": "Здравствуйте! Для доставки нужно уточнить адрес. Пожалуйста, проверьте его в личном кабинете.",
    },
    "missing": {
        "reason": "После выхода в рейс прошло не менее 48 часов без нового сканирования.",
        "action": "Сверьте реестр погрузки и приёмки. Запросите последнее сканирование у перевозчика.",
        "draft": "Здравствуйте! Статус отправления давно не обновлялся. Местоположение требует уточнения у перевозчика.",
    },
    "damage": {
        "reason": "При сканировании зарегистрирована отметка о повреждении упаковки.",
        "action": "Запросите фотографии и акт осмотра. Проверьте целостность вложения до отправки.",
        "draft": "Здравствуйте! При обработке обнаружено повреждение упаковки. Состояние содержимого пока не подтверждено.",
    },
}


def advice(row: dict) -> dict:
    """Never mix raw input, route or operator notes into customer-facing text."""
    if row.get("state") == "closed":
        return {
            "reason": "Инцидент закрыт.",
            "action": "Проверьте результат в карточке перед ответом.",
            "draft": "Здравствуйте! Проверка по вашему обращению завершена.",
        }
    return ADVICE.get(row.get("kind"), {
        "reason": "Отклонений по правилам смены нет.",
        "action": "Сверьте последние отметки по отправлению.",
        "draft": "Здравствуйте! Информация по отправлению доступна в истории доставки.",
    }).copy()


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Требуется часовой пояс")
    return parsed.astimezone(MSK)


def detect(event: dict, dest: str, due: datetime, now: datetime = NOW) -> str | None:
    """One most actionable finding per shipment, in explicit order."""
    stage = event["status"]
    age = now - _time(event["at"])
    if stage == "delivered":
        return None
    if event.get("issue"):
        return event["issue"]
    if stage in ("pickup", "courier") and event["city"] != dest:
        return "mismatch"
    if stage == "failed":
        return "failed"
    if stage == "pickup" and now <= due <= now + timedelta(days=1):
        return "storage"
    if now > due:
        return "overdue"
    if stage == "sorting" and age >= timedelta(days=1):
        return "stuck"
    if stage == "transit" and age >= timedelta(days=2):
        return "missing"
    return None


def _clean(event: dict) -> dict:
    allowed = {"id", "status", "at", "city", "issue"}
    if not isinstance(event, dict) or set(event) - allowed:
        raise ValueError("Неизвестные поля события")
    for key in ("id", "city", "status", "at"):
        value = event.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 128:
            raise ValueError("Некорректное поле события")
    if event["status"] not in STAGES or event.get("issue") not in (None, "damage", "address"):
        raise ValueError("Неизвестный статус или причина")
    cleaned = {k: v for k, v in event.items() if v is not None}
    cleaned["at"] = _time(cleaned["at"]).isoformat()
    return cleaned


def feed(row: dict, event: dict) -> dict:
    """Add a scan without mutating the input. A delivery is final in this model."""
    event = _clean(event)
    history = [e.copy() for e in row["history"]]
    result = {**row, "history": history}
    for existing in history:
        if existing["id"] == event["id"]:
            if _clean(existing) != event:
                raise ValueError("Идентификатор события уже занят")
            return result

    if event["status"] == "delivered" and _time(event["at"]) < _time(row["created"]):
        raise ValueError("Вручение раньше создания отправления")
    history.append(event)
    history.sort(key=lambda e: (_time(e["at"]), STAGES.index(e["status"]), e["id"]))
    if row["status"] == "delivered" or (event["status"] != "delivered" and history[-1] != event):
        return result
    result.update(status=event["status"], at=event["at"])
    if event["status"] == "delivered":
        if row["state"] in ("open", "working"):
            result.update(state="closed", note="Вручение подтверждено. Закрыто автоматически.")
        return result

    kind = detect(event, row["dest"], _time(row["due"]), max(NOW, _time(event["at"])))
    if kind and (kind != row["kind"] or row["state"] == "closed"):
        result.update(kind=kind, priority=PRIORITY[kind], state="open", note="")
    elif kind is None and row["state"] in ("open", "working"):
        result.update(state="closed", note="Новая отметка без отклонений. Закрыто автоматически.")
    return result


def _scan(index: int, status: str, time: datetime, city: str, issue: str | None = None) -> dict:
    result = {"id": f"e{index}", "status": status, "at": time.isoformat(), "city": city}
    if issue:
        result["issue"] = issue
    return result


def generate() -> list[dict]:
    """Construct reproducible scan histories. Classify them using the live rules."""
    rng = Random(853933)
    ids = list(range(100000, 110000))
    ids.remove(104281)
    rng.shuffle(ids)
    rows = []
    # (status, minimum hours since scan, maximum hours since scan)
    problems = {
        "stuck": ("sorting", 24, 54), "overdue": ("transit", 12, 135),
        "mismatch": ("pickup", 1, 12), "storage": ("pickup", 48, 148),
        "failed": ("failed", 1, 18), "address": ("sorting", 1, 14),
        "missing": ("transit", 48, 154), "damage": ("sorting", 1, 14),
    }
    normal = [("created", 0, 3), ("sorting", 0, 18), ("transit", 0, 44),
              ("pickup", 0, 80), ("courier", 0, 7), ("delivered", 0, 164)]
    # Fixed class quotas make comparisons between releases reproducible.
    mix = {"stuck": 109, "overdue": 80, "mismatch": 26, "storage": 63,
           "failed": 54, "address": 30, "missing": 25, "damage": 13}
    samples = [kind for kind, count in mix.items() for _ in range(count)]
    sampler = Random(42)
    samples.pop(0)
    sampler.shuffle(samples)
    samples = ["stuck"] + samples + sampler.choices(samples, k=160)
    for i, number in enumerate([104281] + ids):
        origin, dest, other = rng.sample(CITIES, 3)
        if i == 0:
            origin, dest = "Москва", "Екатеринбург"
        target = samples[i] if i < len(samples) else None
        archived = 400 <= i < 560
        stage, lo, hi = problems[target] if target else rng.choices(normal, [6, 11, 23, 11, 8, 41])[0]
        age = timedelta(minutes=rng.randint(lo * 60, hi * 60))
        at = NOW - age
        # Most handovers occur during working hours. Night scans are possible.
        if stage == "delivered" and (at.hour < 7 or at.hour > 21):
            at -= timedelta(hours=(at.hour - rng.randint(8, 21)) % 24)
        due = NOW + timedelta(minutes=rng.randint(60, 72 * 60))
        if target == "overdue":
            due = at + timedelta(hours=rng.randint(1, 11))
        elif target == "storage":
            due = NOW + timedelta(minutes=rng.randint(15, 1440))
        elif stage == "pickup":
            due = at + timedelta(days=6)
        elif stage == "delivered":
            due = at + timedelta(hours=rng.randint(1, 15))
        elif stage == "courier":
            due = NOW + timedelta(minutes=rng.randint(30, 510))
        path = ["created", "sorting", "transit"]
        if stage in path:
            path = path[:path.index(stage) + 1]
        elif stage == "pickup":
            path.append("pickup")
        else:
            path.append("courier")
            if stage != "courier":
                path.append(stage)
        # Walk backward so the target scan has the exact simulated age.
        history = []
        cursor = at
        for position in range(len(path), 0, -1):
            status = path[position - 1]
            city = origin if status in ("created", "sorting", "transit") else dest
            if status == "pickup" and target == "mismatch":
                city = other
            issue = target if position == len(path) and target in ("address", "damage") else None
            history.append(_scan(position, status, cursor, city, issue))
            minutes = rng.randint(360, 2880) if status in ("pickup", "courier") else rng.randint(20, 240)
            cursor -= timedelta(minutes=minutes)
        history.reverse()
        kind = detect(history[-1], dest, due)
        state = ("working" if rng.random() < 0.28 and i else "open") if kind else None
        row = {
            "id": f"DP-{number}", "origin": origin, "dest": dest, "status": stage,
            "kind": kind, "priority": PRIORITY.get(kind), "state": state,
            "at": at.isoformat(), "due": due.isoformat(), "created": history[0]["at"],
            "weight": rng.randint(1, 270) / 10, "history": history, "note": "",
        }
        if archived:
            # Resolve only after the rule could have fired, not before its threshold.
            earliest = {
                "stuck": at + timedelta(hours=24),
                "missing": at + timedelta(hours=48),
                "overdue": due,
                "storage": due - timedelta(hours=24),
            }.get(kind, at)
            resolved = earliest + (NOW - earliest) / 2
            row = feed(row, _scan(len(history) + 1, "delivered", resolved, dest))
        rows.append(row)
    return rows
