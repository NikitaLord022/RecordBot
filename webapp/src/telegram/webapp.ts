/**
 * Типизированная обёртка над официальным window.Telegram.WebApp.
 *
 * Почему так, а не «голый» @telegram-apps/sdk-react: глобальный WebApp —
 * самый стабильный и полно документированный способ управлять оболочкой
 * (MainButton/BackButton/HapticFeedback/тема/safe area) во всех версиях клиента.
 * UI-компоненты при этом берём из @telegram-apps/telegram-ui.
 */

type ThemeParams = Record<string, string>;

interface HapticFeedback {
  impactOccurred(style: "light" | "medium" | "heavy" | "rigid" | "soft"): void;
  notificationOccurred(type: "error" | "success" | "warning"): void;
  selectionChanged(): void;
}

interface BottomButton {
  text: string;
  isVisible: boolean;
  isActive: boolean;
  isProgressVisible: boolean;
  setText(text: string): BottomButton;
  show(): BottomButton;
  hide(): BottomButton;
  enable(): BottomButton;
  disable(): BottomButton;
  showProgress(leaveActive?: boolean): BottomButton;
  hideProgress(): BottomButton;
  setParams(params: {
    text?: string;
    color?: string;
    text_color?: string;
    is_active?: boolean;
    is_visible?: boolean;
  }): BottomButton;
  onClick(cb: () => void): BottomButton;
  offClick(cb: () => void): BottomButton;
}

interface BackButton {
  isVisible: boolean;
  show(): BackButton;
  hide(): BackButton;
  onClick(cb: () => void): BackButton;
  offClick(cb: () => void): BackButton;
}

interface SafeAreaInset {
  top: number;
  bottom: number;
  left: number;
  right: number;
}

export interface TelegramWebApp {
  initData: string;
  initDataUnsafe: {
    user?: {
      id: number;
      first_name?: string;
      last_name?: string;
      username?: string;
      language_code?: string;
      is_premium?: boolean;
    };
  };
  version: string;
  platform: string;
  colorScheme: "light" | "dark";
  themeParams: ThemeParams;
  isExpanded: boolean;
  viewportHeight: number;
  viewportStableHeight: number;
  safeAreaInset?: SafeAreaInset;
  contentSafeAreaInset?: SafeAreaInset;
  headerColor: string;
  backgroundColor: string;
  MainButton: BottomButton;
  SecondaryButton: BottomButton;
  BackButton: BackButton;
  HapticFeedback: HapticFeedback;
  ready(): void;
  expand(): void;
  close(): void;
  enableClosingConfirmation(): void;
  disableVerticalSwipes?(): void;
  enableVerticalSwipes?(): void;
  setHeaderColor(color: string): void;
  setBackgroundColor(color: string): void;
  setBottomBarColor?(color: string): void;
  onEvent(event: string, cb: () => void): void;
  offEvent(event: string, cb: () => void): void;
  isVersionAtLeast(version: string): boolean;
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

export const tg: TelegramWebApp | undefined = window.Telegram?.WebApp;

/** Запущены ли мы реально внутри Telegram (а не в браузере для отладки). */
export const isTelegram = Boolean(tg && tg.initData);

/** Безопасный haptic — не падает вне Telegram. */
export const haptic = {
  selection() {
    tg?.HapticFeedback?.selectionChanged();
  },
  impact(style: "light" | "medium" | "heavy" = "light") {
    tg?.HapticFeedback?.impactOccurred(style);
  },
  success() {
    tg?.HapticFeedback?.notificationOccurred("success");
  },
  error() {
    tg?.HapticFeedback?.notificationOccurred("error");
  },
};

/**
 * Инициализация оболочки: ready/expand, цвета из темы, защита от свайпа,
 * проброс тем-параметров и safe-area в CSS-переменные.
 */
export function initTelegram(): void {
  if (!tg) return;
  tg.ready();
  tg.expand();

  applyTheme();
  // Цвета оболочки — из текущей темы.
  const bg = tg.themeParams.secondary_bg_color || tg.themeParams.bg_color;
  try {
    tg.setHeaderColor(tg.themeParams.bg_color ? "bg_color" : "#ffffff");
    if (bg) tg.setBackgroundColor(bg);
    tg.setBottomBarColor?.(tg.themeParams.bg_color || bg || "#ffffff");
  } catch {
    /* старые клиенты — игнорируем */
  }

  // Чтобы свайп вниз во время скролла слотов не закрывал приложение.
  try {
    tg.disableVerticalSwipes?.();
  } catch {
    /* not supported */
  }

  applySafeArea();
  tg.onEvent("themeChanged", applyTheme);
  tg.onEvent("safeAreaChanged", applySafeArea);
  tg.onEvent("contentSafeAreaChanged", applySafeArea);
  tg.onEvent("viewportChanged", applySafeArea);
}

function applyTheme(): void {
  if (!tg) return;
  const root = document.documentElement;
  for (const [key, value] of Object.entries(tg.themeParams)) {
    root.style.setProperty(`--tg-theme-${key.replace(/_/g, "-")}`, value);
  }
  root.dataset.colorScheme = tg.colorScheme;
}

function applySafeArea(): void {
  if (!tg) return;
  const root = document.documentElement;
  const sa = tg.safeAreaInset ?? { top: 0, bottom: 0, left: 0, right: 0 };
  const csa = tg.contentSafeAreaInset ?? { top: 0, bottom: 0, left: 0, right: 0 };
  root.style.setProperty("--safe-top", `${sa.top + csa.top}px`);
  root.style.setProperty("--safe-bottom", `${sa.bottom + csa.bottom}px`);
  root.style.setProperty("--safe-left", `${sa.left + csa.left}px`);
  root.style.setProperty("--safe-right", `${sa.right + csa.right}px`);
}
