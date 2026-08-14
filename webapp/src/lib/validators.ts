// Зеркало services/validators.py — чтобы ловить ошибку до запроса на сервер.

export function isValidName(raw: string): boolean {
  const s = raw.trim();
  return s.length >= 2 && s.length <= 60;
}

/** Возвращает нормализованный телефон или null. */
export function normalizePhone(raw: string): string | null {
  if (!raw) return null;
  const digits = raw.replace(/\D/g, "");
  if (digits.length === 11 && (digits[0] === "7" || digits[0] === "8")) {
    return "+7" + digits.slice(1);
  }
  if (digits.length === 10) return "+7" + digits;
  if (digits.length >= 7 && digits.length <= 15) return "+" + digits;
  return null;
}
