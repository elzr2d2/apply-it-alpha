// Minimal dependency-free hash router. Routes: #/ (board), #/intake, #/profile, #/job/<id>.
import { useEffect, useState } from "react";

export type Route =
  | { name: "board" }
  | { name: "intake" }
  | { name: "profile" }
  | { name: "job"; id: string };

export function parse(): Route {
  const h = window.location.hash.replace(/^#/, "") || "/";
  if (h.startsWith("/job/")) return { name: "job", id: decodeURIComponent(h.slice(5)) };
  if (h.startsWith("/intake")) return { name: "intake" };
  if (h.startsWith("/profile")) return { name: "profile" };
  return { name: "board" };
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(parse());
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export function navigate(to: string): void {
  window.location.hash = to;
}
