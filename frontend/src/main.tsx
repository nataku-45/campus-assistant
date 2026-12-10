import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { applyEffects, readEffects, readTheme, setTheme } from "./lib/storage";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/calendar.css";
import "./styles/cards.css";
import "./styles/organizations.css";
import "./styles/admin.css";
import "./styles/readability.css";
import "./styles/winter.css";
import "./styles/light.css";
import "./styles/effects.css";

setTheme(readTheme());
applyEffects(readEffects());

const container = document.getElementById("root");
if (!container) throw new Error("Не найден корневой элемент #root");

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
