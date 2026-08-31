import React from "react";
import { createRoot } from "react-dom/client";

import "@fontsource/outfit/400.css";
import "@fontsource/outfit/500.css";
import "@fontsource/outfit/600.css";
import "@fontsource/outfit/700.css";

import App from "./App";
import "./styles.css";
import "./features/professional/professional.css";
import "./features/institutional/institutional.css";
import "./features/market/market.css";
import "./features/public/public.css";

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error("Root element not found");
}

createRoot(rootElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
