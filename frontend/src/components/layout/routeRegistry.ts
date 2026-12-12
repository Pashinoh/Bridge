import {
  Activity,
  Disc3,
  History,
  Home,
  Library,
  ListVideo,
  Settings as SettingsIcon,
  Sliders,
  Sparkles,
} from "lucide-react";

export type AppRoute =
  | "home"
  | "library"
  | "playlists"
  | "demo"
  | "player"
  | "studio"
  | "inspector"
  | "history"
  | "settings";

export interface RouteConfig {
  id: AppRoute;
  label: string;
  href: string;
  icon: typeof Home;
  hiddenInMobileHeader?: boolean;
}

export const ROUTES: Record<AppRoute, RouteConfig> = {
  home: { id: "home", label: "Home", href: "/", icon: Home },
  library: { id: "library", label: "Library", href: "/library", icon: Library },
  playlists: { id: "playlists", label: "Playlists", href: "/playlists", icon: ListVideo },
  demo: { id: "demo", label: "Demo", href: "/demo", icon: Sparkles },
  player: {
    id: "player",
    label: "Player",
    href: "/player",
    icon: Disc3,
    hiddenInMobileHeader: true,
  },
  studio: { id: "studio", label: "Bridge Studio", href: "/studio", icon: Sliders },
  inspector: { id: "inspector", label: "Inspector", href: "/inspector", icon: Activity },
  history: { id: "history", label: "Bridge History", href: "/history", icon: History },
  settings: { id: "settings", label: "Settings", href: "/settings", icon: SettingsIcon },
};

export const NAV_ITEMS = Object.values(ROUTES).filter((route) => !route.hiddenInMobileHeader);

/** Push the route onto the History API; the caller owns the React state update. */
export function navigateTo(route: AppRoute): void {
  const href = ROUTES[route]?.href;
  if (!href || href === window.location.pathname) return;
  window.history.pushState({}, "", href);
}

export function parseRouteFromUrl(pathname: string): AppRoute {
  const normalized = pathname.replace(/#.*$/, "").split("?")[0].replace(/\/+$/, "");
  if (normalized === "" || normalized === "/") return "home";
  const withoutLeading = normalized.replace(/^\//, "");
  for (const route of Object.values(ROUTES)) {
    const routePath = route.href.replace(/^\//, "");
    if (withoutLeading === routePath) return route.id;
  }
  return "home";
}
