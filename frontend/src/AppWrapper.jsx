import { useState, useEffect } from "react";
import App from "./App.jsx";
import Documents from "./pages/Documents.jsx";

const NAV_STYLE = {
  position: "fixed",
  top: 0,
  right: 0,
  zIndex: 1000,
  display: "flex",
  gap: 4,
  padding: "8px 12px",
  background: "rgba(16,19,28,.92)",
  borderBottom: "1px solid #1c2030",
  borderLeft: "1px solid #1c2030",
  borderBottomLeftRadius: 10,
};

const LINK_BASE = {
  padding: "5px 14px",
  borderRadius: 6,
  fontSize: 12,
  fontWeight: 600,
  fontFamily: "'DM Sans', sans-serif",
  cursor: "pointer",
  border: "none",
  textDecoration: "none",
  display: "inline-block",
};

export default function AppWrapper() {
  const [page, setPage] = useState(
    window.location.pathname === "/documents" ? "documents" : "app"
  );

  useEffect(() => {
    const onPop = () => {
      setPage(window.location.pathname === "/documents" ? "documents" : "app");
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = (path) => {
    window.history.pushState({}, "", path);
    setPage(path === "/documents" ? "documents" : "app");
  };

  return (
    <>
      <nav style={NAV_STYLE}>
        <button
          onClick={() => navigate("/")}
          style={{
            ...LINK_BASE,
            background: page === "app" ? "#4f7ef7" : "transparent",
            color: page === "app" ? "#fff" : "#556",
          }}
        >
          ⚡ Copilot
        </button>
        <button
          onClick={() => navigate("/documents")}
          style={{
            ...LINK_BASE,
            background: page === "documents" ? "#4f7ef7" : "transparent",
            color: page === "documents" ? "#fff" : "#556",
          }}
        >
          📄 Documents
        </button>
      </nav>

      {page === "documents" ? <Documents /> : <App />}
    </>
  );
}
