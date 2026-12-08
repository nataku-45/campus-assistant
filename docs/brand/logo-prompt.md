# Логотип «Внеучебки»: промпты для генерации

Практический набор промптов для Midjourney, DALL·E / GPT-image, Flux, Ideogram и
Recraft. Ниже — что должен передавать знак, три концепции, негативный промпт,
параметры под инструменты и чек-лист приёмки.

## 1. Вводные

**Продукт:** «Внеучебка» — ИИ-ассистент цифрового кампуса Московского Политеха.
Календарь внеучебных событий рядом с парами, проверяемые источники, справки.

**Где живёт логотип:**

| Место | Размер | Ограничение |
|---|---|---|
| Иконка в левом рейле | 40×40 px | должен читаться без подписи |
| Шапка (lockup) | 34 px + текст | «МОСКОВСКИЙ ПОЛИТЕХ / Внеучебка» |
| Favicon | 32 и 16 px | силуэт, без мелких деталей |
| Превью ссылки | 1200×630 | знак + тёмный фон |

**Палитра интерфейса:** фон `#0E0E10`, панели `#1A1A1D`, акцент `#FF2E4C`,
текст `#F5F5F7`. Логотип обязан работать на тёмном фоне и в один цвет.

**Что передаём:** навигация по кампусу, студенческая жизнь, технологии без клише.
**Чего избегаем:** роботов, мозгов, лампочек, шестерёнок, «ИИ-сеток», 3D,
градиентов, теней, мелкого текста.

**Стиль:** геометрический плоский знак, 2 цвета, равная толщина линий,
построение по сетке 24 px, отрицательное пространство вместо контуров.

---

## 2. Вариант A — монограмма «МП» + точка события (рекомендуемый)

Идея: буквы «М» и «П» собираются в один знак; красная точка — событие в
календаре, она же «маркер» на карте кампуса. Совпадает с текущей заглушкой
`МП` в красном квадрате, поэтому переход будет незаметным.

**Промпт (EN, вставлять как есть):**

```text
Minimal geometric logo mark for a university campus assistant, monogram of Cyrillic letters "М" and "П" merged into one compact square symbol, built on a 24x24 grid, flat vector, solid red #FF2E4C on very dark #0E0E10 background, one small red dot integrated as a calendar event marker, negative space between letters, uniform 4px stroke, sharp corners with 6px radius, no gradients, no shadows, no 3D, no text, centered, generous padding, crisp at 16px, logo design, vector, flat, high contrast --ar 1:1 --style raw
```

**Русская версия для DALL·E / GPT-image:**

```text
Нарисуй минималистичный геометрический логотип-монограмму из кириллических букв
«М» и «П», слитых в один компактный квадратный знак. Плоская векторная графика,
сплошной красный #FF2E4C на почти чёрном фоне #0E0E10, одна маленькая красная
точка как маркер события в календаре. Буквы разделены отрицательным
пространством, толщина линий одинаковая, скругление углов 6 px. Без градиентов,
теней, 3D и текста. Знак по центру, с равными отступами, читается в 16 px.
```

**Что должно получиться:** квадратный знак 1:1, внутри читаются «М» и «П»,
точка не мешает буквам, при уменьшении до 16 px силуэт не рассыпается.

> **Если генератор не умеет кириллицу** (Midjourney часто ломает буквы):
> просите «geometric monogram formed by two vertical bars, one diagonal and a
> square counter» без требования точных букв, а надпись «МП» дорисуйте в
> векторе. Либо используйте Ideogram/Recraft, которые лучше держат текст.

---

## 3. Вариант B — календарь-навигатор

Идея: стилизованный лист календаря, у которого верхняя «петля» превращается в
маркер-пин. Прямо говорит о главной функции — календарь событий.

```text
Flat vector logo icon: abstract calendar sheet whose top binding turns into a
location pin, single continuous silhouette, 24x24 grid, solid red #FF2E4C shape
on dark #0E0E10, one white notch inside as a day cell, no outlines, no gradient,
no shadow, no text, geometric, sharp but friendly, readable at 16px, logo mark,
vector, centered, square composition --ar 1:1 --style raw
```

Риск: календарь — частый мотив, знак легко спутать с другими сервисами.
Проверяйте, отличается ли он от иконок Google Calendar и «Афиши».

---

## 4. Вариант C — арка кампуса и маркер

Идея: арка главного корпуса (отсылка к МосПолитеху) + точка события внутри.
Самый «университетский» вариант, меньше про технологии.

```text
Minimal emblem for a university campus: abstract arch of a main building formed
by two vertical bars and a rounded top, a small red dot in the opening as an
event marker, flat vector, monochrome red #FF2E4C on dark #0E0E10, geometric
construction on a 24x24 grid, equal stroke weight, no gradients, no shadows,
no text, centered, high contrast, works as a favicon at 16px --ar 1:1 --style raw
```

---

## 5. Горизонтальный логотип (lockup)

Когда знак уже выбран, соберите версию для шапки: знак слева, две строки текста
справа (как сейчас в интерфейсе).

```text
Horizontal logo lockup on a dark #0E0E10 background: a compact red #FF2E4C
geometric mark on the left, two lines of text on the right — small uppercase
letterspaced line "МОСКОВСКИЙ ПОЛИТЕХ" in gray #9A9AA3 and larger bold line
"Внеучебка" in white #F5F5F7, Inter or similar grotesque, left aligned, mark
height equals the two text lines combined, clear space around, flat vector,
no effects, presentation on dark --ar 3:1 --style raw
```

Для Ideogram (лучше работает с текстом) добавьте: `typography logo, Cyrillic
text exact spelling "МОСКОВСКИЙ ПОЛИТЕХ" and "Внеучебка"`.

---

## 6. Негативный промпт

```text
robot, brain, lightbulb, gear, circuit, neural network, wireframe, 3D, bevel,
gradient, glow, drop shadow, photorealistic, mockup, laptop, hand, mascot,
too many details, thin hairlines, text, letterspam, watermark, stock icon,
clip art, rounded blob, soft pastel colors, blue
```

---

## 7. Параметры под инструменты

| Инструмент | Как подавать | Параметры |
|---|---|---|
| Midjourney v6/v7 | EN-промпт из блоков выше | `--ar 1:1 --style raw --v 6.1`, затем `--s 50` для строгости |
| DALL·E 3 / GPT-image | RU-версия, попросить «плоский вектор, без фона» | размер 1024×1024, «transparent background» |
| Flux / SDXL | EN + negative prompt | steps 30–40, CFG 4–5, без LoRA |
| Ideogram | EN + точные строки текста | `--style design`, `--aspect 1x1` |
| Recraft | «vector logo», палитра вручную | формат SVG, стиль `flat` |

**Практика:** генерируйте по 6–8 вариантов на концепцию, выбирайте по чек-листу
ниже, а не «что красивее». Финальный знак всё равно нужно перерисовать в
векторе (Figma/Illustrator): генераторы дают растр и неровную геометрию.

---

## 8. Чек-лист приёмки

- [ ] Читается в 16 px (favicon) и в 40 px (рейл), без подписи.
- [ ] Работает в один цвет: чёрный на белом, белый на `#0E0E10`, красный на тёмном.
- [ ] Нет градиентов, теней, полупрозрачности, мелких деталей.
- [ ] Нет текста внутри знака (кроме lockup-версии).
- [ ] Толщина линий одинаковая, углы и радиусы согласованы (6–8 px при 40 px).
- [ ] Знак не похож на иконки Google Calendar, Telegram, «Афиши» и логотип вуза.
- [ ] Есть версии: квадратная, горизонтальная, монохромная, favicon.
- [ ] Соблюдён отступ вокруг знака не меньше 25% его высоты.

---

## 9. Что сделать после выбора

1. Векторизовать знак, собрать сетку 24 px и сохранить SVG.
2. Экспортировать: `favicon.ico` (16/32/48), `icon-192.png`, `icon-512.png`,
   `logo-mark.svg`, `logo-lockup.svg`.
3. Подставить в интерфейс: рейл (40×40), шапка (lockup), favicon, превью ссылки.
4. Проверить контраст на `#0E0E10` и на белом, обновить `docs/screenshots`.

---

## 10. Выбранный знак

Вариант A принят: красная монограмма «МП» с точкой события. Исходник —
`docs/brand/logo-source.png` (1254×1254, тёмный фон).

Из него сделан прозрачный знак: альфа восстановлена по «красности» пикселя,
цвет приведён к акцентному `#FF2E4C`, чтобы не было тёмного ореола на светлом.

| Файл | Назначение |
|---|---|
| `docs/brand/logo-mark.png` | мастер-файл 512×512, прозрачный |
| `frontend/public/logo-mark.png` | знак в рейле (40 px) и шапке (34 px) |
| `frontend/public/favicon-32.png`, `favicon-192.png` | favicon |
| `frontend/public/apple-touch-icon.png` | иконка для iOS (на тёмной подложке) |

Векторной версии пока нет: PNG при 512 px достаточно для интерфейса, но для
печати и крупных носителей нужен SVG. Если появится исходный SVG — заменить
`logo-mark.png` на `logo-mark.svg` в `index.html` и `AppShell.tsx`.

