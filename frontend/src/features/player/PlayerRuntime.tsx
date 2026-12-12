import { useEffect } from "react";
import { FullScreenNowPlaying } from "./FullScreenNowPlaying";
import { NowPlayingBar } from "./NowPlayingBar";
import { playbackController } from "./playerController";
import { usePlayerFeatureStore } from "@/stores/usePlayerFeatureStore";

/**
 * Mounts the persistent Dual-Deck Web Audio runtime, global keyboard shortcuts,
 * bottom Now Playing bar, and expandable Full-Screen Now Playing view.
 */
export function PlayerRuntime() {
  useEffect(() => {
    const unmount = playbackController.mount();

    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }

      if (event.code === "Space") {
        event.preventDefault();
        void playbackController.togglePlayPause();
      } else if (event.key === "ArrowRight" && event.shiftKey) {
        event.preventDefault();
        playbackController.manualNext();
      } else if (event.key === "ArrowLeft" && event.shiftKey) {
        event.preventDefault();
        playbackController.manualPrevious();
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        const cur = usePlayerFeatureStore.getState().currentTimeSeconds;
        playbackController.seekTo(cur + 5);
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        const cur = usePlayerFeatureStore.getState().currentTimeSeconds;
        playbackController.seekTo(Math.max(0, cur - 5));
      } else if (event.key.toLowerCase() === "m") {
        playbackController.toggleMute();
      } else if (event.key.toLowerCase() === "q") {
        const current = usePlayerFeatureStore.getState().queueOpen;
        usePlayerFeatureStore.getState().setQueueOpen(!current);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      unmount();
    };
  }, []);

  return (
    <>
      <NowPlayingBar />
      <FullScreenNowPlaying />
    </>
  );
}
