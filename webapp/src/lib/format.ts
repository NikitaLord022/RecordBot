const MONTHS = [
  "января", "февраля", "марта", "апреля", "мая", "июня",
  "июля", "августа", "сентября", "октября", "ноября", "декабря",
];

const MONTHS_NOM = [
  "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
  "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
];

/** "2026-06-12" → "12 июня". */
export function formatDayMonth(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

/** "2026-06-12" → "Пт, 12 июня". */
export function formatFullDate(iso: string, weekday: string): string {
  return `${weekday}, ${formatDayMonth(iso)}`;
}

/** "2026-06-12" → "Июнь 2026". */
export function formatMonthYear(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return `${MONTHS_NOM[d.getMonth()]} ${d.getFullYear()}`;
}

export function dayNumber(iso: string): number {
  return new Date(iso + "T00:00:00").getDate();
}

export function formatPrice(price: number | null): string {
  if (price == null) return "";
  return `${price.toLocaleString("ru-RU")} ₽`;
}

export function formatDuration(min: number): string {
  if (min < 60) return `${min} мин`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h} ч ${m} мин` : `${h} ч`;
}

/** Группировка слотов по времени суток. */
export type DayPart = "morning" | "afternoon" | "evening";

export function dayPart(time: string): DayPart {
  const hh = parseInt(time.slice(0, 2), 10);
  if (hh < 12) return "morning";
  if (hh < 17) return "afternoon";
  return "evening";
}

export const DAY_PART_TITLE: Record<DayPart, string> = {
  morning: "Утро",
  afternoon: "День",
  evening: "Вечер",
};
