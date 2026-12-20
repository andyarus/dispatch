"""An optional, read-only selector for reviewed replies. No model-generated text is shown."""

import json
import os
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

from . import domain

# Each alternative is scoped to one rule. Only these strings or the local
# rule's default action and draft can be returned to the operator.
ALTERNATIVES = {
    "stuck": (
        "Уточните у старшего смены, нет ли посылки на участке ручной обработки.",
        "Посылка задержалась на этапе сортировки. Приносим извинения. Новой отметки об отправке пока нет.",
    ),
    "overdue": (
        "Уточните у ответственного за последний этап, когда ожидается следующая передача.",
        "Срок доставки прошёл. Подтверждённой новой даты пока нет. Извините за задержку.",
    ),
    "mismatch": (
        "Сверьте город назначения в накладной с городом последнего сканирования.",
        "В истории есть расхождение по городу. Перед поездкой за посылкой уточните пункт выдачи.",
    ),
    "storage": (
        "Проверьте в пункте выдачи, можно ли продлить хранение, и уточните условия.",
        "Срок хранения подходит к концу. Если не успеваете забрать посылку, уточните возможность продления.",
    ),
    "failed": (
        "Уточните причину неудачного вручения у курьера до согласования следующей попытки.",
        "Вручить посылку не удалось. Уточните, пожалуйста, удобно ли вам принять её по прежнему адресу?",
    ),
    "address": (
        "Сверьте адрес в накладной с данными заказа через защищённый кабинет.",
        "Нужно уточнить адрес доставки. Проверьте его в личном кабинете заказа.",
    ),
    "missing": (
        "Запросите у последнего узла подтверждение передачи и проверьте приём на следующем узле.",
        "Давно нет новой отметки о движении посылки. По этим данным нельзя сделать вывод об утрате.",
    ),
    "damage": (
        "Проверьте, где зафиксировали повреждение упаковки. Запросите результаты осмотра содержимого.",
        "У посылки повреждена упаковка. До осмотра содержимого нельзя судить о состоянии товара.",
    ),
}
STATUSES = frozenset(domain.STAGES)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["standard", "alternative"]
    draft: Literal["standard", "alternative"]


def _choose(model: str, key: str, context: dict) -> Selection:
    response = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        timeout=httpx.Timeout(7.0, connect=2.0),
        follow_redirects=False,
        json={
            "model": model,
            "store": False,
            "max_completion_tokens": 512,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Выбери следующий шаг оператора (action) и ответ клиенту (draft). "
                        "Учитывай последние этапы по порядку, срочность и ход работы. "
                        "Если данных недостаточно, предпочти стандартный вариант."
                    ),
                },
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "selection", "strict": True, "schema": Selection.model_json_schema()},
            },
        },
    )
    response.raise_for_status()
    choice = response.json()["choices"][0]
    message = choice["message"]
    if choice["finish_reason"] != "stop" or not isinstance(message, dict) or message.get("refusal"):
        raise ValueError("Incomplete selection")
    return Selection.model_validate_json(message["content"])


def suggest(row: dict) -> dict:
    """Select from local options. Never send free text from the shipment."""
    local = {**domain.advice(row), "mode": "local"}
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("DISPATCH_AI_MODEL", "").strip()
    kind, state, priority = row.get("kind"), row.get("state"), row.get("priority")
    if (
        not key or not model or kind not in ALTERNATIVES
        or state not in ("open", "working") or priority not in ("high", "medium", "low")
        or row.get("status") not in STATUSES or row["status"] == "delivered"
    ):
        return local

    # The standard options in domain.ADVICE are static templates, independent
    # of the shipment. Do not use dynamic text from the row in this context.
    standard = domain.ADVICE[kind]
    action, draft = ALTERNATIVES[kind]
    context = {
        "kind": kind,
        "state": state,
        "priority": priority,
        "status": row["status"],
        "recent": [event["status"] for event in row.get("history", [])[-8:] if event.get("status") in STATUSES],
        "standard": {k: standard[k] for k in ("action", "draft")},
        "alternative": {"action": action, "draft": draft},
    }
    try:
        selection = _choose(model, key, context)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, RecursionError):
        return local
    return {
        "mode": "ai",
        "reason": local["reason"],
        "action": context[selection.action]["action"],
        "draft": context[selection.draft]["draft"],
    }
