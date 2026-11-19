import "@fontsource-variable/plus-jakarta-sans";
import "./index.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import App from "./App";
import { applyTheme, getTheme } from "./lib/prefs";

const root = document.getElementById("root");
if (!root) throw new Error("Root element #root is missing");

applyTheme(getTheme());

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
