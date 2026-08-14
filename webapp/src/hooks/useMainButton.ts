import { useEffect, useRef } from "react";
import { tg } from "../telegram/webapp";

interface MainButtonOptions {
  text: string;
  visible?: boolean;
  enabled?: boolean;
  loading?: boolean;
  onClick: () => void;
}

/**
 * Управляет нативной MainButton. Цвет берётся из темы Telegram автоматически
 * (button_color / button_text_color), поэтому не задаём его вручную.
 */
export function useMainButton({
  text,
  visible = true,
  enabled = true,
  loading = false,
  onClick,
}: MainButtonOptions): void {
  // Держим актуальный onClick в ref, чтобы не переподписываться на каждый рендер.
  const handler = useRef(onClick);
  handler.current = onClick;

  useEffect(() => {
    const mb = tg?.MainButton;
    if (!mb) return;
    const cb = () => handler.current();
    mb.onClick(cb);
    return () => {
      mb.offClick(cb);
    };
  }, []);

  useEffect(() => {
    const mb = tg?.MainButton;
    if (!mb) return;
    mb.setText(text);

    if (!visible) {
      mb.hide();
      return;
    }
    mb.show();

    if (loading) {
      mb.showProgress(true);
    } else {
      mb.hideProgress();
    }

    if (enabled && !loading) {
      mb.enable();
    } else {
      mb.disable();
    }
  }, [text, visible, enabled, loading]);

  // Прячем кнопку при размонтировании экрана.
  useEffect(() => {
    return () => {
      tg?.MainButton?.hide();
      tg?.MainButton?.hideProgress();
    };
  }, []);
}
