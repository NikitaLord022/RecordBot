import "@telegram-apps/telegram-ui/dist/styles.css";
import "./styles.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { initTelegram } from "./telegram/webapp";

// Инициализация оболочки Telegram до первого рендера: ready/expand, тема,
// safe-area, защита от свайпа.
initTelegram();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
