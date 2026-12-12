import type { ReactNode } from "react";
import {
  Activity,
  Disc3,
  History,
  Home,
  Library,
  ListVideo,
  Moon,
  Settings,
  Sliders,
  Sparkles,
  Sun,
} from "lucide-react";
import { PlayerRuntime } from "@/features/player";
import { QueueDrawer } from "@/features/queue";
import { useTheme } from "./ThemeProvider";

export type AppRoute =
  | "home"
  | "library"
  | "playlists"
  | "studio"
  | "inspector"
  | "history"
  | "settings";

interface NavItem {
  id: AppRoute;
  label: string;
  icon: typeof Home;
  mobilePrimary?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { id: "home", label: "Home", icon: Home, mobilePrimary: true },
  { id: "library", label: "Library", icon: Library, mobilePrimary: true },
  { id: "playlists", label: "Playlists", icon: ListVideo },
  { id: "studio", label: "Bridge Studio", icon: Sliders, mobilePrimary: true },
  { id: "inspector", label: "Inspector", icon: Activity },
  { id: "history", label: "Bridge History", icon: History, mobilePrimary: true },
  { id: "settings", label: "Settings", icon: Settings },
];

interface AppShellProps {
  activeRoute: AppRoute;
  onNavigate: (route: AppRoute) => void;
  onStartDemo?: () => void;
  isStartingDemo?: boolean;
  children: ReactNode;
}

export function AppShell({
  activeRoute,
  onNavigate,
  onStartDemo,
  isStartingDemo = false,
  children,
}: AppShellProps) {
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-neutral-50 dark:bg-neutral-950 text-neutral-900 dark:text-neutral-100">
      {/* Desktop Sidebar */}
      <aside
        aria-label="Primary navigation"
        className="hidden md:flex md:w-64 md:shrink-0 md:flex-col border-r border-neutral-200/80 dark:border-neutral-800/80 bg-white/80 dark:bg-neutral-950/95 px-4 py-6 pb-28"
      >
        <div className="flex items-center justify-between px-2 mb-6">
          <button
            type="button"
            onClick={() => onNavigate("home")}
            className="flex items-center gap-2.5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 rounded-lg"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-rose-500 to-fuchsia-600 text-white shadow-sm">
              <Disc3 className="h-5 w-5" />
            </div>
            <div>
              <span className="block text-lg font-bold tracking-tight leading-none">Bridge</span>
              <span className="block text-[10px] text-neutral-500 dark:text-neutral-400 mt-0.5">
                Seamless AI Transitions
              </span>
            </div>
          </button>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>

        {onStartDemo && (
          <button
            type="button"
            onClick={onStartDemo}
            disabled={isStartingDemo}
            className="mb-6 flex items-center justify-center gap-2 rounded-xl bg-rose-500 px-3.5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-rose-600 active:scale-[0.99] transition-all disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          >
            <Sparkles className="h-4 w-4" />
            <span>{isStartingDemo ? "Loading Demo..." : "One-Click Guest Demo"}</span>
          </button>
        )}

        <nav className="space-y-1 flex-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeRoute === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                aria-current={active ? "page" : undefined}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 ${
                  active
                    ? "bg-rose-500/10 text-rose-600 dark:bg-rose-500/15 dark:text-rose-400 font-semibold"
                    : "text-neutral-600 dark:text-neutral-400 hover:bg-neutral-100 dark:hover:bg-neutral-900 hover:text-neutral-900 dark:hover:text-neutral-100"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </aside>

      {/* Mobile Top Header */}
      <header className="flex md:hidden items-center justify-between border-b border-neutral-200 dark:border-neutral-800 bg-white/90 dark:bg-neutral-950/90 backdrop-blur-md px-4 py-3 sticky top-0 z-30">
        <button
          type="button"
          onClick={() => onNavigate("home")}
          className="flex items-center gap-2"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-rose-500 to-fuchsia-600 text-white">
            <Disc3 className="h-4 w-4" />
          </div>
          <span className="font-bold tracking-tight">Bridge</span>
        </button>

        <div className="flex items-center gap-2">
          {onStartDemo && (
            <button
              type="button"
              onClick={onStartDemo}
              disabled={isStartingDemo}
              className="inline-flex items-center gap-1 rounded-full bg-rose-500 px-3 py-1.5 text-xs font-semibold text-white"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{isStartingDemo ? "Loading..." : "Demo"}</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => onNavigate("inspector")}
            aria-label="Open Inspector"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-neutral-200 dark:border-neutral-800"
          >
            <Activity className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => onNavigate("settings")}
            aria-label="Open Settings"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-neutral-200 dark:border-neutral-800"
          >
            <Settings className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label="Toggle theme"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-neutral-200 dark:border-neutral-800"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 min-w-0 overflow-y-auto pb-36 md:pb-28">
        {/* Compact mobile secondary tabs */}
        <div className="flex md:hidden gap-1.5 overflow-x-auto border-b border-neutral-200 dark:border-neutral-800 px-4 py-2">
          {NAV_ITEMS.map((item) => {
            const active = activeRoute === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                  active
                    ? "bg-neutral-900 text-white dark:bg-white dark:text-neutral-950"
                    : "bg-neutral-100 dark:bg-neutral-900 text-neutral-600 dark:text-neutral-400"
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        {children}
      </main>

      {/* Persistent Global Playback & Queue */}
      <QueueDrawer />
      <PlayerRuntime />
    </div>
  );
}
