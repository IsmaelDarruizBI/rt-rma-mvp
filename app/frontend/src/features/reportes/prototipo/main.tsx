/**
 * Entrada del PROTOTIPO REQ022 (`prototipo-reportes.html`). Solo local, con
 * datos ficticios: no llama a la API ni requiere sesión.
 */

import React from "react";
import ReactDOM from "react-dom/client";

import "../../../styles.css";
import "./prototipo.css";
import { PrototipoDashboard } from "./PrototipoDashboard";

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <PrototipoDashboard />
  </React.StrictMode>,
);
