"""Exercise the public demo build offline. Optionally capture the same flow as a screencast."""
from __future__ import annotations

import argparse
import csv
import json
import mimetypes
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
ORIGIN = "https://dispatch.invalid"
SHIPMENT = "DP-104281"
NOTE = "Склад подтвердил отгрузку. Пропущено сканирование на выходе."
WIDTH, HEIGHT, BAND, LENGTH = 1600, 824, 76, 90

# Only the caption strip and the pointer are added during encoding.
# Neither is drawn over a control by application code.
CAPTIONS = [
    (0, "Обзор смены", "Из 10 000 учебных отправлений оператору нужно проверить 400."),
    (6, "Инциденты", "Начнём с высокого приоритета. Разберём задержку на сортировке."),
    (12, "Маршрут", "Москва — Екатеринбург. После приёмки прошло больше двух суток без новых отметок."),
    (18, "В работе", "Берём инцидент в работу. Статус самого отправления остаётся прежним."),
    (23, "Помощник", "Локальные правила объясняют причину задержки и подсказывают, что проверить."),
    (30, "Черновик", "Оператор может поправить текст. Клиенту ничего не отправляется автоматически."),
    (36, "Решение", "В учебном сценарии склад подтвердил отгрузку. Запишем результат проверки."),
    (44, "Закрытие", "Закроем инцидент. В активной очереди останется на одну задачу меньше."),
    (49, "Поиск", "Найдём отправление по номеру и проверим, сохранилась ли запись."),
    (59, "Аналитика", "Сравним объём ручной проверки с просмотром всех отправлений в выборке."),
    (65, "Мониторинг", "В диагностике проверим, с каким набором данных работает оператор."),
    (70, "Симулятор", "Проверим, что произойдёт, если события придут повторно или с опозданием."),
    (74, "Вручение", "Зафиксируем вручение. Затем передадим ту же отметку повторно."),
    (78, "Дубликат", "Повтор не меняет результат. Теперь передадим более раннее событие."),
    (82, "Порядок событий", "Поздняя отметка не отменяет вручение. Посылка остаётся доставленной."),
    (86, "Итог смены", "Один инцидент закрыт. Оператору осталось проверить 399 отправлений."),
]


def files_only(route: Route) -> None:
    """A deterministic in-process fixture. No live requests or listening socket."""
    req = route.request
    url = urlsplit(req.url)
    path = (DIST / (unquote(url.path).lstrip("/") or "index.html")).resolve()
    if (req.method != "GET" or url.scheme != "https" or url.netloc != "dispatch.invalid"
            or not path.is_relative_to(DIST) or not path.is_file()):
        route.abort()
        return
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    route.fulfill(path=path, content_type=mime)


class Run:
    def __init__(self, page: Page, recording: bool, mobile: bool):
        self.page, self.recording, self.mobile = page, recording, mobile
        self.start = time.monotonic()
        self.points: list[tuple[float, int, int, bool]] = [(0.0, 1274, 98, False)]

    def el(self, name):
        # The wide table and narrow card list can carry the same test ID.
        return self.page.get_by_test_id(name).filter(visible=True).first

    def at(self, second: float) -> None:
        if self.recording:
            remaining = second - (time.monotonic() - self.start)
            if remaining > 0:
                self.page.wait_for_timeout(remaining * 1000)

    def fit(self):
        assert self.page.evaluate(
            "() => document.documentElement.scrollWidth <= window.innerWidth + 1"
        ), "Page is wider than the viewport"

    def click(self, name: str):
        if self.mobile and name.startswith("nav-"):
            self.el("menu").click()
        element = self.el(name)
        expect(element).to_be_visible()
        if not self.recording:
            element.click()
            return
        element.scroll_into_view_if_needed()
        target = element.bounding_box()
        assert target, name
        x = round(target["x"] + (target["width"] - 12 if name in ("draft", "note", "search") else min(105, target["width"] * 0.52)))
        y = round(target["y"] + target["height"] * 0.56)
        _, x0, y0, _ = self.points[-1]
        stamp = time.monotonic() - self.start
        self.points.append((stamp, x0, y0, False))
        for step in range(1, 22):
            t = step / 21
            f = t * t * (3 - 2 * t)
            px, py = round(x0 + f * (x - x0)), round(y0 + f * (y - y0))
            self.page.mouse.move(px, py)
            self.points.append((time.monotonic() - self.start, px, py, False))
            self.at(stamp + step * 0.028)
        self.points.append((time.monotonic() - self.start, x, y, True))
        self.page.mouse.click(x, y, delay=70)

    def walkthrough(self):
        el, click, at, page = self.el, self.click, self.at, self.page
        self.fit()
        if not self.recording:
            page.get_by_label("Интервал графика").select_option("168")
            expect(page.get_by_label("Интервал графика")).to_have_value("168")
        at(5.4)
        click("nav-issues")
        expect(el(f"row-{SHIPMENT}")).to_be_visible()
        self.fit()
        if not self.recording:
            page.get_by_label("Все статусы").select_option("active")
            page.get_by_label("Все причины").select_option("stuck")
            page.get_by_label("Все приоритеты").select_option("high")
            expect(el(f"row-{SHIPMENT}")).to_contain_text("Задержка на сортировке")
        at(11.3)
        click(f"row-{SHIPMENT}")
        expect(el("take")).to_be_enabled()
        self.fit()
        expect(page.locator("dialog time")).to_have_count(2)
        at(17.4)
        click("take")
        expect(el("take")).not_to_be_visible()
        at(22.5)
        click("tab-advice")
        expect(el("draft")).to_be_editable()
        expect(el("copy")).to_be_enabled()
        at(28.9)
        click("draft")
        page.keyboard.press("Control+End")
        page.keyboard.type(" Уточняем информацию у склада.", delay=65 if self.recording else 0)
        assert el("draft").input_value().endswith("Уточняем информацию у склада.")
        at(34.7)
        click("resolve")
        expect(el("note")).to_be_visible()
        expect(el("confirm")).to_be_disabled()
        at(36.1)
        click("note")
        if self.recording:
            page.keyboard.type(NOTE, delay=72)
        else:
            el("note").fill(NOTE)
        expect(el("note")).to_have_value(NOTE)
        expect(el("confirm")).to_be_enabled()
        at(43.7)
        click("confirm")
        expect(el("confirm")).not_to_be_visible()
        at(48.0)
        click("search")
        el("search").fill("")
        if self.recording:
            page.keyboard.type(SHIPMENT, delay=130)
        else:
            el("search").fill(SHIPMENT)
        el("search").press("Enter")
        expect(el(f"row-{SHIPMENT}")).to_be_visible()
        at(52.4)
        click(f"row-{SHIPMENT}")
        expect(page.get_by_text(NOTE, exact=False).first).to_be_visible()
        at(57.2)
        click("close-drawer")
        at(58.4)
        click("nav-analytics")
        expect(page.get_by_text("Ручная проверка", exact=True)).to_be_visible()
        if not self.recording:
            with page.expect_download() as pending:
                page.get_by_text("Выгрузить очередь", exact=True).click()
            with pending.value.path().open(encoding="utf-8-sig", newline="") as f:
                exported = list(csv.DictReader(f, delimiter=";"))
            assert len(exported) == 399 and all(r["Номер"] != SHIPMENT for r in exported)
        self.fit()
        at(64.3)
        click("nav-health")
        expect(page.get_by_text("Проверка данных", exact=True)).to_be_visible()
        expect(page.get_by_text("Снимок · 10 000 строк", exact=False)).to_be_visible()
        self.fit()
        at(68.0)
        click("nav-overview")
        expect(el("simulate")).to_be_visible()
        at(69.6)
        click("simulate")
        self.fit()
        for second in (73.3, 77.2, 81.1):
            at(second)
            click("replay")
            expect(page.get_by_role("dialog").get_by_text("Вручено", exact=True)).to_be_visible()
        expect(el("replay")).to_be_disabled()
        expect(page.get_by_role("dialog")).to_contain_text(
            "В журнале событий — 2. Повторов — 1. Запоздавших — 1.")
        at(85.4)
        click("close-replay")
        expect(el("simulate")).to_be_visible()
        expect(page.get_by_text("399", exact=True).filter(visible=True).first).to_be_visible()
        self.fit()
        at(LENGTH + 0.5)
        if not self.recording:
            # A fresh page in the same context must retain the local decision.
            page.reload()
            expect(page.get_by_text("399", exact=True).filter(visible=True).first).to_be_visible()
            page.get_by_role("button", name="Демо", exact=True).click()
            page.get_by_role("button", name="Сбросить мои изменения").click()
            page.get_by_role("dialog").get_by_role("button", name="Сбросить", exact=True).click()
            expect(page.get_by_text("400", exact=True).filter(visible=True).first).to_be_visible()


def exercise(browser: Browser, mobile=False, directory: Path | None = None):
    options = {}
    if directory:
        options.update(record_video_dir=directory,
                       record_video_size={"width": WIDTH, "height": HEIGHT})
    context = browser.new_context(
        viewport={"width": 390, "height": 844} if mobile else {"width": WIDTH, "height": HEIGHT},
        is_mobile=mobile, has_touch=mobile, reduced_motion="no-preference" if directory else "reduce",
        service_workers="block", locale="ru-RU", timezone_id="Europe/Moscow", **options)
    context.route("**/*", files_only)
    errors = []
    page = context.new_page()
    capture_start = time.monotonic()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("requestfailed", lambda request: errors.append(request.url))
    page.set_default_timeout(6500)
    try:
        page.goto(ORIGIN)
        expect(page.get_by_text("400", exact=True).filter(visible=True).first).to_be_visible()
        page.evaluate("document.fonts.ready")
        if directory:
            page.wait_for_timeout(650)  # Trim the application startup from the recording.
        run = Run(page, bool(directory), mobile)
        run.walkthrough()
        assert not errors, errors
        print("PASS", page.viewport_size, "case, resolution, lookup, analytics, replay", flush=True)
    except Exception:
        print(page.locator("body").inner_text()[-1700:])
        raise
    finally:
        context.close()
    if directory:
        return Path(page.video.path()), run.points, run.start - capture_start


def ass_time(seconds: float) -> str:
    minutes, units = divmod(round(seconds * 100), 6000)
    return f"0:{minutes:02d}:{units // 100:02d}.{units % 100:02d}"


def subtitles(path: Path, points):
    lines = [f"""[Script Info]
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT+BAND}
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Section,Inter,23,&H00FFB5AE,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,4,0,0,0,1
Style: Copy,Inter,32,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,4,0,0,0,1
Style: Pointer,Arial,14,&H00331B10,&H00FFFFFF,&H00FFFFFF,&H60000000,0,0,0,0,100,100,0,0,1,1.7,0,7,0,0,0,1
Style: Accent,Arial,14,&H00FF8E82,&H00FFFFFF,&H00FFFFFF,&H60000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""]

    def add(start, end, style, text, layer=0):
        if ass_time(start) != ass_time(end):
            lines.append(f"Dialogue: {layer},{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{text}")

    cy = HEIGHT + BAND // 2
    for (start, label, text), (end, _, _) in zip(CAPTIONS, CAPTIONS[1:] + [(LENGTH, "", "")]):
        add(start, end, "Section", rf"{{\pos(40,{cy})\fad(140,100)}}{label.upper()}")
        add(start, end, "Copy", rf"{{\pos(310,{cy})\fad(140,100)}}{text}")
    add(0, LENGTH, "Accent", rf"{{\move(-{WIDTH},896,0,896)\p1}}m 0 0 l {WIDTH} 0 {WIDTH} 4 0 4")
    add(0, LENGTH, "Accent", rf"{{\pos(280,{cy-13})\alpha&H8F&\p1}}m 0 0 l 1 0 1 26 0 26")
    points.append((LENGTH, *points[-1][1:3], False))
    for (start, x, y, click), (end, x2, y2, _) in zip(points, points[1:]):
        add(start, end, "Pointer", rf"{{\move({x},{y},{x2},{y2})\p1}}m 0 0 l 2 24 8 18 13 28 18 26 13 16 22 16", 2)
        if click:
            add(start, start + .38, "Accent", rf"{{\an5\pos({x},{y})\alpha&H86&\fad(0,340)\fscx50\fscy50\t(\fscx145\fscy145)\p1}}m 0 17 b 0 -6 34 -6 34 17 34 40 0 40 0 17", 1)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def encode(raw: Path, points, start: float, output: Path):
    raw = raw.resolve()
    duration = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(raw)]))
    if duration < start + LENGTH - .5:
        raise RuntimeError("Screen recording ended early")
    color_range = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_range",
        "-of", "default=nw=1:nk=1", str(raw)], text=True).strip()
    source_range = "pc" if color_range == "pc" else "auto"
    subtitles(raw.with_name("tour.ass"), points)
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-i", str(raw),
        "-vf", f"fps=25:start_time=0,scale=in_range={source_range}:out_range=tv,setparams=range=tv,pad={WIDTH}:{HEIGHT+BAND}:0:0:color=0x191A30,ass=tour.ass,tpad=stop_mode=clone:stop_duration=1",
        "-t", str(LENGTH), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
        "-threads", "4", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output.resolve())
    ], cwd=raw.parent, check=True)
    print("Saved", output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, help="Capture a 90-second MP4 after the smoke checks")
    args = parser.parse_args()
    if not (DIST / "index.html").is_file():
        parser.error("Build the standalone web client first. See docs/TOUR.md")
    rows = json.loads((DIST / "demo.json").read_text(encoding="utf-8"))["rows"]
    assert len(rows) == 10_000
    assert sum(row["state"] in ("open", "working") for row in rows) == 400
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        try:
            exercise(browser)
            exercise(browser, mobile=True)
            if args.video:
                raw, points, start = exercise(browser, directory=Path(folder))
        finally:
            browser.close()
        if args.video:
            encode(raw, points, start, args.video)


if __name__ == "__main__":
    main()
