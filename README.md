# hermes-pet

Питомец Hermes поверх окон Windows + Windows-toast уведомления: показывают,
когда агент в WSL работает, простаивает или ждёт человека (clarify / approval /
sudo). Решение проблемы «вопрос задан в свёрнутом терминале — никто не ответил
— сессия отвалилась по таймауту».

Конвейер: observer hooks Hermes → плагин `win-notify` → брокер (WSL,
127.0.0.1:8645) → (a) Windows toast со звуком, (b) tkinter-питомец на Windows.

## Это источник правды

Репозиторий содержит все исходники. Рабочие локации — копии, которые ставит
`scripts/deploy.sh`:

| Исходник (репо)                            | Куда деплоится                                |
|--------------------------------------------|-----------------------------------------------|
| `src/plugin/` (plugin.yaml, __init__.py)   | `~/.hermes/plugins/win-notify/`               |
| `src/broker.py`                            | systemd user unit `hermes-pet-broker.service` |
| `src/win-toast.sh`                         | `~/.hermes/bin/win-toast.sh`                  |
| `src/slice_pet.py`, `scripts/pet-switch.sh`| symlink из `~/.hermes/bin/` на этот репозиторий |
| `src/pet.py`                               | `C:\Users\dmytr\hermes-pet\pet.py` (рантайм-копия) |

Правки — только здесь, затем `bash scripts/deploy.sh` и, для pet.py,
перезапуск пета (stop-pet.bat / start-pet.bat в Windows-папке).

## Структура

    src/
      plugin/        Hermes-плагин win-notify (hooks -> брокер + toast)
      broker.py      агрегатор состояний (stdlib http, asking>working>idle, TTL)
      pet.py         приложение пета (stdlib tkinter, always-on-top, DPI-aware)
      slice_pet.py   нарезка спрайтшита petdex (NEAREST+порог альфы!)
      win-toast.sh   WinRT toast из WSL (PowerShell 5.1, base64 против mojibake)
    scripts/
      deploy.sh      установка в рабочие локации (идемпотентен)
      pet-switch.sh  смена персонажа: install -> нарезка -> assets -> рестарт пета
    systemd/
      hermes-pet-broker.service
    docs/
      overview.md    обзор действующей установки и проверка сценариев (2026-12-06)

## Персонажи

Галерея с картинками: https://petdex.dev (`hermes pets list <фильтр>` — поиск,
`hermes pets show <slug>` — предпросмотр в терминале). Активный: orbitron.
Кадры и сравники: `C:\Users\dmytr\hermes-pet\pets\<slug>\`
(original.webp/png — оригинал, frames/ — конверт, compare.png — сравнение;
assets/ — кадры активного персонажа, оттуда рисует pet.py).

Требование к атласу: формат petdex — 1536×1872 (8 колонок × 9 строк, кадр
192×208, 6 кадров на состояние) или legacy 1728×1664 (9×8).

## Состояния пета и 9 строк анимации

Брокер: asking > working > idle. Из девяти строк атласа приложение
использует пять: idle, running-right, running-left (ходьба «working»),
waiting (вопрос + пузырь), набор running (загружен, не рисуется).

Не используются, кандидаты на подключение:

| Строка   | Идея события                                   |
|----------|-------------------------------------------------|
| waving   | on_session_start — приветствие новой сессии     |
| jumping  | успешное завершение поворота (post_llm_call)    |
| failed   | ошибка поворота / outcome=timeout у вопроса     |
| review   | Kanban-задача в колонке review                  |

## Известные границы

- Нативный Hermes на Windows (%LOCALAPPDATA%\hermes) не подключён (toast-скрипт
  bash-специфичен). Codex/Claude не подключены.
- Детектора «вопроса обычным текстом» нет — сигнал только от структурированных
  хуков on_human_input_request.
- Сбой связи с брокером для пета неотличим от простоя (показывает idle).
- PET_ROOT/путь Windows задаётся env `HERMES_PET_WIN_DIR` (по умолчанию
  C:\Users\dmytr\hermes-pet).
- НЕ менять NEAREST на LANCZOS в slice_pet.py — появятся чёрные ореолы
  (RGB прозрачных пикселей в атласах обычно чёрный).

## Эксплуатация

- Состояние брокера: `GET http://localhost:8645/state`;
  форс состояния: `POST /test/state {"state":"asking","question":"тест","ttl":20}`,
  сброс `{"clear":true}`.
- Отладка пета: `C:\Users\dmytr\hermes-pet\pet-pos.json` (координаты/состояние).
- Брокер: `systemctl --user restart hermes-pet-broker`.
- Подробности установки: `docs/overview.md` и `C:\Users\dmytr\hermes-pet\README.md`.
