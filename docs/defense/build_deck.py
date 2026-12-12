# -*- coding: utf-8 -*-
"""Defense deck for «Внеучебка» built to the VPD 2026 regulation.

Structure follows the 12 required defense slides (Reglament, pp. 7-8),
expanded to 14 slides to cover the Definition of Done (JTBD before/after,
AI-agent report) while staying under the 15-slide limit.
"""
from io import BytesIO
from pathlib import Path

import qrcode
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "defense" / "Vneuchebka-defense-2026-12-29.pptx"
SHOTS = ROOT / "docs" / "screenshots"
SITE = "https://campus-151-247-219-34.sslip.io"
FORM = "https://forms.yandex.ru/u/6b0eb6bf1f1eb559707d7ef5"

INK = RGBColor(0x21, 0x1D, 0x33)
MUTED = RGBColor(0x55, 0x50, 0x66)
ACCENT = RGBColor(0x5B, 0x3D, 0xE0)
SOFT = RGBColor(0xEE, 0xE9, 0xFF)
PAPER = RGBColor(0xF4, 0xF2, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LINE = RGBColor(0xDC, 0xD5, 0xEE)
GOLD = RGBColor(0xC2, 0x85, 0x2E)
DARK = RGBColor(0x22, 0x1E, 0x35)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)


def text(slide, left, top, width, height, value, size=18, color=INK, bold=False,
         align=PP_ALIGN.LEFT, spacing=1.05, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = 0
    frame.margin_right = 0
    frame.margin_top = 0
    frame.margin_bottom = 0
    frame.vertical_anchor = anchor
    for index, line in enumerate(value.split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.line_spacing = spacing
        paragraph.space_before = Pt(0)
        paragraph.space_after = Pt(0)
        run = paragraph.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.color.rgb = color
        run.font.bold = bold
        run.font.name = "Arial"
    return box


def shape(slide, kind, left, top, width, height, fill=WHITE, line=LINE,
          line_width=1.0, radius=None):
    item = slide.shapes.add_shape(kind, Inches(left), Inches(top), Inches(width), Inches(height))
    if fill is None:
        item.fill.background()
    else:
        item.fill.solid()
        item.fill.fore_color.rgb = fill
    if line is None:
        item.line.fill.background()
    else:
        item.line.color.rgb = line
        item.line.width = Pt(line_width)
    item.shadow.inherit = False
    if radius is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        item.adjustments[0] = radius
    return item


def base(slide, kicker, title, number):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = PAPER
    text(slide, 0.7, 0.3, 11.8, 0.3, kicker.upper(), 12, ACCENT, True)
    text(slide, 0.65, 0.62, 11.9, 0.8, title, 33, INK, True, spacing=0.98).name = "Title"
    bar = shape(slide, MSO_SHAPE.RECTANGLE, 0.68, 1.55, 1.6, 0.06, fill=ACCENT, line=None)
    text(slide, 11.85, 6.96, 0.85, 0.28, f"{number:02d}", 11, MUTED, align=PP_ALIGN.RIGHT)
    text(slide, 0.68, 6.96, 9.5, 0.28, "Внеучебка · Московский Политех", 10, MUTED)


def card(slide, left, top, width, height, title, body, title_size=19, body_size=15,
         fill=WHITE, line=LINE, title_color=INK):
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height, fill=fill,
          line=line, radius=0.07)
    text(slide, left + 0.24, top + 0.18, width - 0.48, 0.4, title, title_size, title_color, True).name = "Panel heading"
    text(slide, left + 0.24, top + 0.68, width - 0.48, height - 0.82, body, body_size, MUTED, spacing=1.12)


def notes(slide, value):
    slide.notes_slide.notes_text_frame.text = value


def picture(slide, path, left, top, height):
    return slide.shapes.add_picture(str(path), Inches(left), Inches(top), height=Inches(height))


def qr_image(url):
    image = BytesIO()
    qrcode.make(url).save(image, format="PNG")
    image.seek(0)
    return image


def stat(slide, left, top, width, height, value, label, value_size=26, label_size=13):
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height, fill=WHITE, line=LINE, radius=0.08)
    text(slide, left + 0.2, top + 0.12, width - 0.4, 0.5, value, value_size, ACCENT, True)
    text(slide, left + 0.2, top + 0.64, width - 0.4, 0.3, label, label_size, MUTED)


# 1. Титульный лист
slide = prs.slides.add_slide(prs.slide_layouts[6])
fill = slide.background.fill
fill.solid()
fill.fore_color.rgb = DARK
logo = ROOT / "frontend" / "public" / "icon-512.png"
if logo.exists():
    slide.shapes.add_picture(str(logo), Inches(0.8), Inches(0.65), Inches(1.0))
text(slide, 0.85, 1.95, 11.5, 0.4, "ВНЕУЧЕБКА · ЦИФРОВОЙ КАМПУС", 14, RGBColor(0xB4, 0xAC, 0xDB), True)
text(slide, 0.8, 2.4, 11.7, 1.5, "Пары и события\nв одном приложении", 48, WHITE, True, spacing=1.02)
text(slide, 0.85, 4.25, 11.2, 1.0,
     "ИИ-ассистент Московского Политеха помогает подобрать событие,\nсверить его с парами и составить план дня.",
     20, RGBColor(0xE7, 0xE0, 0xF4), spacing=1.15)
text(slide, 0.85, 6.25, 10.5, 0.35, "Московский Политех · группа 261-338", 14, RGBColor(0xB4, 0xAC, 0xDB))
notes(slide, "Титульный лист по регламенту. «Внеучебка» собирает пары, события, сообщества и карту корпусов в одном сервисе.")

# 2. Проблематика и актуальность
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Проблематика и актуальность", "Где искать пары и события кампуса", 2)
text(slide, 0.78, 1.95, 6.2, 2.1,
     "Расписание — в ДМАМИ, изменения — в чатах,\nафиша — в VK и Telegram, клубы — в десятках\nсообществ, аудитории — на карте корпуса.\n\nСтудент узнаёт о возможности поздно или не узнаёт вообще.",
     17, INK, spacing=1.16)
# Venn
shape(slide, MSO_SHAPE.OVAL, 7.2, 2.05, 2.55, 2.55, fill=WHITE, line=ACCENT, line_width=2.0)
shape(slide, MSO_SHAPE.OVAL, 8.9, 2.05, 2.55, 2.55, fill=WHITE, line=GOLD, line_width=2.0)
text(slide, 7.88, 1.62, 1.2, 0.4, "учёба", 16, MUTED, True, align=PP_ALIGN.CENTER)
text(slide, 9.43, 1.62, 1.5, 0.4, "внеучебка", 16, MUTED, True, align=PP_ALIGN.CENTER)
badge = shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 8.62, 3.1, 1.72, 0.46, fill=WHITE, line=ACCENT, line_width=1.25, radius=0.25)
text(slide, 8.62, 3.18, 1.72, 0.32, "баланс", 17, ACCENT, True, align=PP_ALIGN.CENTER)
# Stats strip
stat(slide, 0.75, 5.0, 2.55, 1.25, "75", "записей в карте", 28, 13)
stat(slide, 3.42, 5.0, 2.55, 1.25, "21", "барьер", 28, 13)
stat(slide, 6.09, 5.0, 2.55, 1.25, "10", "анкет об интерфейсе", 28, 13)
text(slide, 8.95, 5.05, 3.7, 1.2,
     "Карту эмпатии заполнил 21 студент. О барьерах рассказали 15 студентов.",
     14, MUTED, spacing=1.12)
notes(slide, "Сведения о занятиях и мероприятиях разбросаны по разным каналам. Данные карты эмпатии и барьеров взяты из промежуточного отчёта. Обратную связь об интерфейсе собрали отдельно. Число участников этих этапов не суммируем.")

# 3. Цель и задачи
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Цель и задачи", "Как выбрать мероприятие с учётом пар", 3)
text(slide, 0.78, 1.78, 11.8, 0.5,
     "Студент выбирает событие по интересам и проверяет, успеет ли на него после занятий.",
     17, MUTED)
goals = [
    ("Собрать данные", "Расписание, события вуза и Москвы, клубы, проекты, партнёры."),
    ("Показать картину", "День и сетка, фильтры, детали пар и карточек событий."),
    ("Проверить накладки", "Показать пересечение или перерыв короче 20 минут."),
    ("Помочь выбрать", "Подобрать событие по теме и добавить его в план дня."),
]
for index, (title, body) in enumerate(goals):
    left = 0.75 + (index % 2) * 6.05
    top = 2.45 + (index // 2) * 2.05
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, top, 5.75, 1.75, fill=WHITE, line=LINE, radius=0.07)
    circle = shape(slide, MSO_SHAPE.OVAL, left + 0.26, top + 0.3, 0.55, 0.55, fill=ACCENT, line=None)
    circle.text_frame.text = str(index + 1)
    for p in circle.text_frame.paragraphs:
        p.alignment = PP_ALIGN.CENTER
        for r in p.runs:
            r.font.size = Pt(17)
            r.font.bold = True
            r.font.color.rgb = WHITE
            r.font.name = "Arial"
    circle.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    text(slide, left + 1.0, top + 0.24, 4.5, 0.4, title, 20, INK, True)
    text(slide, left + 1.0, top + 0.75, 4.45, 0.85, body, 15, MUTED, spacing=1.1)
notes(slide, "Цель и четыре задачи: данные, интерфейс, конфликты, подбор.")

# 4. Целевая аудитория
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Целевая аудитория", "Кому и зачем", 4)
audience = [
    ("Первокурсник", "Не знает корпусов и клубов.\nНужно: где пара, куда пойти,\nкак не опоздать."),
    ("Активный студент", "Следит за афишей и объединениями.\nНужно: события по интересам\nбез накладок."),
    ("Староста / профорг", "Помогает группе.\nНужно: расписание и события,\nкоторыми можно поделиться."),
    ("Организатор", "Публикует события.\nНужно: черновик, проверка,\nпервоисточник, пропуск."),
]
for index, (title, body) in enumerate(audience):
    left = 0.75 + (index % 2) * 6.05
    top = 1.9 + (index // 2) * 2.15
    card(slide, left, top, 5.75, 1.85, title, body, title_size=21, body_size=15)
text(slide, 0.8, 6.35, 11.9, 0.4,
     "Основной путь: группа → день → событие → проверка накладки → сохранить или экспорт в календарь.",
     15, ACCENT, True)
notes(slide, "Четыре сегмента ЦА. Основной сценарий — от группы к событию и проверке конфликта.")

# 5. Стейкхолдеры
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Стейкхолдеры", "Карта влияния и заинтересованности", 5)

chart_left, chart_bottom = 1.45, 6.0
chart_width, chart_height = 5.8, 3.95
chart_right, chart_top = chart_left + chart_width, chart_bottom - chart_height


def axis(x1, y1, x2, y2):
    connector = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    connector.line.color.rgb = INK
    connector.line.width = Pt(1.75)
    line = connector.line._get_or_add_ln()
    tail = etree.SubElement(line, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")


axis(chart_left, chart_bottom, chart_left, chart_top - 0.1)
axis(chart_left, chart_bottom, chart_right + 0.1, chart_bottom)
for x in (chart_left + chart_width / 2,):
    divider = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x), Inches(chart_top), Inches(x), Inches(chart_bottom))
    divider.line.color.rgb = LINE
    divider.line.width = Pt(1.25)
mid_y = chart_top + chart_height / 2
divider = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(chart_left), Inches(mid_y), Inches(chart_right), Inches(mid_y))
divider.line.color.rgb = LINE
divider.line.width = Pt(1.25)

vertical = text(slide, 0.34, 3.2, 1.0, 0.3, "ВЛИЯНИЕ", 12, MUTED, True)
vertical.rotation = 270
text(slide, 2.25, 6.22, 4.3, 0.3, "ЗАИНТЕРЕСОВАННОСТЬ", 12, MUTED, True, align=PP_ALIGN.CENTER)

stakeholders = [
    (1, "Студенты 1 курса", .72, .30, ACCENT, "прямой"),
    (2, "Деканат и администрация", .25, .85, GOLD, "косвенный"),
    (3, "Куратор / преподаватель", .68, .88, GOLD, "косвенный"),
    (4, "Команда проекта", .88, .92, ACCENT, "прямой"),
    (5, "Родители", .20, .20, GOLD, "косвенный"),
    (6, "Студенты старших курсов", .60, .18, ACCENT, "прямой"),
    (7, "Руководители объединений", .86, .38, ACCENT, "прямой"),
    (8, "Профсоюз и ОСО", .45, .50, GOLD, "косвенный"),
]
for number, label, x, y, color, _ in stakeholders:
    cx = chart_left + x * chart_width
    cy = chart_bottom - y * chart_height
    circle = shape(slide, MSO_SHAPE.OVAL, cx - 0.28, cy - 0.28, 0.56, 0.56, fill=WHITE, line=color, line_width=2.25)
    circle.text_frame.text = str(number)
    for paragraph in circle.text_frame.paragraphs:
        paragraph.alignment = PP_ALIGN.CENTER
        for run in paragraph.runs:
            run.font.size = Pt(13)
            run.font.bold = True
            run.font.color.rgb = INK
            run.font.name = "Arial"
    circle.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE

legend_left, legend_top = 8.0, 1.85
for index, (number, label, _x, _y, color, kind) in enumerate(stakeholders):
    top = legend_top + index * 0.53
    dot = shape(slide, MSO_SHAPE.OVAL, legend_left, top, 0.38, 0.38, fill=WHITE, line=color, line_width=1.75)
    dot.text_frame.text = str(number)
    for paragraph in dot.text_frame.paragraphs:
        paragraph.alignment = PP_ALIGN.CENTER
        for run in paragraph.runs:
            run.font.size = Pt(10)
            run.font.bold = True
            run.font.color.rgb = INK
            run.font.name = "Arial"
    dot.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    text(slide, legend_left + 0.52, top + 0.02, 4.35, 0.34, label, 15, INK, True)
text(slide, 8.0, 6.28, 4.7, 0.5, "Фиолетовые кольца — прямые,\nзолотые — косвенные.", 13, MUTED, spacing=1.1)
notes(slide, "Матрица «влияние × заинтересованность». Прямые — студенты, команда, старшие курсы, руководители объединений. Косвенные — деканат, куратор, родители, профсоюз.")

# 6. ИКР
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Идеальный конечный результат", "Студент видит, успеет ли после пары", 6)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.75, 1.85, 11.8, 1.35, fill=SOFT, line=ACCENT, line_width=1.5, radius=0.08)
text(slide, 0.98, 2.02, 11.35, 1.0,
     "Студент получает актуальную и структурированную информацию о внеучебных мероприятиях и объединениях в одном приложении — без десятков каналов.",
     21, INK, True, spacing=1.08)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.75, 3.55, 5.65, 2.75, fill=WHITE, line=LINE, radius=0.07)
text(slide, 0.98, 3.75, 5.2, 0.4, "Было", 20, MUTED, True)
text(slide, 0.98, 4.28, 5.15, 1.9,
     "• десятки чатов и каналов\n• ручной поиск и сверка времени\n• «узнал, когда уже поздно»\n• накладки с парами",
     16, INK, spacing=1.22)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 6.9, 3.55, 5.65, 2.75, fill=WHITE, line=ACCENT, line_width=1.5, radius=0.07)
text(slide, 7.13, 3.75, 5.2, 0.4, "Стало", 20, ACCENT, True)
text(slide, 7.13, 4.28, 5.15, 1.9,
     "• один календарь и афиша\n• автоматический сбор и дедупликация\n• предупреждение о коротком перерыве\n• подбор событий и карта аудиторий",
     16, INK, spacing=1.22)
notes(slide, "ИКР: готовый ответ вместо потока ссылок. Слева — как было, справа — как стало.")

# 7. ТРИЗ
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Анализ ТРИЗ", "Противоречие → приём → идея → ресурс", 7)
headers = [("Противоречие", 0.82, 3.7), ("Приём ТРИЗ", 4.55, 1.75), ("Инженерная идея", 6.4, 3.55), ("Ресурс", 10.1, 2.5)]
for label, left, width in headers:
    text(slide, left, 1.72, width, 0.32, label.upper(), 12, ACCENT, True)
rows = [
    ("Данных больше →\nинтерфейс перегружен", "Дробление", "Краткая карточка,\nдетали по клику", "Экран,\nструктура данных"),
    ("Источников больше →\nсбор дольше", "Предварительное\nдействие", "Фоновый сбор,\nтолько новые публикации", "Сервер, БД,\nвремя"),
    ("Всё видно ↔\nкомпактно", "Разделение\nво времени", "Сначала факт,\nпотом детали", "Интерактивные\nэлементы"),
    ("Проверять всегда ↔\nне грузить сервер", "Обратная связь", "Периодичность\nпо частоте публикаций", "История,\nметки времени"),
]
top = 2.15
for index, (problem, trick, idea, resource) in enumerate(rows):
    fill = WHITE if index % 2 == 0 else RGBColor(0xF8, 0xF6, 0xFC)
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.72, top, 11.9, 1.02, fill=fill, line=LINE, radius=0.06)
    text(slide, 0.9, top + 0.12, 3.55, 0.8, problem, 14, INK, True, spacing=1.06)
    text(slide, 4.55, top + 0.12, 1.75, 0.8, trick, 12.5, ACCENT, True, spacing=1.04)
    text(slide, 6.4, top + 0.12, 3.5, 0.8, idea, 14, INK, spacing=1.06)
    text(slide, 10.1, top + 0.12, 2.35, 0.8, resource, 13, MUTED, spacing=1.06)
    top += 1.14
text(slide, 0.82, 6.68, 11.8, 0.3,
     "Предварительный сбор объявлений сокращает ожидание при открытии афиши.",
     12, MUTED)
notes(slide, "Таблица ТРИЗ из документа команды: четыре противоречия, приёмы, инженерные идеи и ресурсы.")

# 8. Прототип
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Прототип", "Что уже работает", 8)
features = [
    ("Календарь", "День и сетка, пары и события, детали, карта аудитории."),
    ("Афиша", "Мосполитех и Москва, фильтры, поиск, пагинация."),
    ("Сообщества", "Клубы, проекты, партнёры, ссылки на вступление."),
    ("Карта", "Шаги от входа до аудитории с переходом на нужный этаж."),
    ("План дня", "Пары и выбранные события. План хранится в браузере."),
    ("Приложение", "Веб-версия и сборка для Android 1.0.2."),
]
for index, (title, body) in enumerate(features):
    left = 0.75 + (index % 2) * 4.35
    top = 1.82 + (index // 2) * 1.45
    card(slide, left, top, 4.15, 1.3, title, body, title_size=18, body_size=13.5, line=LINE)
text(slide, 0.78, 6.3, 8.2, 0.35, SITE, 15, ACCENT, True)
text(slide, 0.78, 6.68, 8.2, 0.3, "Установку обновления на телефоне ещё предстоит проверить.", 12, MUTED)
if (SHOTS / "mobile-390-live.jpg").exists():
    picture(slide, SHOTS / "mobile-390-live.jpg", 9.75, 1.85, 4.75)
notes(slide, "На опубликованном сайте выберите дату и группу. Покажите план дня и добавьте событие. Пересекающееся событие нельзя добавить вторым. Для А-302 в браузере проверены четыре шага. Физический проход не проверялся. Источник — docs/testing/agent-regression-2026-12-12.md.")

# 9. Архитектура и ИИ
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Прототип · продолжение", "Архитектура и ИИ-контур", 9)
components = [
    ("Клиент", "React · TypeScript\nPWA · Android"),
    ("Сервер", "FastAPI · Pydantic\nREST · роли"),
    ("Данные", "SQLite / PostgreSQL\nSQLAlchemy"),
    ("ИИ", "DeepSeek flash\nJSON + цитаты"),
    ("Инфраструктура", "Docker · Caddy\nHTTPS · health"),
]
for index, (title, body) in enumerate(components):
    left = 0.72 + index * 2.48
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, 1.82, 2.28, 1.3, fill=WHITE, line=LINE, radius=0.07)
    text(slide, left + 0.16, 1.96, 2.0, 0.35, title, 15, ACCENT, True)
    text(slide, left + 0.16, 2.36, 2.0, 0.65, body, 12, MUTED, spacing=1.08)
text(slide, 0.78, 3.38, 5.8, 0.35, "RAG-контур", 18, INK, True)
text(slide, 0.78, 3.82, 5.75, 1.35,
     "1. Сервер отбирает события и исключает накладки.\n2. Модели уходят тема и до 120 кандидатов.\n3. DeepSeek возвращает номера и цитаты.\n4. Сервер проверяет цитаты; при сбое — поиск.",
     15.5, MUTED, spacing=1.18)
text(slide, 6.8, 3.38, 5.7, 0.35, "Роли и безопасность", 18, INK, True)
text(slide, 6.8, 3.82, 5.7, 1.35,
     "• Гость: календарь, каталоги, карта, .ics.\n• Редактор: импорт, модерация, пропуска.\n• Админ: синхронизация расписания.\n• HTTPS, scrypt, HttpOnly, лимиты запросов.",
     15.5, MUTED, spacing=1.18)
text(slide, 0.78, 5.3, 11.8, 0.3,
     "Потоки данных: источники → адаптеры → дедупликация → база знаний → API → календарь.",
     13.5, MUTED)
text(slide, 0.78, 5.68, 11.8, 0.3,
     "API: /groups, /events, /conflicts, /planner, /admin · источники: mospolytech.ru, mos.ru, МЧС, mpunav.ru.",
     13.5, INK)
text(slide, 0.78, 6.12, 11.8, 0.55,
     "Стек: Python, FastAPI, SQLAlchemy, React, TypeScript, Vite, Docker Compose, Caddy, DeepSeek. 2 vCPU / 2 ГБ для пилота.",
     13, MUTED, spacing=1.1)
notes(slide, "Архитектура: React, FastAPI, SQLite/PostgreSQL, DeepSeek, Docker, Caddy. RAG: сервер отбирает кандидатов, модель выбирает и подтверждает цитатой, сервер проверяет. Роли и безопасность — по документу 4.6.")

# 10. JTBD было/стало
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "JTBD и карта болей", "Как выбрать событие без накладки", 10)
text(slide, 2.5, 1.62, 10.0, 0.3,
     "Два тестовых сценария для событий без времени окончания",
     14.5, ACCENT, True)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.75, 2.0, 5.7, 3.35, fill=WHITE, line=LINE, radius=0.07)
text(slide, 0.98, 2.15, 5.2, 0.4, "Было", 21, MUTED, True)
text(slide, 0.98, 2.7, 5.2, 2.45,
     "1. Подбор после пар\nСобытие в 14:00 пропускалось.\n\n2. Событие в 18:30, пара в 19:30\nВозможная накладка без расчёта.",
     17.5, INK, spacing=1.22)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 6.85, 2.0, 5.7, 3.35, fill=SOFT, line=ACCENT, line_width=1.5, radius=0.07)
text(slide, 7.08, 2.15, 5.2, 0.4, "Стало · оценка 120 минут", 21, ACCENT, True)
text(slide, 7.08, 2.7, 5.2, 2.45,
     "1. Подбор после пар\nСобытие в 14:00 отмечено в списке.\n\n2. Событие в 18:30, пара в 19:30\nОценка пересечения — 60 минут.",
     17.5, INK, spacing=1.22)
stat(slide, 0.75, 5.55, 3.65, 1.1, "4 → 5", "вариантов в подборке", 24, 13)
stat(slide, 4.65, 5.55, 3.65, 1.1, "2 → 1", "исключено из-за данных", 24, 13)
text(slide, 8.6, 5.72, 4.0, 0.85, "Числа относятся к первой задаче на одном тестовом наборе.", 14, MUTED)
notes(slide, "Сравниваем ожидания автотестов в версиях f4754ef и 02d54ec. В первом наборе рекомендации выросли с четырёх до пяти. Событие без времени начала по-прежнему исключено. Во втором примере событие длится по оценке до 20:30, пара — с 19:30 до 21:00. Если оценка не показывает накладку, точное время всё равно следует уточнить у организатора.")

# 11. Обратная связь и уникальность
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Обратная связь и уникальность", "10 реальных ответов и проверка решения", 11)
metrics = [("9,8", "удобство"), ("9,1", "помощь"), ("9/10", "нашли событие"), ("10/10", "рекомендуют")]
for index, (value, label) in enumerate(metrics):
    left = 0.75 + index * 2.98
    stat(slide, left, 1.78, 2.78, 1.15, value, label, 24, 12)
text(slide, 0.78, 3.12, 5.85, 1.15,
     "Анкета: 11 ответов, 1 тестовый исключён.\nМедиана заполнения — 2,5 минуты.\nОграничение: одна группа, выборка маленькая.",
     15, MUTED, spacing=1.2)
text(slide, 0.78, 4.35, 5.85, 1.95,
     "Что исправили:\n• покрытие парсера и дедупликация;\n• буфер 20 минут и идущая пара;\n• маршрут по точке на карте;\n• служебный пропуск и валидация времени.",
     15, INK, spacing=1.15)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 6.95, 3.1, 5.55, 3.55, fill=SOFT, line=ACCENT, line_width=1.5, radius=0.07)
text(slide, 7.18, 3.28, 5.1, 0.4, "Уникальность", 20, ACCENT, True)
text(slide, 7.18, 3.82, 5.1, 1.7,
     "• единый календарь пар и событий\n• проверка накладок с буфером\n• ИИ-подбор с проверкой цитат\n• карта корпусов и поиск аудитории",
     16, INK, spacing=1.18)
text(slide, 7.18, 5.62, 5.1, 0.5,
     "В одном окне видны расписание группы\nи события из афиши Мосполитеха.",
     13, MUTED, spacing=1.1)
notes(slide, "Обратная связь: 10 реальных ответов. Удобство 9,8; помощь 9,1; 9 из 10 нашли событие; все рекомендуют. Ограничения проговариваем. Уникальность — связка расписания, афиши, конфликтов, карты и ИИ с цитатами.")

# 12. Отчёт об ИИ-агентах
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Отчёт об использовании ИИ-агентов", "Что поручали, как проверяли, что изменилось", 12)
agents = [
    ("Что поручали", "Агенты разобрали требования, проверили сервер и интерфейс, нашли ошибки в подборе и навигации."),
    ("Как проверяли", "Проверили пересечения и короткие перерывы, повторно открыли план дня и построили маршрут до А-302 в браузере."),
    ("Что изменилось", "В подборе появился запас времени на переход. Карта показывает шаги по этажам. План дня учитывает занятость студента."),
]
for index, (title, body) in enumerate(agents):
    left = 0.75 + index * 4.05
    card(slide, left, 1.85, 3.85, 3.6, title, body, title_size=20, body_size=16, fill=WHITE, line=LINE)
text(slide, 0.78, 5.75, 11.8, 0.4,
     "Проверки прошли успешно. Серверные тесты — 151 из 151, тесты интерфейса — 20 из 20.",
     15, ACCENT, True)
notes(slide, "Отчёт об ИИ-агентах: сценарий, задачи, проверка, три примера влияния на продукт и архитектуру.")

# 13. Диаграмма Ганта
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Диаграмма Ганта", "Как шли к защите", 13)
months = ["Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
chart_start, chart_end = 3.0, 12.55
month_w = (chart_end - chart_start) / 4
for index, month in enumerate(months):
    text(slide, chart_start + index * month_w, 1.72, month_w, 0.3, month, 13, MUTED, True, align=PP_ALIGN.CENTER)
bars = [
    ("Анализ и ТЗ", 0.0, 1.0, 2.15),
    ("Прототип и парсер", 0.7, 1.8, 2.75),
    ("MVP и защита", 1.8, 1.0, 3.35),
    ("Обратная связь", 2.35, 1.0, 3.95),
    ("Тестирование", 2.85, 0.9, 4.55),
    ("PWA и Android", 3.05, 0.5, 5.15),
    ("Защита", 3.25, 0.55, 5.75),
]
for index, (label, start, length, top) in enumerate(bars):
    text(slide, 0.78, top - 0.02, 2.05, 0.4, label, 13.5, INK, True, spacing=1.0)
    left = chart_start + start * month_w
    width = max(0.35, length * month_w)
    fill = RGBColor(0x9B, 0x8B, 0xF2) if index % 2 == 0 else ACCENT
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, 0.34, fill=fill, line=None, radius=0.3)
text(slide, 0.78, 6.45, 11.9, 0.35,
     "Сентябрь — данные и требования · октябрь — прототип · ноябрь — MVP и обратная связь · декабрь — тесты, PWA/Android и защита.",
     11.5, MUTED)
notes(slide, "Гант: сентябрь — анализ и ТЗ, октябрь — прототип, ноябрь — MVP и промежуточная защита, декабрь — тестирование, PWA/Android и финальная защита.")

# 14. Спасибо
slide = prs.slides.add_slide(prs.slide_layouts[6])
base(slide, "Итоги", "Спасибо! Вопросы?", 14)
text(slide, 0.85, 1.95, 6.7, 0.45, SITE, 21, ACCENT, True)
text(slide, 0.85, 2.5, 6.6, 1.3,
     "Календарь группы 261-338 · афиша · карта ·\nпланировщик · чат с ИИ.",
     17, INK, spacing=1.18)
text(slide, 0.85, 4.15, 6.6, 1.0,
     "Проверьте на своём дне:\nгруппа 261-338 → четверг → событие → маршрут.",
     17, ACCENT, True, spacing=1.2)
text(slide, 0.85, 5.5, 6.6, 0.4, "Android APK — /download", 15, MUTED)
slide.shapes.add_picture(qr_image(SITE), Inches(8.0), Inches(1.9), Inches(2.0))
text(slide, 7.85, 3.98, 2.3, 0.3, "Сайт", 13, MUTED, align=PP_ALIGN.CENTER)
slide.shapes.add_picture(qr_image(FORM), Inches(10.15), Inches(1.9), Inches(2.0))
text(slide, 10.0, 3.98, 2.3, 0.3, "Анкета", 13, MUTED, align=PP_ALIGN.CENTER)
text(slide, 7.85, 4.55, 4.7, 0.8, "Сканируйте, чтобы открыть сайт\nи оставить обратную связь.", 14, MUTED, align=PP_ALIGN.CENTER, spacing=1.15)
notes(slide, "Спасибо. QR ведёт на сайт и анкету. Предлагаю комиссии открыть свой день и проверить сценарий.")

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
print(OUT)
print("slides:", len(prs.slides))
