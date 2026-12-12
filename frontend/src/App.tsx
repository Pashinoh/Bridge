import { useMemo, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Moon, Settings as SettingsIcon, Sun } from "lucide-react";
import { AppShell, ThemeProvider, useTheme, type AppRoute, parseRouteFromUrl, navigateTo } from "@/components/layout";
import { HomeView, fetchGuestDemo } from "@/features/demo";
import { BridgeHistoryView } from "@/features/history";
import { TransitionInspector } from "@/features/inspector";
import { LibraryView, PlaylistsView, listTracks } from "@/features/library";
import { playbackController } from "@/features/player";
import { FullScreenNowPlaying } from "@/features/player/FullScreenNowPlaying";
import { usePlayerStore } from "@/stores/usePlayerStore";
import { usePlayerFeatureStore } from "@/stores/usePlayerFeatureStore";
import { BridgeStudio } from "@/features/studio";
import type { Track } from "@/types/contracts";

function SettingsView() {
  const { theme, toggleTheme } = useTheme();
  const { autoplay, setAutoplay } = usePlayerStore();
  const { bridgeParams, setBridgeParams } = usePlayerFeatureStore();

  return (
    <section className="mx-auto w-full max-w-3xl space-y-6 p-4 md:p-8">
      <header className="space-y-1">
        <div className="flex items-center gap-2">
          <SettingsIcon className="h-5 w-5 text-rose-500" />
          <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        </div>
        <p className="text-sm text-neutral-500 dark:text-neutral-400">
          Appearance, playback automation, and default transition parameters.
        </p>
      </header>

      <div className="space-y-3 rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-5 text-sm">
        <div className="flex items-center justify-between py-2 border-b border-neutral-200 dark:border-neutral-800">
          <div>
            <p className="font-semibold">Theme</p>
            <p className="text-xs text-neutral-500">Switch between Dark and Light appearance</p>
          </div>
          <button
            type="button"
            onClick={toggleTheme}
            className="inline-flex items-center gap-2 rounded-xl border border-neutral-300 dark:border-neutral-700 px-3.5 py-2 text-xs font-semibold"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            <span className="capitalize">{theme}</span>
          </button>
        </div>

        <div className="flex items-center justify-between py-2 border-b border-neutral-200 dark:border-neutral-800">
          <div>
            <p className="font-semibold">Autoplay & Automatic Bridges</p>
            <p className="text-xs text-neutral-500">
              When OFF, playback stops at the end of Song A without triggering a Bridge.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setAutoplay(!autoplay)}
            className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
              autoplay ? "bg-rose-500 text-white" : "border border-neutral-300 dark:border-neutral-700"
            }`}
          >
            {autoplay ? "Enabled" : "Disabled"}
          </button>
        </div>

        <div className="flex items-center justify-between py-2">
          <div>
            <p className="font-semibold">Default Bridge Duration</p>
            <p className="text-xs text-neutral-500">Applied to eager background transition preparation</p>
          </div>
          <select
            value={bridgeParams.duration_seconds}
            onChange={(e) =>
              setBridgeParams({ duration_seconds: Number(e.target.value) as 8 | 12 | 16 | 20 })
            }
            className="rounded-xl border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-1.5 text-xs font-semibold"
          >
            {([8, 12, 16, 20] as const).map((sec) => (
              <option key={sec} value={sec} className="bg-white dark:bg-neutral-900">
                {sec} seconds
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="rounded-2xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900/60 p-5 text-xs text-neutral-500 dark:text-neutral-400 space-y-1.5">
        <p className="font-semibold text-neutral-900 dark:text-neutral-100">Keyboard Shortcuts</p>
        <p>Space: Play / Pause • Left / Right Arrow: Seek ±5s • Shift + Left / Right: Previous / Next (bypasses Bridge) • M: Mute • Q: Toggle Queue</p>
      </div>
    </section>
  );
}

function PlayerView() {
  return (
    <div className="mx-auto w-full max-w-5xl p-4 md:p-8">
      <FullScreenNowPlaying />
    </div>
  );
}

export function App() {
  const queryClient = useQueryClient();
  const [route, setRoute] = useState<AppRoute>(() => parseRouteFromUrl(window.location.pathname));
  const [demoError, setDemoError] = useState<string | null>(null);

  // Sync with browser history changes
  useEffect(() => {
    const handlePopState = () => {
      setRoute(parseRouteFromUrl(window.location.pathname));
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const navigate = (newRoute: AppRoute) => {
    navigateTo(newRoute);
    setRoute(newRoute);
  };

  const tracksQuery = useQuery({
    queryKey: ["library-tracks", { sort: "recent" }],
    queryFn: () => listTracks({ sort: "recent", limit: 100 }),
  });

  const demoMutation = useMutation({
    mutationFn: fetchGuestDemo,
    onSuccess: (demo) => {
      setDemoError(null);
      if (demo.tracks.length > 0) {
        const alreadyOnFirstTrack = usePlayerStore.getState().currentTrack?.id === demo.tracks[0]?.id;
        usePlayerStore.getState().setQueue(demo.tracks, 0);
        if (!alreadyOnFirstTrack && demo.tracks[0]) {
          playbackController.activateTrackImmediately(demo.tracks[0]);
        }
      }
      void queryClient.invalidateQueries({ queryKey: ["library-tracks"] });
      void queryClient.invalidateQueries({ queryKey: ["library-playlists"] });
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-assets"] });
      void queryClient.invalidateQueries({ queryKey: ["bridge-history-jobs"] });
    },
    onError: (err) => {
      setDemoError(err instanceof Error ? err.message : "Could not start the Guest Demo.");
    },
  });

  const trackLookup = useMemo(() => {
    const map: Record<string, Track> = {};
    for (const track of tracksQuery.data ?? []) {
      map[track.id] = track;
    }
    return map;
  }, [tracksQuery.data]);

  return (
    <ThemeProvider>
      <AppShell
        activeRoute={route}
        onNavigate={navigate}
        onStartDemo={() => demoMutation.mutate()}
        isStartingDemo={demoMutation.isPending}
      >
        {route === "home" && (
          <HomeView
            onStartDemo={() => demoMutation.mutate()}
            isStartingDemo={demoMutation.isPending}
            demoBannerError={demoError}
            onNavigateToLibrary={() => navigate("library")}
            onNavigateToPlaylists={() => navigate("playlists")}
          />
        )}
        {route === "library" && <LibraryView />}
        {route === "playlists" && <PlaylistsView />}
        {route === "demo" && (
          <HomeView
            onStartDemo={() => demoMutation.mutate()}
            isStartingDemo={demoMutation.isPending}
            demoBannerError={demoError}
            onNavigateToLibrary={() => navigate("library")}
            onNavigateToPlaylists={() => navigate("playlists")}
          />
        )}
        {route === "player" && <PlayerView />}
        {route === "studio" && (
          <div className="mx-auto w-full max-w-5xl p-4 md:p-8">
            <BridgeStudio availableTracks={tracksQuery.data ?? []} />
          </div>
        )}
        {route === "inspector" && (
          <div className="mx-auto w-full max-w-5xl p-4 md:p-8">
            <TransitionInspector />
          </div>
        )}
        {route === "history" && <BridgeHistoryView trackLookup={trackLookup} />}
        {route === "settings" && <SettingsView />}
      </AppShell>
    </ThemeProvider>
  );
}

export default App;
