import React from "react";
import { createRoot } from "react-dom/client";
import { ToastContainer } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { AccessGate } from "./presentation/access/AccessGate";
import { App } from "./presentation/care/App";
import "./style.css";

createRoot(document.getElementById("root")!).render(
  <>
    <ToastContainer
      position="bottom-right"
      autoClose={8000}
      closeOnClick={false}
      newestOnTop
      pauseOnHover
      theme="light"
    />
    <AccessGate>{(expired) => <App expired={expired} />}</AccessGate>
  </>,
);
