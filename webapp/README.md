# webapp — Telegram Mini App (онлайн-запись)

React + TypeScript + Vite. Полное описание фичи, контракт API, хостинг и привязка в
BotFather — в корневом [`../MINIAPP.md`](../MINIAPP.md).

## Команды

```bash
npm install
npm run dev      # http://localhost:5173 (проксирует /api → http://localhost:8080)
npm run build    # → dist/ (FastAPI отдаёт эту папку в проде)
npm run preview  # предпросмотр прод-сборки
```

## Структура

```
src/
  main.tsx               # точка входа: initTelegram() + рендер
  App.tsx                # авторизация (initData), прогресс, переходы, BackButton
  telegram/webapp.ts     # типизированная обёртка над window.Telegram.WebApp
  api/
    types.ts             # типы = контракт бэкенда (api/schemas.py)
    client.ts            # fetch + Authorization: tma <initData>
  store/booking.ts       # zustand-стор мастера (7 шагов)
  hooks/
    useMainButton.ts     # нативная MainButton
    useBackButton.ts     # нативная BackButton
    useAsync.ts          # загрузка с loading/error/reload
  lib/
    format.ts            # форматирование дат/цен/группировка слотов
    validators.ts        # зеркало services/validators.py
  components/            # Progress, ContextCard, PageTransition, states (skeleton/empty/error)
  steps/                 # Service → Doctor → Date → Time → Patient → Confirm → Success
  styles.css             # дизайн-система на CSS-переменных темы Telegram
```

## Что реализовано из чек-листа

- `ready()` / `expand()`, тема через `themeParams` → CSS-переменные `--tg-theme-*`,
  тёмная/светлая авто.
- Управление цветами оболочки: header / background / bottom bar.
- Навигация «Назад» — только нативная `BackButton`.
- Основное действие — нативная `MainButton` (loading/disabled из темы).
- `HapticFeedback`: `selectionChanged` на выборе, `success`/`error` на результате.
- `disableVerticalSwipes()` на время мастера.
- `safeAreaInset` / `contentSafeAreaInset` → паддинги контента.
- Авторизация: `initData` → сервер валидирует хэш; `initDataUnsafe` только для префилла UI.
- Запись через `POST /api/appointments` (без `sendData()`); экран успеха + `close()`.
- Состояния на каждом экране: skeleton / empty / error+retry. Переходы — framer-motion.
```
