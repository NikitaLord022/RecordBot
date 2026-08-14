import { useEffect, useRef } from "react";
import { tg } from "../telegram/webapp";

/**
 * Нативная BackButton Telegram. Если visible=false — прячет. Никакой
 * собственной кнопки «назад» в контенте рисовать не нужно.
 */
export function useBackButton(visible: boolean, onClick: () => void): void {
  const handler = useRef(onClick);
  handler.current = onClick;

  useEffect(() => {
    const bb = tg?.BackButton;
    if (!bb) return;
    const cb = () => handler.current();
    bb.onClick(cb);
    return () => {
      bb.offClick(cb);
    };
  }, []);

  useEffect(() => {
    const bb = tg?.BackButton;
    if (!bb) return;
    if (visible) bb.show();
    else bb.hide();
  }, [visible]);

  useEffect(() => {
    return () => {
      tg?.BackButton?.hide();
    };
  }, []);
}
