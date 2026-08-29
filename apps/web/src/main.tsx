import React from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import "./styles.css";
import "./features/professional/professional.css";
import "./features/institutional/institutional.css";
import "./features/market/market.css";

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error("Root element not found");
}

createRoot(rootElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
