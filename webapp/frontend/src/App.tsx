import { useEffect, useRef, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { api } from "./api";
import { navigate, useRoute } from "./router";
import logoMark from "./assets/logo-mark.png";
import { BoardPage } from "./pages/BoardPage";
import { IntakePage } from "./pages/IntakePage";
import { ProfilePage } from "./pages/ProfilePage";
import { ReviewPage } from "./pages/ReviewPage";

function currentTheme(): "light" | "dark" {
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

export function App() {
  const route = useRoute();
  const [health, setHealth] = useState<{ live: boolean; data_root: string } | null>(null);
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); }, []);

  const [theme, setTheme] = useState<"light" | "dark">(currentTheme);
  const toggleTheme = () => {
    const next = theme === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("applyit-theme", next);
    setTheme(next);
  };

  // Keep --header-h current so the sticky review sidebar clears the header even when the
  // header's flex-wrap makes it taller than one row (app.css .review-side).
  const headerRef = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const el = headerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => {
      document.documentElement.style.setProperty("--header-h", `${el.offsetHeight}px`);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const mainRef = useRef<HTMLElement | null>(null);
  const isFirstRouteRef = useRef(true);
  useEffect(() => {
    if (isFirstRouteRef.current) {
      isFirstRouteRef.current = false;
      return;
    }
    mainRef.current?.focus();
  }, [route]);

  const tab = (name: string, label: string, to: string) => (
    <a
      className={`tab ${route.name === name ? "active" : ""}`}
      aria-current={route.name === name ? "page" : undefined}
      href={`#${to}`}
    >
      {label}
    </a>
  );

  return (
    <div className="app">
      <header className="app-header" ref={headerRef}>
        <a className="brand" href="#/">
          <img className="brand-mark" src={logoMark} alt="" width={28} height={28} />
          <h1 className="brand-name">apply-it</h1>
        </a>
        <nav className="nav">
          {tab("board", "Board", "/")}
          {tab("intake", "Intake", "/intake")}
          {tab("profile", "Profile", "/profile")}
        </nav>
        <span className="spacer" />
        <span
          className="chip chip-guardrail"
          title="apply-it never submits applications automatically; every submission is a human action."
        >
          Drafts only — never submits
        </span>
        {health && (
          <span className="chip" title={`data root: ${health.data_root}`}>
            {health.live ? "live" : "demo"}
          </span>
        )}
        <button
          className="btn btn-ghost btn-icon"
          onClick={toggleTheme}
          aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
        >
          {theme === "light" ? <Moon size={17} aria-hidden /> : <Sun size={17} aria-hidden />}
        </button>
      </header>
      <main className="main" ref={mainRef} tabIndex={-1}>
        {route.name === "board" && <BoardPage onOpen={(id) => navigate(`/job/${encodeURIComponent(id)}`)} />}
        {route.name === "intake" && <IntakePage onOpen={(id) => navigate(`/job/${encodeURIComponent(id)}`)} />}
        {route.name === "profile" && <ProfilePage />}
        {route.name === "job" && <ReviewPage jobId={route.id} onBack={() => navigate("/")} />}
      </main>
    </div>
  );
}
