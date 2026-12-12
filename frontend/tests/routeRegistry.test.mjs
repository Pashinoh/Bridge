import assert from "node:assert/strict";
import test from "node:test";
import {
  ROUTES,
  NAV_ITEMS,
  parseRouteFromUrl,
} from "../src/components/layout/routeRegistry.ts";

test("ROUTES contains all 8 loadable routes plus settings", () => {
  const expectedRouteIds = [
    "home",
    "library", 
    "playlists",
    "demo",
    "player",
    "studio",
    "inspector",
    "history",
    "settings",
  ];
  
  for (const routeId of expectedRouteIds) {
    assert.ok(ROUTES[routeId], `Route '${routeId}' should exist in ROUTES`);
  }
  
  // Verify exact count
  const routeIds = Object.keys(ROUTES);
  assert.equal(routeIds.length, 9, "Should have 9 routes total (8 loadable + settings)");
});

test("ROUTES entries have correct href values", () => {
  assert.equal(ROUTES.home.href, "/");
  assert.equal(ROUTES.library.href, "/library");
  assert.equal(ROUTES.playlists.href, "/playlists");
  assert.equal(ROUTES.demo.href, "/demo");
  assert.equal(ROUTES.player.href, "/player");
  assert.equal(ROUTES.studio.href, "/studio");
  assert.equal(ROUTES.inspector.href, "/inspector");
  assert.equal(ROUTES.history.href, "/history");
  assert.equal(ROUTES.settings.href, "/settings");
});

test("parseRouteFromUrl handles all routes correctly", () => {
  // Exact route matches
  assert.equal(parseRouteFromUrl("/"), "home");
  assert.equal(parseRouteFromUrl("/library"), "library");
  assert.equal(parseRouteFromUrl("/playlists"), "playlists");
  assert.equal(parseRouteFromUrl("/demo"), "demo");
  assert.equal(parseRouteFromUrl("/player"), "player");
  assert.equal(parseRouteFromUrl("/studio"), "studio");
  assert.equal(parseRouteFromUrl("/inspector"), "inspector");
  assert.equal(parseRouteFromUrl("/history"), "history");
  assert.equal(parseRouteFromUrl("/settings"), "settings");
  
  // Unknown paths fall back to home
  assert.equal(parseRouteFromUrl("/unknown"), "home");
  assert.equal(parseRouteFromUrl("/anything/else"), "home");
  assert.equal(parseRouteFromUrl(""), "home");
  
  // URLs with query strings or hashes normalize correctly
  assert.equal(parseRouteFromUrl("/?foo=bar"), "home");
  assert.equal(parseRouteFromUrl("/#section"), "home");
  assert.equal(parseRouteFromUrl("/library?sort=name"), "library");
});

test("NAV_ITEMS excludes hidden routes", () => {
  // Player should be hidden from mobile header
  const hiddenRoute = NAV_ITEMS.find(r => r.id === "player");
  assert.equal(hiddenRoute, undefined, "Player should not be in NAV_ITEMS");
  
  // All other routes should be included
  const navIds = NAV_ITEMS.map(r => r.id);
  assert.ok(navIds.includes("home"), "home should be in NAV_ITEMS");
  assert.ok(navIds.includes("library"), "library should be in NAV_ITEMS");
  assert.ok(navIds.includes("playlists"), "playlists should be in NAV_ITEMS");
  assert.ok(navIds.includes("demo"), "demo should be in NAV_ITEMS");
  assert.ok(navIds.includes("studio"), "studio should be in NAV_ITEMS");
  assert.ok(navIds.includes("inspector"), "inspector should be in NAV_ITEMS");
  assert.ok(navIds.includes("history"), "history should be in NAV_ITEMS");
  assert.ok(navIds.includes("settings"), "settings should be in NAV_ITEMS");
});

test("Route labels are human-readable", () => {
  assert.equal(ROUTES.home.label, "Home");
  assert.equal(ROUTES.library.label, "Library");
  assert.equal(ROUTES.playlists.label, "Playlists");
  assert.equal(ROUTES.demo.label, "Demo");
  assert.equal(ROUTES.player.label, "Player");
  assert.equal(ROUTES.studio.label, "Bridge Studio");
  assert.equal(ROUTES.inspector.label, "Inspector");
  assert.equal(ROUTES.history.label, "Bridge History");
  assert.equal(ROUTES.settings.label, "Settings");
});
