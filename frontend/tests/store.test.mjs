import assert from "node:assert/strict";
import test from "node:test";
import { usePlayerFeatureStore } from "../src/stores/usePlayerFeatureStore.ts";

test("feature store keeps its original public shape", () => {
  const state = usePlayerFeatureStore.getState();
  assert.equal(typeof state.setQueueOpen, "function");
  assert.equal(typeof state.setFullScreenOpen, "function");
  assert.equal(typeof state.setBridgeParams, "function");
  assert.equal(typeof state.clearError, "function");
  assert.equal(
    Object.prototype.hasOwnProperty.call(state, "buildShuffleOrder"),
    false,
    "playback rules must not be exposed through the feature store",
  );
  assert.equal(
    Object.prototype.hasOwnProperty.call(state, "classifySeekIntent"),
    false,
    "playback rules must not be exposed through the feature store",
  );
});

test("feature store defaults and actions behave as before", () => {
  const initial = usePlayerFeatureStore.getState();
  assert.deepEqual(initial.bridgeParams, {
    duration_seconds: 12,
    style: "ambient",
    energy_direction: "stable",
    instruments: ["piano", "pad"],
  });
  assert.equal(initial.volume, 0.85);
  assert.equal(initial.muted, false);
  assert.equal(initial.queueOpen, false);
  assert.equal(initial.fullScreenOpen, false);
  assert.equal(initial.errorMessage, null);

  usePlayerFeatureStore.getState().setBridgeParams({ style: "piano" });
  assert.deepEqual(usePlayerFeatureStore.getState().bridgeParams, {
    duration_seconds: 12,
    style: "piano",
    energy_direction: "stable",
    instruments: ["piano", "pad"],
  });

  usePlayerFeatureStore.getState().setQueueOpen(true);
  assert.equal(usePlayerFeatureStore.getState().queueOpen, true);

  usePlayerFeatureStore.setState({ errorMessage: "boom" });
  usePlayerFeatureStore.getState().clearError();
  assert.equal(usePlayerFeatureStore.getState().errorMessage, null);

  usePlayerFeatureStore.getState().setBridgeParams({
    duration_seconds: 12,
    style: "ambient",
    energy_direction: "stable",
    instruments: ["piano", "pad"],
  });
  usePlayerFeatureStore.getState().setQueueOpen(false);
});
