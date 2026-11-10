import React from "react";
import ReactDOM from "react-dom/client";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "@fontsource/newsreader/400.css";
import "@fontsource/newsreader/400-italic.css";
import "@fontsource/newsreader/500.css";
import "@fontsource/newsreader/600.css";
import "@fontsource/newsreader/700.css";
import App from "./App";
import ErrorBoundary from "./ErrorBoundary";
import "./styles.css";
import "./styles-responsive.css";
import "./styles-workspace.css";
import "./styles-product.css";
import "./styles-shell.css";
import "./styles-articles.css";
import "./styles-surfaces.css";
import "./styles-home.css";
import "./styles-login.css";
import "./styles-roles.css";
import "./styles-editorial.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>,
);
