// Blood Studio — 3-pane dark-mode IDE controller (vanilla ES module, 100% offline).

import { createStudioHost, buildSceneJson } from "./studio-host.js";

// Direct numeric bridge keys matching Wasm studio_set_param / studio_trigger.
export const PARAM = {
  VIEW: 1,
  CHECK: 2,
  MOTION: 3,
  WALK_IDX: 4,
  SPEED: 5,
  ARM_POSTURE: 6,
  ARM_SPACE: 7,
  ARM_SWING: 8,
  PAUSED: 9,
  SCALE_REF: 10,
  BACKDROP: 11,
  SEEK: 12,
  LOOP: 13,
  GROUND: 14,
  AZIMUTH: 15,
  ELEVATION: 16,
  DISTANCE: 17,
  ORTHO: 18,
};

export const CMD = {
  HIT: 1,
  RESET_CAMERA: 2,
  RESET_PARAMS: 3,
};

const VIEW_KEYS = ["studio_3_4", "in_game_iso", "side", "front"];
const VIEW_LABELS = ["Studio 3/4", "Isometric", "Side", "Front"];

const CHECK_KEYS = ["color", "values", "silhouette"];
const CHECK_LABELS = ["Color", "Values", "Silhouette"];

const MOTION_KEYS = ["treadmill", "track"];
const MOTION_LABELS = ["In place", "Travel preview"];

const WALK_KEYS = ["shuffle", "natural", "heroic", "heavy", "stalk", "idle"];
const WALK_LABELS = ["Shuffle", "Natural", "Heroic", "Heavy", "Stalk", "Idle"];

const POSTURE_KEYS = ["relaxed", "brute", "zombie", "guard", "native"];
const POSTURE_LABELS = ["Relaxed", "Brute", "Zombie", "Guard", "Native"];

const BACKDROP_LABELS = ["Mid", "Light", "Dark"];

const TEXT_ENCODER = new TextEncoder();
const MAX_GLB_CACHE = 16;
const MAX_DROP_FILES = 64;


/**
 * Pure helper producing the Copy for Agent payload (summary + blood3d.studio_recipe.v1 JSON).
 * Safe to import and unit-test in Node without DOM globals.
 */
export function formatAgentRecipe(state, asset, game = {}) {
  const rig = asset?.rig || "static";
  const isHumanoid = rig === "humanoid";
  const isCustom = (rig === "custom" || rig === "rigid") && asset.clips?.length > 0;
  const name = asset?.name || asset?.id || "Asset";
  const project = asset?.project || "";
  const speedNum = Number((state?.speed ?? 1.0).toFixed(2));
  const walkIdx = Number.isInteger(state?.walk_idx) ? state.walk_idx : 1;
  const nativeClip = typeof state?.native_clip === "string" && state.native_clip ? state.native_clip : "";
  const walkKey = isHumanoid
    ? nativeClip || WALK_KEYS[walkIdx] || "natural"
    : isCustom
      ? nativeClip || asset.clips[0]
      : null;
  const walkLabel = isHumanoid
    ? nativeClip || WALK_LABELS[walkIdx] || "Natural"
    : isCustom
      ? nativeClip || asset?.clips?.[0] || "clip_0"
      : "Static";
  const motionKey = !walkKey || state.renderer === "F3D" ? null : MOTION_KEYS[state?.motion ?? 0] || "treadmill";
  const motionLabel = !nativeClip && isHumanoid && !state.motion ? "Treadmill" : MOTION_LABELS[state?.motion ?? 0];
  const viewKey = VIEW_KEYS[state?.view ?? 0] || "studio_3_4";
  const viewLabel = VIEW_LABELS[state?.view ?? 0] || "Studio 3/4";
  const checkKey = CHECK_KEYS[state?.check ?? 0] || "color";
  const checkLabel = CHECK_LABELS[state?.check ?? 0] || "Color";
  const postureKey = POSTURE_KEYS[state?.arm_posture ?? 0] || "relaxed";
  const postureLabel = POSTURE_LABELS[state?.arm_posture ?? 0] || "Relaxed";
  const armSpace = Number((state?.arm_space ?? 0.0).toFixed(2));
  const armSwingPct = Math.round(state?.arm_swing ?? 100);
  const armSwingNorm = Number((armSwingPct / 100).toFixed(2));
  const note = String(state?.note ?? "").trim();

  const arms = isHumanoid && !nativeClip
    ? {
        posture: postureKey,
        space: armSpace,
        swing: armSwingNorm,
      }
    : null;

  const recipe = {
    schema: "blood3d.studio_recipe.v1",
    asset: {
      id: asset?.id || "",
      name,
      project,
      category: asset.category,
      tags: asset.tags,
      rig,
      filename: asset.filename || null,
      digest: asset.digest || null,
      provenance: asset.provenance,
      action: asset.action,
    },
    walk: walkKey,
    speed: speedNum,
    motion: motionKey,
    arms,
    view: viewKey,
    check: checkKey,
    note,
    decision: state.decision || null,
    renderer: state.renderer || "Blood",
    depth: Boolean(state.depth),
    camera: game.camera,
    scale: game.scale,
    backdrop: game.backdrop,
    scale_ref: Boolean(game.scale_ref && state.check !== 2 && state.renderer !== "F3D"),
    animation: walkKey ? {
      source: nativeClip || isCustom ? "embedded" : "retargeted",
      clip: game.walk || walkKey,
      index: state.native_index ?? null,
      time: game.time, duration: game.duration, paused: game.paused, loop: game.loop,
      ground_m_s: motionKey && nativeClip ? game.ground_speed : null,
      position: motionKey ? game.position : null, grid_scroll: motionKey ? game.grid_scroll : null,
    } : null,
  };

  const lines = [`Update character look/animation for ${name}${project ? ` (${project})` : ""}:`];
  if (recipe.decision) lines[0] = `${recipe.decision}: ${name} (${project})`;
  if (asset.filename) lines.push(`- File: ${asset.filename}`);
  lines.push(`- Renderer: ${recipe.renderer}${recipe.depth ? " · Depth" : ""} · Scale: ${game.scale ?? 1}×`);
  if (!walkKey) {
    lines.push("- Rig: Static mesh (orbit, scale, and lighting check)");
  } else {
    lines.push(`- ${recipe.animation.source}: ${walkLabel} · Speed: ${speedNum.toFixed(2)}×`);
    if (game.duration != null) lines.push(`- ${game.time.toFixed(3)} / ${game.duration.toFixed(3)} s · ${game.paused ? "Paused" : "Playing"} · ${game.loop ? "Loop" : "Once"}`);
    if (motionKey) lines.push(`- Studio preview: ${motionLabel}${nativeClip ? ` · ${game.ground_speed} m/s` : ""} (gameplay excluded)`);
  }
  if (arms) {
    const signedSpace = armSpace >= 0 ? `+${armSpace.toFixed(2)}` : armSpace.toFixed(2);
    lines.push(`- Arms: ${postureLabel} · Space: ${signedSpace} · Swing: ${armSwingPct}%`);
  }
  lines.push(`- View: ${viewLabel} · Check: ${recipe.depth ? "Depth" : checkLabel}`);
  if (game.camera) lines.push(`- Camera: ${game.camera.azimuth.toFixed(1)}° azimuth, ${game.camera.elevation.toFixed(1)}° elevation, ${game.camera.distance.toFixed(3)} m`);
  for (const [key, value] of Object.entries(asset.provenance || {})) {
    if (value !== "Unknown") lines.push(`- ${key}: ${value}`);
  }
  if (note) {
    lines.push(`- Note: ${note}`);
  }
  lines.push("", "```json", JSON.stringify(recipe, null, 2), "```");
  return lines.join("\n");
}

function rigMeta(rig) {
  if (rig === "rigid") return { ...rigMeta("static"), label: "Rigid", shortLabel: "Rigid", cls: "rig-rigid" };
  if (rig === "humanoid") {
    return {
      label: "Humanoid",
      shortLabel: "Humanoid",
      cls: "rig-humanoid",
      icon: `<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="8" cy="3.5" r="1.75" stroke="currentColor" stroke-width="1.5"/><path d="M5 7.25H11M8 6.25V10.5M8 10.5L5.75 13.75M8 10.5L10.25 13.75" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    };
  }
  if (rig === "custom") {
    return {
      label: "Custom",
      shortLabel: "Custom",
      cls: "rig-custom",
      icon: `<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="8" cy="3.25" r="1.5" stroke="currentColor" stroke-width="1.5"/><circle cx="3.5" cy="12" r="1.5" stroke="currentColor" stroke-width="1.5"/><circle cx="12.5" cy="12" r="1.5" stroke="currentColor" stroke-width="1.5"/><path d="M7.2 4.6L4.3 10.6M8.8 4.6L11.7 10.6M5 12H11" stroke="currentColor" stroke-width="1.3"/></svg>`,
    };
  }
  return {
    label: "Static",
    shortLabel: "Static",
    cls: "rig-static",
    icon: `<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M8 2L13.25 5V11L8 14L2.75 11V5L8 2Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M8 8L13.25 5M8 8V14M8 8L2.75 5" stroke="currentColor" stroke-width="1.3" opacity="0.65"/></svg>`,
  };
}

function validateGlbMagic(buffer) {
  if (!buffer || buffer.byteLength < 12) return { ok: false, error: "File is too small to be a valid GLB." };
  const view = new DataView(buffer);
  const magic = view.getUint32(0, true);
  const version = view.getUint32(4, true);
  if (magic !== 0x46546c67) return { ok: false, error: "Not a GLB file (missing glTF binary header)." };
  if (version !== 2) return { ok: false, error: `Unsupported glTF version ${version} (expected 2).` };
  return { ok: true };
}

function formatTris(tris) {
  const n = Number(tris);
  if (!Number.isFinite(n) || n <= 0) return "— tris";
  return `${Math.round(n).toLocaleString("en-US")} tris`;
}

function formatHeight(h) {
  const n = Number(h);
  if (!Number.isFinite(n) || n <= 0) return "— m";
  return `${n.toFixed(2)} m`;
}

function readTokenFromHash() {
  const hash = location.hash || "";
  if (!hash) return "";
  const params = new URLSearchParams(hash.slice(1));
  const tok = params.get("token") || "";
  if (tok) {
    try {
      history.replaceState(null, "", location.pathname + location.search);
    } catch {
      // Ignore if running in a restricted origin.
    }
  }
  return tok;
}

// Only explicit project declarations describe the origin. The generator field
// identifies the exporter, even when it mentions a modeling application.
export function glbFacts(bytes) {
  const n = new DataView(bytes.buffer, bytes.byteOffset).getUint32(12, true);
  const doc = JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + n)));
  const declared = doc.asset?.extras?.bloodStudio;
  const take = declared?.action;
  const action = take?.version === 1 && doc.animations?.length === 1 && Array.isArray(take.parts) ? {
    version: 1,
    parts: take.parts.slice(0,128).filter(p => typeof p?.role === "string" && typeof p.file === "string")
      .map(({role,file}) => ({role,file})),
    events: Array.isArray(take.events) ? take.events.slice(0,256)
      .filter(e => typeof e?.name === "string" && Number.isSafeInteger(e.frame) && e.frame >= 0)
      .map(({name,frame}) => ({name,frame})) : [],
  } : undefined;
  const field = (s) => typeof s === "string" && s.trim() ? s.trim() : "Unknown";
  return {
    action,
    provenance: {
      modeling: field(declared?.modeling), animation: field(declared?.animation),
      execution: field(declared?.execution), exporter: field(doc.asset?.generator),
    },
    materials: (doc.materials || []).map((m, i) => m.name || `Material ${i + 1}`),
    textures: doc.textures?.length || 0,
    images: doc.images?.length || 0,
    external: [...(doc.images || []), ...(doc.buffers || [])].some(x => x.uri && !x.uri.startsWith("data:")),
    morph: doc.animations?.some(a => a.channels.some(c => c.target.path === "weights")),
  };
}

function normalizeAsset(raw) {
  const rigRaw = String(raw?.rig || "static").toLowerCase();
  const rig = ["humanoid", "custom", "rigid"].includes(rigRaw) ? rigRaw : "static";
  const clips = Array.isArray(raw?.clips) ? raw.clips.map(String).filter(Boolean) : [];
  return {
    id: String(raw?.id || ""),
    name: String(raw?.name || raw?.id || "Untitled"),
    filename: raw.filename || "",
    project: String(raw?.project || "Uploaded"),
    category: String(raw?.category || "Models"),
    tags: [...new Set(raw?.tags || [])],
    rig,
    height_m: Number(raw?.height_m ?? raw?.height ?? 0) || 0,
    max_dim: Number(raw?.max_dim ?? 0) || 0,
    tris: Number(raw?.tris ?? raw?.triangles ?? 0) || 0,
    clips,
    thumb: raw?.thumb_url ? String(raw.thumb_url) : raw?.thumb ? String(raw.thumb) : "",
    path: raw?.path ? String(raw.path) : "",
    actionFiles: raw.action_files || [],
  };
}

function visibleNativeClips(asset) {
  return asset?.clips || [];
}

function formatDisplayPath(asset) {
  if (!asset) return "—";
  const raw = asset.path || asset.id || "—";
  if (!raw.includes("/")) return raw;
  const projMarker = "/projects/";
  const idx = raw.indexOf(projMarker);
  if (idx >= 0) return raw.slice(idx + projMarker.length);
  const parts = raw.split("/").filter(Boolean);
  return parts.length > 3 ? parts.slice(-3).join("/") : raw;
}

function normalizeFolder(raw) {
  const sourceRaw = String(raw?.source || "auto").toLowerCase();
  const source = sourceRaw === "saved" || sourceRaw === "cli" ? sourceRaw : "auto";
  return {
    path: String(raw?.path || ""),
    source,
    count: Math.max(0, Number(raw?.count) || 0),
  };
}

function folderBasename(rawPath) {
  const clean = String(rawPath || "").replace(/[\\/]+$/, "");
  if (!clean) return rawPath || "Folder";
  const parts = clean.split(/[\\/]/).filter(Boolean);
  return parts[parts.length - 1] || clean;
}

function truncatePath(rawPath, maxLen = 34) {
  const s = String(rawPath || "");
  if (s.length <= maxLen) return s;
  const parts = s.split(/[\\/]/).filter(Boolean);
  if (parts.length >= 2) {
    const tail = parts.slice(-2).join("/");
    if (tail.length + 2 <= maxLen) return `…/${tail}`;
  }
  return `…${s.slice(-(maxLen - 1))}`;
}

function readEntryAsync(entry) {
  return new Promise((resolve, reject) => {
    entry.file(resolve, reject);
  });
}

function readAllDirEntries(dirEntry) {
  return new Promise((resolve, reject) => {
    const reader = dirEntry.createReader();
    const collected = [];
    const readBatch = () => {
      reader.readEntries(
        (batch) => {
          if (!batch.length) {
            resolve(collected);
            return;
          }
          collected.push(...batch);
          readBatch();
        },
        reject
      );
    };
    readBatch();
  });
}

async function walkDroppedEntry(entry, out) {
  if (!entry || out.length >= MAX_DROP_FILES) return;
  if (entry.isFile) {
    if (!entry.name.toLowerCase().endsWith(".glb")) return;
    try {
      const file = await readEntryAsync(entry);
      if (file && out.length < MAX_DROP_FILES) out.push(file);
    } catch {
      // Skip unreadable entries.
    }
    return;
  }
  if (entry.isDirectory) {
    try {
      const children = await readAllDirEntries(entry);
      for (const child of children) {
        if (out.length >= MAX_DROP_FILES) break;
        await walkDroppedEntry(child, out);
      }
    } catch {
      // Skip unreadable directories.
    }
  }
}

async function collectDroppedGlbFiles(dataTransfer) {
  const items = Array.from(dataTransfer?.items || []);
  const supportsEntries = items.some((item) => typeof item.webkitGetAsEntry === "function");
  if (supportsEntries) {
    const found = [];
    let sawEntry = false;
    let totalFilesSeen = 0;
    for (const item of items) {
      if (found.length >= MAX_DROP_FILES) break;
      const entry = typeof item.webkitGetAsEntry === "function" ? item.webkitGetAsEntry() : null;
      if (!entry) continue;
      sawEntry = true;
      if (entry.isFile) totalFilesSeen++;
      await walkDroppedEntry(entry, found);
    }
    if (sawEntry) return { files: found.slice(0, MAX_DROP_FILES), sawNonGlbOnly: found.length === 0 && totalFilesSeen > 0 };
  }
  const rawFiles = Array.from(dataTransfer?.files || []);
  const glbs = rawFiles.filter((f) => f.name.toLowerCase().endsWith(".glb")).slice(0, MAX_DROP_FILES);
  return { files: glbs, sawNonGlbOnly: glbs.length === 0 && rawFiles.length > 0 };
}

function defaultAssetState(asset) {
  const rig = asset?.rig || "static";
  const clips = visibleNativeClips(asset);
  return {
    motion: 0,
    walk_idx: rig === "humanoid" ? 2 : 0,
    native_clip: clips[0] || "",
    native_index: clips.length ? 0 : null,
    speed: 1.0,
    arm_posture: 0,
    arm_space: 0.0,
    arm_swing: 100,
    note: "",
    decision: "",
    ground: 0,
  };
}

function initStudio() {
  const canvas = document.getElementById("gl");
  if (!canvas) return;

  const token = readTokenFromHash();
  const authHeaders = (extra = {}) => (token ? { ...extra, "X-Studio-Token": token } : { ...extra });
  const thumbUrl = (asset) => {
    const base = asset.thumb || `/api/thumb/${encodeURIComponent(asset.id)}`;
    if (!token) return base;
    return `${base}${base.includes("?") ? "&" : "?"}token=${encodeURIComponent(token)}`;
  };

  const state = {
    assets: [],
    projects: [],
    folders: [],
    vaultAvailable: false,
    pickerSupported: false,
    filterSearch: "",
    filterProject: "",
    filterCategory: "",
    filterTag: "",
    filterRig: "all",
    selectedId: "",
    view: 0,
    check: 0,
    motion: 0,
    walk_idx: 2,
    native_clip: "",
    speed: 1.0,
    arm_posture: 0,
    arm_space: 0.0,
    arm_swing: 100,
    paused: false,
    loop: true,
    ready: false,
    ground: 0,
    renderer: "Blood",
    depth: false,
    scale_ref: 0,
    backdrop: 0,
    note: "",
    compareA: null,
    compareB: null,
    activeSlot: null,
  };

  const perAssetState = new Map();
  const glbCache = new Map();
  let glbCacheHits = 0;
  let glbCacheMisses = 0;
  let assetFetchInFlight = 0;
  let copyResetTimer = 0;
  let dragDepth = 0;

  function getCachedGlb(id) {
    const entry = glbCache.get(id);
    if (!entry) return null;
    glbCache.delete(id);
    glbCache.set(id, entry);
    glbCacheHits++;
    return entry;
  }

  function setCachedGlb(id, entry) {
    if (glbCache.has(id)) glbCache.delete(id);
    glbCache.set(id, entry);
    while (glbCache.size > MAX_GLB_CACHE) {
      const oldestKey = glbCache.keys().next().value;
      glbCache.delete(oldestKey);
    }
  }

  function clearGlbCache() {
    glbCache.clear();
  }

  function saveCurrentAssetState() {
    if (!state.selectedId) return;
    perAssetState.set(currentAsset().path || state.selectedId, {
      motion: state.motion,
      walk_idx: state.walk_idx,
      native_clip: state.native_clip,
      native_index: state.native_index,
      speed: state.speed,
      arm_posture: state.arm_posture,
      arm_space: state.arm_space,
      arm_swing: state.arm_swing,
      note: state.note,
      decision: state.decision,
      ground: state.ground,
    });
  }

  function restoreAssetState(asset) {
    const saved = perAssetState.get(asset.path || asset.id);
    Object.assign(state, saved || defaultAssetState(asset));
    state.activeSlot = null;
    noteInput.value = state.note;
    decision.value = state.decision;
  }

  // DOM refs
  const shell = document.getElementById("studio-shell");
  const topAssetName = document.getElementById("top-asset-name");
  const topRigBadge = document.getElementById("top-rig-badge");
  const viewSeg = document.getElementById("view-seg");
  const checkSeg = document.getElementById("check-seg");
  const btnScaleRef = document.getElementById("btn-scale-ref");
  const btnBackdrop = document.getElementById("btn-backdrop");
  const backdropLabel = document.getElementById("backdrop-label");
  const btnResetView = document.getElementById("btn-reset-view");

  const searchInput = document.getElementById("asset-search");
  const projectFilter = document.getElementById("project-filter");
  const btnFolders = document.getElementById("btn-folders");
  const folderCount = document.getElementById("folder-count");
  const btnRefresh = document.getElementById("btn-refresh");
  const folderPanel = document.getElementById("folder-panel");
  const folderList = document.getElementById("folder-list");
  const folderEmpty = document.getElementById("folder-empty");
  const folderError = document.getElementById("folder-error");
  const folderPathInput = document.getElementById("folder-path-input");
  const btnAddFolder = document.getElementById("btn-add-folder");
  const btnBrowseFolder = document.getElementById("btn-browse-folder");
  const rigFilters = document.getElementById("rig-filters");
  const tagFilter = document.getElementById("tag-filter");
  const categoryFilter = document.getElementById("category-filter");
  const assetGrid = document.getElementById("asset-grid");

  const loadingBanner = document.getElementById("viewport-loading");
  const loadingText = document.getElementById("viewport-loading-text");
  const errorBanner = document.getElementById("viewport-error");
  const errorText = document.getElementById("viewport-error-text");
  const btnDismissError = document.getElementById("btn-dismiss-error");
  const dropOverlay = document.getElementById("drop-overlay");
  const btnPlayPause = document.getElementById("btn-play-pause");
  const iconPause = document.getElementById("icon-pause");
  const iconPlay = document.getElementById("icon-play");
  const playPauseLabel = document.getElementById("play-pause-label");
  const byId = (id) => document.getElementById(id);
  const timeline = byId("timeline");
  const renderer = byId("renderer");
  const decision = byId("decision");
  const ground = byId("ground-speed");
  const depth = byId("depth");
  let fcanvas = byId("f3d");

  const humanoidMotionList = document.getElementById("humanoid-motion-list");
  const nativeClipsWrap = document.getElementById("native-clips-wrap");
  const nativeClipsList = document.getElementById("native-clips-list");
  const staticMotionNote = document.getElementById("static-motion-note");
  const motionModeRow = document.getElementById("motion-mode-row");
  const motionCaption = document.getElementById("motion-caption");
  const motionSeg = document.getElementById("motion-seg");
  const btnHit = document.getElementById("btn-hit");

  const sliderSpeed = document.getElementById("slider-speed");
  const valSpeed = document.getElementById("val-speed");
  const fillSpeed = document.getElementById("fill-speed");

  const sectionArms = document.getElementById("section-arms");
  const armsDisabledCaption = document.getElementById("arms-disabled-caption");
  const postureSeg = document.getElementById("posture-seg");
  const postureNative = document.getElementById("posture-native");
  const sliderArmSpace = document.getElementById("slider-arm-space");
  const valArmSpace = document.getElementById("val-arm-space");
  const fillArmSpace = document.getElementById("fill-arm-space");
  const sliderArmSwing = document.getElementById("slider-arm-swing");
  const valArmSwing = document.getElementById("val-arm-swing");
  const fillArmSwing = document.getElementById("fill-arm-swing");

  const btnSaveA = document.getElementById("btn-save-a");
  const btnSaveB = document.getElementById("btn-save-b");
  const compareSeg = document.getElementById("compare-seg");
  const compareStatus = document.getElementById("compare-status");
  const noteInput = document.getElementById("director-note");

  const btnCopy = document.getElementById("btn-copy-recipe");
  const iconCopy = document.getElementById("icon-copy");
  const iconCheck = document.getElementById("icon-check");
  const copyLabel = document.getElementById("copy-label");
  const copyFallback = document.getElementById("copy-fallback");
  const copyFallbackText = document.getElementById("copy-fallback-text");

  const statusAssetId = document.getElementById("status-asset-id");
  const statusRigBadge = document.getElementById("status-rig-badge");
  const statusMetrics = document.getElementById("status-metrics");
  const shortcutBar = document.getElementById("shortcut-bar");

  function showError(message) {
    errorText.textContent = message;
    errorBanner.classList.remove("hidden");
  }

  function hideError() {
    errorBanner.classList.add("hidden");
    errorText.textContent = "";
  }

  function showLoading(label) {
    loadingText.textContent = label;
    loadingBanner.classList.remove("hidden");
  }

  function hideLoading() {
    loadingBanner.classList.add("hidden");
  }

  btnDismissError.addEventListener("click", hideError);

  // Create thin WebGL2/Wasm host bridge.
  let host = null;
  try {
    host = createStudioHost(canvas, {
      onFrame: updateClock,
      onError: (msg) => {
        if (state.renderer === "F3D") useBlood();
        showError(msg);
      },
    });
  } catch (err) {
    showError(err?.message || "WebGL2 initialization failed.");
  }

  // Persist splitter widths in localStorage.
  const STORAGE_LEFT = "blood-studio.left-w";
  const STORAGE_RIGHT = "blood-studio.right-w";

  function applySavedSplitters() {
    try {
      const lw = Number(localStorage.getItem(STORAGE_LEFT));
      const rw = Number(localStorage.getItem(STORAGE_RIGHT));
      if (Number.isFinite(lw) && lw >= 200 && lw <= 520) shell.style.setProperty("--left-w", `${lw}px`);
      if (Number.isFinite(rw) && rw >= 240 && rw <= 520) shell.style.setProperty("--right-w", `${rw}px`);
    } catch {
      // Ignore storage failures.
    }
  }

  function bindSplitter(el, side) {
    const varName = side === "left" ? "--left-w" : "--right-w";
    const storageKey = side === "left" ? STORAGE_LEFT : STORAGE_RIGHT;
    const minW = side === "left" ? 210 : 250;
    const maxW = 500;

    el.addEventListener("dblclick", () => {
      shell.style.removeProperty(varName);
      try {
        localStorage.removeItem(storageKey);
      } catch {
        // Ignore.
      }
    });

    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      el.setPointerCapture(e.pointerId);
      el.classList.add("dragging");
      const onMove = (ev) => {
        const rect = shell.getBoundingClientRect();
        const raw = side === "left" ? ev.clientX - rect.left : rect.right - ev.clientX;
        const clamped = Math.max(minW, Math.min(maxW, Math.round(raw)));
        shell.style.setProperty(varName, `${clamped}px`);
        try {
          localStorage.setItem(storageKey, String(clamped));
        } catch {
          // Ignore.
        }
      };
      const onUp = () => {
        el.classList.remove("dragging");
        el.removeEventListener("pointermove", onMove);
        el.removeEventListener("pointerup", onUp);
        el.removeEventListener("pointercancel", onUp);
      };
      el.addEventListener("pointermove", onMove);
      el.addEventListener("pointerup", onUp);
      el.addEventListener("pointercancel", onUp);
    });
  }

  applySavedSplitters();
  bindSplitter(document.getElementById("split-left"), "left");
  bindSplitter(document.getElementById("split-right"), "right");

  function currentAsset() {
    return state.assets.find((a) => a.id === state.selectedId) || null;
  }

  function renderBadge(el, rig, compact = false) {
    const meta = rigMeta(rig);
    el.className = `rig-badge ${meta.cls}${compact ? " rig-xs" : ""}`;
    el.innerHTML = `${meta.icon}<span>${compact ? meta.shortLabel : meta.label}</span>`;
  }

  function fillFilter(select, items, label, current) {
    const counts = new Map();
    for (const item of items) {
      counts.set(item, (counts.get(item) || 0) + 1);
    }
    select.replaceChildren(new Option(label, ""));
    for (const [name, count] of [...counts].sort(([a], [b]) => a.localeCompare(b))) {
      select.add(new Option(`${name} (${count})`, name));
    }
    select.disabled = !counts.size;
    select.value = counts.has(current) ? current : "";
    select.classList.toggle("filtered", Boolean(select.value));
    return select.value;
  }

  function filteredAssets() {
    state.filterProject = fillFilter(projectFilter, state.assets.map(a => a.project),
      `All projects (${state.assets.length})`, state.filterProject);
    const project = state.assets.filter(a => !state.filterProject || a.project === state.filterProject);
    state.filterCategory = fillFilter(categoryFilter, project.map(a => a.category),
      `All categories (${project.length})`, state.filterCategory);
    const category = project.filter(a => !state.filterCategory || a.category === state.filterCategory);
    state.filterTag = fillFilter(tagFilter, category.flatMap(a => a.tags), "All tags", state.filterTag);
    const words = state.filterSearch.toLowerCase().trim().split(/\s+/);
    const pool = category.filter(a => {
      if (state.filterTag && !a.tags.includes(state.filterTag)) return false;
      const hay = [a.name, a.project, a.category, a.rig, a.id, ...a.tags].join(" ").toLowerCase();
      return words.every(w => hay.includes(w));
    });
    rigFilters.replaceChildren(new Option(`All rigs (${pool.length})`, "all"));
    for (const key of ["humanoid", "custom", "rigid", "static"]) {
      const count = pool.filter(a => a.rig === key).length;
      rigFilters.add(new Option(`${rigMeta(key).shortLabel} (${count})`, key));
    }
    rigFilters.value = state.filterRig;
    rigFilters.classList.toggle("filtered", state.filterRig !== "all");
    return pool.filter(a => state.filterRig === "all" || a.rig === state.filterRig)
      .sort((a, b) => a.project.localeCompare(b.project)
        || a.category.localeCompare(b.category) || a.name.localeCompare(b.name, undefined, { numeric: true }));
  }

  let thumbQueue = [];
  let thumbInFlight = 0;
  let thumbsEnabled = false;
  const THUMB_MAX_CONCURRENT = 2;

  function showFolderError(message, hint = "") {
    const text = hint ? `${message} — ${hint}` : message;
    folderError.textContent = text;
    folderError.classList.remove("hidden");
  }

  function hideFolderError() {
    folderError.classList.add("hidden");
    folderError.textContent = "";
  }

  function renderFolders() {
    const count = state.folders.length;
    folderCount.textContent = String(count);
    folderCount.classList.toggle("hidden", count === 0);
    btnBrowseFolder.classList.toggle("hidden", !state.pickerSupported);
    folderEmpty.classList.toggle("hidden", count > 0 || state.vaultAvailable);

    folderList.innerHTML = "";
    const frag = document.createDocumentFragment();
    for (const folder of state.folders) {
      const item = document.createElement("div");
      item.className = "folder-item";

      const meta = document.createElement("div");
      meta.className = "folder-item-meta";
      const nm = document.createElement("span");
      nm.className = "folder-name";
      nm.textContent = folderBasename(folder.path);
      nm.title = folder.path;
      const pth = document.createElement("span");
      pth.className = "folder-path";
      pth.textContent = truncatePath(folder.path);
      pth.title = folder.path;
      meta.append(nm, pth);

      const cnt = document.createElement("span");
      cnt.className = "folder-item-count";
      cnt.textContent = String(folder.count);

      item.append(meta, cnt);

      if (folder.source === "saved") {
        const rm = document.createElement("button");
        rm.type = "button";
        rm.className = "folder-remove-btn";
        rm.textContent = "×";
        rm.title = `Remove ${folder.path}`;
        rm.setAttribute("aria-label", `Remove ${folderBasename(folder.path)}`);
        rm.addEventListener("click", () => {
          removeFolder(folder.path);
        });
        item.appendChild(rm);
      } else {
        const pill = document.createElement("span");
        pill.className = "folder-source-pill";
        pill.textContent = folder.source === "cli" ? "CLI" : "Auto";
        item.appendChild(pill);
      }

      frag.appendChild(item);
    }
    folderList.appendChild(frag);
  }

  function drainThumbQueue() {
    if (!thumbsEnabled || assetFetchInFlight > 0) return;
    while (thumbInFlight < THUMB_MAX_CONCURRENT && thumbQueue.length > 0) {
      const img = thumbQueue.shift();
      if (!img.isConnected || !img.dataset.src) continue;
      const src = img.dataset.src;
      delete img.dataset.src;
      thumbInFlight++;
      const done = () => {
        thumbInFlight = Math.max(0, thumbInFlight - 1);
        drainThumbQueue();
      };
      img.addEventListener("load", done, { once: true });
      img.addEventListener("error", done, { once: true });
      img.src = src;
    }
  }

  const thumbObserver =
    typeof IntersectionObserver !== "undefined"
      ? new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (!entry.isIntersecting) continue;
              const img = entry.target;
              thumbObserver.unobserve(img);
              if (img.dataset.src) {
                thumbQueue.push(img);
              }
            }
            drainThumbQueue();
          },
          { root: assetGrid, rootMargin: "160px 0px" }
        )
      : null;

  function observeThumb(img) {
    if (thumbObserver) {
      thumbObserver.observe(img);
    } else if (img.dataset.src) {
      thumbQueue.push(img);
      drainThumbQueue();
    }
  }

  const expanded = new Map();
  function renderAssetGrid() {
    thumbQueue = [];
    if (thumbObserver) thumbObserver.disconnect();
    const list = filteredAssets();
    assetGrid.innerHTML = "";
    if (!list.length) {
      const empty = document.createElement("div");
      empty.className = "asset-empty";
      empty.textContent = "No matching assets";
      assetGrid.appendChild(empty);
      return;
    }

    const frag = document.createDocumentFragment();
    let project, category, group;
    const filtered = state.filterSearch.trim() || state.filterCategory || state.filterTag || state.filterRig !== "all";
    for (const asset of list) {
      if (asset.project !== project || asset.category !== category) {
        if (asset.project !== project && !state.filterProject) {
          const heading = document.createElement("h3");
          heading.className = "library-project";
          heading.textContent = asset.project;
          frag.append(heading);
        }
        project = asset.project;
        category = asset.category;
        const key = JSON.stringify([project, category]);
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = category;
        summary.append(document.createElement("span"));
        group = document.createElement("div");
        group.className = "asset-group";
        group.setAttribute("role", "listbox");
        group.setAttribute("aria-label", `${project}: ${category}`);
        details.open = Boolean(filtered || (expanded.get(key) ?? (list.length <= 12 || asset === list[0])));
        if (!filtered) details.ontoggle = () => expanded.set(key, details.open);
        details.append(summary, group);
        frag.append(details);
      }
      const card = document.createElement("button");
      card.type = "button";
      card.className = `asset-card${asset.id === state.selectedId ? " selected" : ""}`;
      card.dataset.id = asset.id;
      card.setAttribute("role", "option");
      card.setAttribute("aria-selected", asset.id === state.selectedId ? "true" : "false");

      const wrap = document.createElement("div");
      wrap.className = "asset-thumb-wrap";

      const meta = rigMeta(asset.rig);
      const url = thumbUrl(asset);
      if (url) {
        const img = document.createElement("img");
        img.className = "asset-thumb";
        img.alt = asset.name;
        img.dataset.src = url;
        img.addEventListener(
          "error",
          () => {
            const fb = document.createElement("div");
            fb.className = "asset-thumb-fallback";
            fb.innerHTML = meta.icon;
            img.replaceWith(fb);
          },
          { once: true }
        );
        wrap.appendChild(img);
        observeThumb(img);
      } else {
        const fb = document.createElement("div");
        fb.className = "asset-thumb-fallback";
        fb.innerHTML = meta.icon;
        wrap.appendChild(fb);
      }

      const scrim = document.createElement("div");
      scrim.className = "asset-thumb-scrim";
      wrap.appendChild(scrim);

      const badge = document.createElement("span");
      renderBadge(badge, asset.rig, true);
      wrap.appendChild(badge);

      const info = document.createElement("div");
      info.className = "asset-meta";
      const nm = document.createElement("span");
      nm.className = "asset-name";
      nm.textContent = asset.name;
      info.append(nm);
      if (asset.tags.length) {
        const tags = document.createElement("span");
        tags.className = "asset-tags";
        tags.textContent = asset.tags.join(" · ");
        info.append(tags);
      }
      card.title = [asset.project, asset.category, asset.name, ...asset.tags].join(" · ");

      card.append(wrap, info);
      card.addEventListener("click", () => {
        selectAsset(asset.id);
      });
      group.appendChild(card);
    }
    for (const el of frag.querySelectorAll(".asset-group")) {
      el.previousElementSibling.lastElementChild.textContent = el.childElementCount;
    }
    assetGrid.appendChild(frag);
  }

  function updateSeg(container, attr, value) {
    const strVal = String(value);
    for (const btn of container.querySelectorAll(`[data-${attr}]`)) {
      const active = btn.dataset[attr] === strVal;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-checked", active ? "true" : "false");
    }
  }

  function updateSpeedSlider() {
    const sp = Number(state.speed);
    const scale = Math.max(0, Math.min(1, (sp - 0.25) / (2.0 - 0.25)));
    sliderSpeed.value = sp.toFixed(2);
    valSpeed.textContent = `${sp.toFixed(2)}×`;
    fillSpeed.style.transform = `translateX(0%) scaleX(${scale})`;
  }

  function updateArmSpaceSlider() {
    const as = Number(state.arm_space);
    sliderArmSpace.value = as.toFixed(2);
    valArmSpace.textContent = as > 0 ? `+${as.toFixed(2)}` : as.toFixed(2);
    const frac = (as / 0.5) * 0.5;
    if (frac >= 0) {
      fillArmSpace.style.transform = `translateX(50%) scaleX(${Math.min(0.5, frac)})`;
    } else {
      const scale = Math.min(0.5, -frac);
      fillArmSpace.style.transform = `translateX(${(0.5 - scale) * 100}%) scaleX(${scale})`;
    }
  }

  function updateArmSwingSlider() {
    const sw = Math.round(state.arm_swing);
    const scale = Math.max(0, Math.min(1, sw / 150));
    sliderArmSwing.value = String(sw);
    valArmSwing.textContent = `${sw}%`;
    fillArmSwing.style.transform = `translateX(0%) scaleX(${scale})`;
  }

  let f3d;
  let startupFailures = 0;
  let switching = 0;
  let bloodSettings;
  function useBlood() {
    switching++;
    host.setPreview(null);
    fcanvas.classList.add("hidden");
    state.renderer = "Blood";
    state.depth = false;
    if (bloodSettings) {
      Object.assign(state, bloodSettings);
      bloodSettings = null;
      if (state.ready) {
        host.setParam(PARAM.MOTION, state.motion);
        host.setParam(PARAM.GROUND, state.ground);
        host.setParam(PARAM.CHECK, state.check);
        host.setParam(PARAM.SCALE_REF, Number(state.scale_ref));
      }
    }
    renderInspector();
  }

  async function useF3D(recover = true) {
    const asset = currentAsset();
    const request = ++switching;
    hideError();
    renderer.disabled = true;
    showLoading("Opening F3D…");
    try {
      // Browsers remember failed modules by URL. Retry both imports on the
      // next user request, but keep a working engine after asset errors.
      const retry = startupFailures ? `?retry=${startupFailures}` : "";
      f3d ??= import(`./studio-f3d.js${retry}`).then(m => m.createF3D(fcanvas)).catch(error => {
        f3d = null;
        startupFailures++;
        throw error;
      });
      const viewer = await f3d;
      if (request !== switching) return;
      try {
        viewer.load(asset, glbCache.get(asset.id).bytes, state.native_index ?? -1);
      } catch (err) {
        if (!(err instanceof WebAssembly.RuntimeError)) throw err;
        // A Wasm trap during reimport can leave both the heap and the GL
        // context unusable. Never call delete() on that instance again.
        host.setPreview(null);
        f3d = null;
        const fresh = fcanvas.cloneNode(false);
        fcanvas.replaceWith(fresh);
        fcanvas = fresh;
        if (!recover) throw err;
        return await useF3D(false);
      }
      const { motion, ground, check, scale_ref } = state;
      bloodSettings ??= { motion, ground, check, scale_ref };
      state.renderer = "F3D";
      state.motion = 0;
      state.ground = 0;
      state.check = 0;
      state.scale_ref = 0;
      host.setParam(PARAM.MOTION, 0);
      host.setParam(PARAM.GROUND, 0);
      host.setParam(PARAM.CHECK, 0);
      host.setParam(PARAM.SCALE_REF, 0);
      const { scale, sole } = asset.info;
      host.setPreview((frame, w, h) => viewer.draw({ ...frame, scale, sole, backdrop: state.backdrop }, w, h, state.depth));
      fcanvas.classList.remove("hidden");
      renderInspector();
    } catch (err) {
      if (request !== switching) return;
      useBlood();
      showError(`F3D unavailable: ${err.message || err}. Check the local f3d@4.0.1 installation. Using Blood.`);
    } finally {
      if (asset === currentAsset()) hideLoading();
    }
  }

  renderer.addEventListener("change", () => {
    state.activeSlot = null;
    if (renderer.value === "F3D") useF3D();
    else useBlood();
  });
  depth.addEventListener("click", () => {
    state.depth = !state.depth;
    depth.setAttribute("aria-pressed", String(state.depth));
  });

  function renderFacts(asset) {
    byId("asset-project").textContent = asset?.project || "";
    byId("source-file").textContent = asset?.filename || asset?.name || "";
    byId("geometry").textContent = "";
    const facts = byId("facts");
    facts.replaceChildren();
    if (!state.ready) return;
    const g = asset.info;
    byId("geometry").textContent = `${formatTris(g.triangles)} · ${g.vertices.toLocaleString("en-US")} vertices · ${g.joints} joints`;
    const fields = {
      "Size (m)": g.dimensions.map(n => n.toFixed(3)).join(" × "),
      "Stage scale": `${g.scale.toFixed(3)}×`,
      Skeleton: g.joints ? `${asset.rig} · ${g.joints} joints` : "None",
      Materials: asset.materials ? `${asset.materials.length} · ${asset.materials.join(", ") || "None"}` : g.materials,
      Textures: `${asset.textures || 0} · ${asset.images || 0} images`,
      ...asset.provenance,
    };
    for (const [title, value] of Object.entries(fields)) {
      const label = document.createElement("dt");
      const detail = document.createElement("dd");
      label.textContent = title[0].toUpperCase() + title.slice(1);
      detail.textContent = value;
      facts.append(label, detail);
    }
  }

  function updateClock(game) {
    if (!state.ready) return;
    if (state.paused !== game.paused) {
      state.paused = game.paused;
      renderInspector();
    }
    timeline.max = game.duration;
    timeline.value = game.time;
    byId("elapsed").textContent = game.time.toFixed(3);
    byId("duration").textContent = `${game.duration.toFixed(3)} s`;
  }

  function chooseClip(index, preset = state.walk_idx) {
    if (!state.ready) return;
    state.walk_idx = preset;
    state.native_index = index;
    state.native_clip = index == null ? "" : currentAsset().clips[index];
    state.activeSlot = null;
    host.setParam(PARAM.WALK_IDX, effectiveWalkIdx(currentAsset()));
    updateClock(host.tell().game);
    if (state.renderer === "F3D") useF3D();
    renderInspector();
  }

  function renderNativeClips(asset) {
    const clips = visibleNativeClips(asset);
    if (!clips.length) {
      nativeClipsWrap.classList.add("hidden");
      nativeClipsList.innerHTML = "";
      postureNative.classList.add("hidden");
      if (state.arm_posture === 4) state.arm_posture = 0;
      return;
    }
    nativeClipsWrap.classList.remove("hidden");
    postureNative.classList.toggle("hidden", asset?.rig !== "humanoid");
    nativeClipsList.innerHTML = "";
    for (const [i, clipName] of clips.entries()) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `pill-option${state.native_index === i ? " active" : ""}`;
      btn.setAttribute("role", "radio");
      btn.setAttribute("aria-checked", String(state.native_index === i));
      const duration = asset.info?.durations[i];
      btn.textContent = `${clipName}${duration == null ? "" : ` · ${duration.toFixed(3)} s`}`;
      btn.addEventListener("click", () => chooseClip(i));
      nativeClipsList.appendChild(btn);
    }
  }

  function renderActions(asset) {
    const links = byId("action-links"), events = byId("action-events");
    links.replaceChildren();
    events.replaceChildren();
    const section = byId("section-actions");
    section.classList.add("hidden");
    if (!asset) return;
    const peers = state.assets.filter(a => a.project === asset.project);
    const link = (label, target) => {
      const button = document.createElement("button");
      button.className = "pill-option";
      button.textContent = label;
      button.disabled = !target;
      button.title = target?.filename || "No unique source in this project";
      if (target) button.onclick = () => selectAsset(target.id, {scrollIntoView:true});
      links.append(button);
    };
    byId("action-title").textContent = asset.action ? "Participants" : "Actions";
    if (asset.action) {
      const files = new Set();
      for (const {file,role} of asset.action.parts) {
        if (file && files.has(file)) continue;
        files.add(file);
        const matches = peers.filter(a => a !== asset && file && a.filename === file);
        link(file ? `${role} · ${file.replace(/\.glb$/i, "")}` : role, matches.length === 1 && matches[0]);
      }
      for (const {name,frame} of asset.action.events) {
        if (!state.ready || frame > Math.round(asset.info.durations[0] * 60)) continue;
        const button = document.createElement("button");
        button.className = "pill-option";
        button.textContent = `${name} · ${frame}`;
        button.title = `Frame ${frame} · ${(frame/60).toFixed(3)} s`;
        button.onclick = () => seek(frame/60);
        events.append(button);
      }
    } else if (asset.filename && peers.filter(a => a.filename === asset.filename).length === 1) {
      for (const a of peers) {
        if (a !== asset && a.actionFiles.includes(asset.filename)) link(a.clips[0] || a.name, a);
      }
    }
    section.classList.toggle("hidden", !links.childElementCount && !events.childElementCount);
  }

  function renderInspector() {
    const asset = currentAsset();
    const rig = asset?.rig || "static";
    const isHumanoid = rig === "humanoid" && !asset.action;
    const isStatic = !isHumanoid && !asset?.clips.length;
    const external = state.renderer === "F3D";
    const procedural = isHumanoid && !state.native_clip;
    const playable = state.ready && !isStatic && (procedural || asset.info.durations[state.native_index] > 0);
    renderFacts(asset);
    renderActions(asset);
    renderer.value = state.renderer;
    renderer.disabled = !state.ready || procedural || state.view === 1;
    renderer.title = renderer.disabled ? "F3D requires a GLB in perspective view with no retargeting" : "Compare renderers";
    depth.classList.toggle("hidden", !external);
    depth.setAttribute("aria-pressed", String(state.depth));
    viewSeg.querySelector('[data-view="1"]').disabled = external;
    for (const btn of checkSeg.querySelectorAll("button")) btn.disabled = external;
    byId("transport").classList.toggle("hidden", !playable);
    byId("section-speed").classList.toggle("hidden", !playable);
    byId("loop").setAttribute("aria-pressed", String(state.loop));
    btnPlayPause.disabled = !playable;
    btnSaveA.disabled = btnSaveB.disabled = btnCopy.disabled = !state.ready;

    topAssetName.textContent = asset?.name || "—";
    renderBadge(topRigBadge, rig, false);

    statusAssetId.textContent = formatDisplayPath(asset);
    statusAssetId.title = asset?.path || asset?.id || "";
    renderBadge(statusRigBadge, rig, true);
    statusMetrics.textContent = `${formatHeight(asset?.height_m)} · ${formatTris(asset?.tris)}`;

    updateSeg(viewSeg, "view", state.view);
    updateSeg(checkSeg, "check", state.check);

    btnScaleRef.disabled = state.check === 2 || external;
    btnScaleRef.setAttribute("aria-pressed", state.scale_ref && state.check !== 2 ? "true" : "false");
    backdropLabel.textContent = BACKDROP_LABELS[state.backdrop] || "Mid";
    btnBackdrop.disabled = state.check === 2;

    iconPause.classList.toggle("hidden", state.paused);
    iconPlay.classList.toggle("hidden", !state.paused);
    playPauseLabel.textContent = state.paused ? "Play" : "Pause";
    btnPlayPause.setAttribute("aria-pressed", state.paused ? "true" : "false");

    // Motion panel by rig type
    humanoidMotionList.classList.toggle("hidden", !isHumanoid || external);
    byId("preset-source").classList.toggle("hidden", !isHumanoid || external);
    byId("preset-source").textContent = "Retargeted humanoid";
    staticMotionNote.classList.toggle("hidden", !isStatic);
    motionModeRow.classList.toggle("hidden", external || !playable || Boolean(asset?.action));
    motionCaption.textContent = state.native_clip ? "Embedded GLB" : "";
    motionSeg.querySelector('[data-motion="0"]').textContent = procedural ? "Treadmill" : "In place";
    byId("ground-row").classList.toggle("hidden", !state.native_clip || !state.motion || external || !playable);
    ground.value = state.ground;
    byId("preview-note").textContent = asset?.morph ? "Morph targets unsupported in Blood." :
      asset?.action ? "Recorded action · 60 fps. Event buttons pause on the recorded frame." :
      external ? "F3D · Source GLB only. No gameplay or Studio grid." :
      isStatic ? "" : !playable ? "No playable transform tracks." :
      `${procedural ? "Calibrated gait" : state.motion ? "Travel with following camera" : "Fixed grid · Original clip"} · 0.5 m grid. Studio preview only; gameplay excluded.`;
    for (const btn of humanoidMotionList.querySelectorAll("[data-walk]")) {
      const active = !state.native_clip && Number(btn.dataset.walk) === state.walk_idx;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-checked", active ? "true" : "false");
    }
    updateSeg(motionSeg, "motion", state.motion);
    btnHit.disabled = !procedural;
    btnHit.classList.toggle("hidden", !procedural);
    renderNativeClips(asset);

    // Arms panel (dimmed for non-humanoids)
    sectionArms.classList.toggle("hidden", !procedural);
    armsDisabledCaption.classList.toggle("hidden", isHumanoid);
    updateSeg(postureSeg, "posture", state.arm_posture);
    sliderArmSpace.disabled = !isHumanoid;
    sliderArmSwing.disabled = !isHumanoid;
    updateSpeedSlider();
    updateArmSpaceSlider();
    updateArmSwingSlider();

    shortcutBar.textContent = `↑↓ Switch${playable ? " · Space Pause" : ""} · V View${external ? "" : " · C Check"}${procedural ? " · H Hit" : ""}`;

    // Compare A / B
    const btnA = compareSeg.querySelector('[data-slot="A"]');
    const btnB = compareSeg.querySelector('[data-slot="B"]');
    btnA.disabled = !state.compareA;
    btnB.disabled = !state.compareB;
    btnSaveA.classList.toggle("saved", Boolean(state.compareA));
    btnSaveB.classList.toggle("saved", Boolean(state.compareB));
    updateSeg(compareSeg, "slot", state.activeSlot || "");
    compareStatus.textContent = state.activeSlot ? `Viewing ${state.activeSlot}` :
      state.compareA && state.compareB ? "A & B ready" : state.compareA ? "A saved" : state.compareB ? "B saved" : "";
    const comparable = state.compareA && state.compareB && state.compareA.renderer === state.compareB.renderer;
    byId("match-row").classList.toggle("hidden", !comparable);
    if (!comparable) byId("match-a").checked = false;
    byId("slot-names").textContent = ["A", "B"].flatMap(slot => {
      const s = state[`compare${slot}`];
      return s ? [`${slot}  ${s.name} · ${s.clip || "Static"} · ${s.time.toFixed(3)} s · ${s.renderer}`] : [];
    }).join("\n");
  }

  function effectiveWalkIdx(asset) {
    const rig = asset?.rig || "static";
    if (state.native_index != null) return (rig === "humanoid" ? 6 : 0) + state.native_index;
    return state.walk_idx;
  }

  function pushAllParams() {
    if (!host) return;
    const asset = currentAsset();
    host.setParam(PARAM.VIEW, state.view);
    host.setParam(PARAM.CHECK, state.check);
    host.setParam(PARAM.MOTION, state.motion);
    host.setParam(PARAM.WALK_IDX, effectiveWalkIdx(asset));
    host.setParam(PARAM.SPEED, state.speed);
    host.setParam(PARAM.ARM_POSTURE, state.arm_posture);
    host.setParam(PARAM.ARM_SPACE, state.arm_space);
    host.setParam(PARAM.ARM_SWING, state.arm_swing / 100);
    host.setParam(PARAM.PAUSED, state.paused ? 1 : 0);
    host.setParam(PARAM.SCALE_REF, state.scale_ref ? 1 : 0);
    host.setParam(PARAM.BACKDROP, state.backdrop);
    host.setParam(PARAM.LOOP, Number(state.loop));
    host.setParam(PARAM.GROUND, state.ground);
  }

  function snapshotCompare() {
    const game = host.tell().game;
    return {
      id: state.selectedId, name: currentAsset().name, clip: game.walk,
      time: game.time, duration: game.duration, scale: game.scale, camera: game.camera, renderer: state.renderer, depth: state.depth,
      ground: state.ground, loop: state.loop, scale_ref: state.scale_ref, backdrop: state.backdrop,
      native_index: state.native_index,
      walk_idx: state.walk_idx,
      native_clip: state.native_clip,
      motion: state.motion,
      speed: state.speed,
      arm_posture: state.arm_posture,
      arm_space: state.arm_space,
      arm_swing: state.arm_swing,
      view: state.view,
      check: state.check,
    };
  }

  async function applyCompare(slot) {
    const snap = slot === "A" ? state.compareA : state.compareB;
    if (!snap) return;
    if (state.selectedId !== snap.id || !state.ready) await selectAsset(snap.id, { scrollIntoView: true });
    if (!state.ready || state.selectedId !== snap.id) return;
    useBlood();
    const { id, name, clip, time, duration, scale, camera, renderer, ...settings } = snap;
    const reference = slot === "B" && byId("match-a").checked ? state.compareA : null;
    if (reference) {
      for (const key of ["view", "check", "backdrop", "depth", "scale_ref"]) settings[key] = reference[key];
    }
    Object.assign(state, settings, { paused: true });
    state.activeSlot = slot;
    pushAllParams();
    const pose = reference?.duration ? duration * reference.time / reference.duration : time;
    const view = reference?.camera || camera;
    const zoom = reference ? scale / reference.scale : 1;
    host.setParam(PARAM.SEEK, pose);
    host.setParam(PARAM.AZIMUTH, view.azimuth);
    host.setParam(PARAM.ELEVATION, view.elevation);
    host.setParam(PARAM.DISTANCE, view.distance * zoom);
    if (view.ortho) host.setParam(PARAM.ORTHO, view.ortho * zoom);
    updateClock(host.tell().game);
    if (renderer === "F3D") await useF3D();
    renderInspector();
  }

  let activeFetchAbort = null;

  async function selectAsset(id, { scrollIntoView = false } = {}) {
    const asset = state.assets.find((a) => a.id === id);
    if (!asset) return;

    const reopen = state.renderer === "F3D";
    if (host) useBlood();
    if (state.ready) saveCurrentAssetState();
    state.ready = false;
    canvas.style.visibility = "hidden";
    copyFallback.classList.add("hidden");
    state.selectedId = asset.id;
    restoreAssetState(asset);
    if (asset.rig !== "humanoid" && state.arm_posture === 4) state.arm_posture = 0;
    hideError();

    // Update selection highlights immediately for snappy UI feedback.
    for (const card of assetGrid.querySelectorAll(".asset-card")) {
      const sel = card.dataset.id === asset.id;
      card.classList.toggle("selected", sel);
      card.setAttribute("aria-selected", sel ? "true" : "false");
      if (sel && scrollIntoView) {
        card.closest("details").open = true;
        card.scrollIntoView({ block: "nearest" });
      }
    }
    renderInspector();

    if (!host || !host.isReady()) return;

    if (activeFetchAbort) activeFetchAbort.abort();
    const controller = new AbortController();
    activeFetchAbort = controller;
    const gen = host.nextLoadGen();

    const cached = getCachedGlb(asset.id);
    const needsFetch = !cached;
    let countedFetch = false;

    if (needsFetch) {
      glbCacheMisses++;
      showLoading(`Loading ${asset.name}…`);
    } else {
      hideLoading();
    }

    try {
      const files = new Map();
      if (cached) {
        files.set("asset.glb", cached.bytes);
      } else if (needsFetch) {
        countedFetch = true;
        assetFetchInFlight++;
        try {
          const resp = await fetch(`/api/asset/${encodeURIComponent(asset.id)}`, {
            headers: authHeaders(),
            signal: controller.signal,
          });
          if (!resp.ok) {
            const detail = await resp.json().catch(() => ({}));
            throw new Error(`${asset.name}: ${detail.hint || detail.error || `HTTP ${resp.status}`}`);
          }
          if (!host.isCurrentGen(gen)) return;
          const hdrRig = resp.headers.get("X-Asset-Rig");
          const hdrHeight = resp.headers.get("X-Asset-Height");
          const hdrTris = resp.headers.get("X-Asset-Triangles");
          const prevRig = asset.rig;
          if (hdrRig) {
            const r = hdrRig.toLowerCase();
            if (["humanoid", "custom", "static", "rigid"].includes(r)) asset.rig = r;
          }
          if (hdrHeight && Number(hdrHeight) > 0) asset.height_m = Number(hdrHeight);
          if (hdrTris && Number(hdrTris) > 0) asset.tris = Number(hdrTris);
          if (asset.rig !== prevRig) renderAssetGrid();
          const glbBytes = new Uint8Array(await resp.arrayBuffer());
          if (!host.isCurrentGen(gen)) return;
          const magicCheck = validateGlbMagic(glbBytes.buffer);
          if (!magicCheck.ok) throw new Error(`${asset.name}: ${magicCheck.error}`);
          asset.digest = resp.headers.get("ETag")?.replaceAll('"', "");
          Object.assign(asset, glbFacts(glbBytes));
          setCachedGlb(asset.id, { bytes: glbBytes });
          files.set("asset.glb", glbBytes);
        } finally {
          if (countedFetch) {
            assetFetchInFlight = Math.max(0, assetFetchInFlight - 1);
            drainThumbQueue();
          }
        }
      }

      if (!host.isCurrentGen(gen)) return;
      const sceneJson = buildSceneJson(asset);
      files.set("scene.json", TEXT_ENCODER.encode(JSON.stringify(sceneJson)));

      const result = await host.loadScene(files, "scene.json", gen);
      if (result.stale || !host.isCurrentGen(gen)) return;
      if (!result.ok) {
        showError(result.error || `Failed to load ${asset.name}.`);
        return;
      }
      const game = host.tell()?.game;
      if (!game?.camera) throw new Error("Studio inspection state unavailable. Rebuild Studio.");
      asset.info = game;
      asset.tris = game.triangles;
      asset.rig = game.rig;
      asset.clips = game.native_clips;
      if (asset.action || state.native_index >= asset.clips.length || (asset.rig !== "humanoid" && state.native_index == null)) {
        state.native_index = asset.clips.length ? 0 : null;
      }
      state.native_clip = asset.clips[state.native_index] || "";
      pushAllParams();
      state.ready = true;
      canvas.style.visibility = "";
      renderInspector();
      updateClock(host.tell().game);
      if (reopen && !renderer.disabled) await useF3D();
    } catch (err) {
      if (err?.name === "AbortError") return;
      if (host.isCurrentGen(gen)) {
        showError(err?.message || `Failed to load ${asset.name}.`);
      }
    } finally {
      if (needsFetch && host.isCurrentGen(gen)) hideLoading();
    }
  }

  function stepSelection(delta) {
    const list = [...assetGrid.querySelectorAll("details[open] .asset-card")];
    if (!list.length) return;
    const idx = list.findIndex(card => card.dataset.id === state.selectedId);
    const nextIdx = idx < 0 ? 0 : Math.max(0, Math.min(list.length - 1, idx + delta));
    if (list[nextIdx].dataset.id !== state.selectedId) {
      selectAsset(list[nextIdx].dataset.id, { scrollIntoView: true });
    }
  }

  async function handleDroppedFiles(dataTransfer) {
    const { files, sawNonGlbOnly } = await collectDroppedGlbFiles(dataTransfer);
    if (!files.length) {
      if (sawNonGlbOnly) {
        showError("Only .glb (glTF 2.0 binary) files are supported.");
      } else {
        showError("No .glb files found in dropped folder.");
      }
      return;
    }

    hideError();
    const uploadedAssets = [];
    const errors = [];
    let firstUploadedId = "";

    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        showLoading(files.length > 1 ? `Uploading ${i + 1}/${files.length}…` : `Uploading ${file.name}…`);
        try {
          const buffer = await file.arrayBuffer();
          const check = validateGlbMagic(buffer);
          if (!check.ok) {
            errors.push(`${file.name}: ${check.error}`);
            continue;
          }
          const resp = await fetch("/api/upload", {
            method: "POST",
            headers: authHeaders({
              "Content-Type": "model/gltf-binary",
              "X-Filename": file.name,
            }),
            body: buffer,
          });
          if (!resp.ok) {
            errors.push(`${file.name}: Upload failed (${resp.status}).`);
            continue;
          }
          const uploaded = normalizeAsset(await resp.json());
          glbCache.delete(uploaded.id);
          uploadedAssets.push(uploaded);
          if (!firstUploadedId) firstUploadedId = uploaded.id;
        } catch (err) {
          errors.push(`${file.name}: ${err?.message || "Failed to upload GLB."}`);
        }
      }

      if (uploadedAssets.length > 0) {
        const uploadedIds = new Set(uploadedAssets.map((a) => a.id));
        state.assets = [...uploadedAssets, ...state.assets.filter((a) => !uploadedIds.has(a.id))];
        renderAssetGrid();
        await refreshCatalog({ silent: true });
        const targetId = state.assets.some((a) => a.id === firstUploadedId) ? firstUploadedId : state.assets[0]?.id;
        if (targetId) await selectAsset(targetId, { scrollIntoView: true });
      }

      if (errors.length > 0) {
        showError(errors.length === 1 ? errors[0] : `${errors.length} file(s) skipped: ${errors[0]}`);
      }
    } finally {
      hideLoading();
    }
  }

  function recipe() {
    return state.ready ? formatAgentRecipe(state, currentAsset(), host.tell().game) : "";
  }

  async function copyRecipe() {
    const text = recipe();
    if (!text) return "";
    let copied = false;
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch {
        copied = false;
      }
    }
    if (copied) {
      copyFallback.classList.add("hidden");
      btnCopy.classList.add("copied");
      iconCopy.classList.add("hidden");
      iconCheck.classList.remove("hidden");
      copyLabel.textContent = "Copied recipe!";
      clearTimeout(copyResetTimer);
      copyResetTimer = setTimeout(() => {
        btnCopy.classList.remove("copied");
        iconCopy.classList.remove("hidden");
        iconCheck.classList.add("hidden");
        copyLabel.textContent = "Copy for Agent";
      }, 2000);
    } else {
      copyFallbackText.value = text;
      copyFallback.classList.remove("hidden");
      copyFallbackText.focus();
      copyFallbackText.select();
    }
    return text;
  }

  // Event wiring: Topbar
  viewSeg.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-view]");
    if (!btn || btn.disabled) return;
    state.view = Number(btn.dataset.view);
    state.activeSlot = null;
    renderInspector();
    host?.setParam(PARAM.VIEW, state.view);
  });

  checkSeg.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-check]");
    if (!btn) return;
    state.check = Number(btn.dataset.check);
    state.activeSlot = null;
    renderInspector();
    host?.setParam(PARAM.CHECK, state.check);
  });

  btnScaleRef.addEventListener("click", () => {
    state.scale_ref = state.scale_ref ? 0 : 1;
    renderInspector();
    host?.setParam(PARAM.SCALE_REF, state.scale_ref);
  });

  btnBackdrop.addEventListener("click", () => {
    if (btnBackdrop.disabled) return;
    state.backdrop = (state.backdrop + 1) % BACKDROP_LABELS.length;
    renderInspector();
    host?.setParam(PARAM.BACKDROP, state.backdrop);
  });

  btnResetView.addEventListener("click", () => {
    host?.trigger(CMD.RESET_CAMERA);
  });

  // Event wiring: Left Pane
  searchInput.addEventListener("input", () => {
    state.filterSearch = searchInput.value;
    renderAssetGrid();
  });

  projectFilter.addEventListener("change", () => {
    state.filterProject = projectFilter.value;
    state.filterCategory = "";
    state.filterTag = "";
    state.filterRig = "all";
    renderAssetGrid();
  });

  categoryFilter.addEventListener("change", () => {
    state.filterCategory = categoryFilter.value;
    state.filterTag = "";
    state.filterRig = "all";
    renderAssetGrid();
  });

  tagFilter.addEventListener("change", () => {
    state.filterTag = tagFilter.value;
    renderAssetGrid();
  });

  btnFolders.addEventListener("click", () => {
    const opening = folderPanel.classList.contains("hidden");
    folderPanel.classList.toggle("hidden", !opening);
    btnFolders.setAttribute("aria-expanded", opening ? "true" : "false");
    if (opening) folderPathInput.focus();
  });

  btnRefresh.addEventListener("click", () => {
    refreshCatalog();
  });

  btnAddFolder.addEventListener("click", () => {
    addFolder(folderPathInput.value);
  });

  folderPathInput.addEventListener("input", () => {
    if (!folderError.classList.contains("hidden")) hideFolderError();
  });

  folderPathInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      addFolder(folderPathInput.value);
    }
  });

  btnBrowseFolder.addEventListener("click", async () => {
    btnBrowseFolder.disabled = true;
    hideFolderError();
    try {
      const resp = await fetch("/api/pick-folder", {
        method: "POST",
        headers: authHeaders(),
      });
      if (!resp.ok) throw new Error(`Folder picker failed (${resp.status}).`);
      const data = await resp.json();
      if (!data?.supported) {
        state.pickerSupported = false;
        renderFolders();
        return;
      }
      if (!data.cancelled && data.path) {
        await addFolder(data.path);
      }
    } catch (err) {
      showFolderError(err?.message || "Could not open folder picker.");
    } finally {
      btnBrowseFolder.disabled = false;
    }
  });

  rigFilters.addEventListener("change", () => {
    state.filterRig = rigFilters.value;
    renderAssetGrid();
  });

  // Event wiring: Viewport playback
  function seek(time, paused = true) {
    state.paused = paused;
    state.activeSlot = null;
    host.setParam(PARAM.PAUSED, Number(paused));
    host.setParam(PARAM.SEEK, time);
    updateClock(host.tell().game);
    renderInspector();
  }
  timeline.addEventListener("input", () => seek(Number(timeline.value)));
  function stepFrame(delta) {
    const time = host.tell().game.time;
    seek(currentAsset().action ? (Math.round(time * 60) + delta) / 60 : time + delta / 60);
  }
  byId("previous-frame").onclick = () => stepFrame(-1);
  byId("next-frame").onclick = () => stepFrame(1);
  byId("restart").onclick = () => seek(0, state.paused);
  byId("loop").onclick = () => {
    state.loop = !state.loop;
    host.setParam(PARAM.LOOP, Number(state.loop));
    renderInspector();
  };
  ground.onchange = () => {
    state.ground = Math.max(0, Math.min(20, Number(ground.value)));
    host.setParam(PARAM.GROUND, state.ground);
    renderInspector();
  };
  decision.onchange = () => { state.decision = decision.value; };
  btnPlayPause.addEventListener("click", () => {
    const game = host.tell().game;
    if (state.paused && game.time >= game.duration) return seek(0, false);
    state.paused = !state.paused;
    renderInspector();
    host?.setParam(PARAM.PAUSED, state.paused ? 1 : 0);
  });

  // Event wiring: Drag & drop (window-wide with depth counter so zero flicker)
  const hasFiles = (dt) => Boolean(dt && Array.from(dt.types || []).includes("Files"));
  window.addEventListener("dragenter", (e) => {
    if (!hasFiles(e.dataTransfer)) return;
    e.preventDefault();
    dragDepth++;
    dropOverlay.classList.remove("hidden");
  });
  window.addEventListener("dragover", (e) => {
    if (!hasFiles(e.dataTransfer)) return;
    e.preventDefault();
  });
  window.addEventListener("dragleave", (e) => {
    if (!hasFiles(e.dataTransfer)) return;
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) dropOverlay.classList.add("hidden");
  });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e.dataTransfer)) return;
    e.preventDefault();
    dragDepth = 0;
    dropOverlay.classList.add("hidden");
    handleDroppedFiles(e.dataTransfer);
  });

  // Event wiring: Right Pane
  humanoidMotionList.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-walk]");
    if (!btn) return;
    chooseClip(null, Number(btn.dataset.walk));
  });

  motionSeg.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-motion]");
    if (!btn) return;
    state.motion = Number(btn.dataset.motion);
    if (state.motion && state.native_clip && !state.ground) {
      state.ground = 1;
      host.setParam(PARAM.GROUND, state.ground);
    }
    state.activeSlot = null;
    renderInspector();
    host?.setParam(PARAM.MOTION, state.motion);
  });

  btnHit.addEventListener("click", () => {
    host?.trigger(CMD.HIT);
  });

  postureSeg.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-posture]");
    if (!btn || sectionArms.classList.contains("is-disabled")) return;
    state.arm_posture = Number(btn.dataset.posture);
    state.activeSlot = null;
    renderInspector();
    host?.setParam(PARAM.ARM_POSTURE, state.arm_posture);
  });

  function bindSlider(input, key, paramId, updateFn, scale = 1, defaultVal = 0) {
    input.addEventListener("input", () => {
      state[key] = Number(input.value);
      state.activeSlot = null;
      updateFn();
      host?.setParam(paramId, state[key] * scale);
    });
    input.addEventListener("dblclick", () => {
      state[key] = defaultVal;
      state.activeSlot = null;
      updateFn();
      host?.setParam(paramId, state[key] * scale);
    });
  }

  bindSlider(sliderSpeed, "speed", PARAM.SPEED, updateSpeedSlider, 1, 1.0);
  bindSlider(sliderArmSpace, "arm_space", PARAM.ARM_SPACE, updateArmSpaceSlider, 1, 0.0);
  bindSlider(sliderArmSwing, "arm_swing", PARAM.ARM_SWING, updateArmSwingSlider, 0.01, 100);

  btnSaveA.addEventListener("click", () => {
    state.compareA = snapshotCompare();
    state.activeSlot = "A";
    renderInspector();
  });

  btnSaveB.addEventListener("click", () => {
    state.compareB = snapshotCompare();
    state.activeSlot = "B";
    renderInspector();
  });

  compareSeg.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-slot]");
    if (!btn || btn.disabled) return;
    applyCompare(btn.dataset.slot);
  });
  byId("match-a").onchange = () => applyCompare("B");

  noteInput.addEventListener("input", () => {
    state.note = noteInput.value;
  });

  btnCopy.addEventListener("click", () => {
    copyRecipe();
  });

  // Keyboard shortcuts
  window.addEventListener("keydown", (e) => {
    const tag = e.target?.tagName;
    const inText = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable;

    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
      e.preventDefault();
      searchInput.focus();
      searchInput.select();
      return;
    }

    if (e.key === "Escape" && inText) {
      e.target.blur();
      return;
    }

    if (inText) return;

    if (e.key === "/") {
      e.preventDefault();
      searchInput.focus();
      return;
    }

    if (e.key === "ArrowUp") {
      e.preventDefault();
      stepSelection(-1);
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      stepSelection(1);
      return;
    }
    if (e.code === "Space") {
      e.preventDefault();
      btnPlayPause.click();
      return;
    }

    const lower = e.key.toLowerCase();
    if (lower === "v") {
      state.view = (state.view + 1) % VIEW_KEYS.length;
      if (state.renderer === "F3D" && state.view === 1) state.view = 2;
      state.activeSlot = null;
      renderInspector();
      host?.setParam(PARAM.VIEW, state.view);
    } else if (lower === "c" && state.renderer === "Blood") {
      state.check = (state.check + 1) % CHECK_KEYS.length;
      state.activeSlot = null;
      renderInspector();
      host?.setParam(PARAM.CHECK, state.check);
    } else if (lower === "h" && !btnHit.disabled) {
      host?.trigger(CMD.HIT);
    } else if (lower === "r") {
      host?.trigger(CMD.RESET_CAMERA);
    } else if (e.key >= "1" && e.key <= "5" && currentAsset()?.rig === "humanoid" && !currentAsset().action && state.renderer === "Blood") {
      chooseClip(null, Number(e.key) - 1);
    }
  });

  function applyCatalogData(data) {
    const rawAssets = Array.isArray(data?.assets) ? data.assets : [];
    state.assets = rawAssets.map(normalizeAsset);
    state.projects = Array.isArray(data?.projects) ? data.projects.map(String) : [];
    state.folders = Array.isArray(data?.folders) ? data.folders.map(normalizeFolder) : [];
    state.vaultAvailable = Boolean(data?.vault_available);
    state.pickerSupported = Boolean(data?.picker_supported);
    byId("empty-library").classList.toggle("hidden", Boolean(state.assets.length));
    if (!state.assets.length) {
      activeFetchAbort?.abort();
      host?.nextLoadGen();
      canvas.style.visibility = "hidden";
      hideLoading();
    }
    renderFolders();
    renderAssetGrid();
  }

  async function replaceCatalog(data) {
    const previous = currentAsset()?.path;
    if (state.renderer === "F3D") useBlood();
    saveCurrentAssetState();
    clearGlbCache();
    state.ready = false;
    state.compareA = state.compareB = null;
    applyCatalogData(data);
    state.selectedId = state.assets.find(a => a.path === previous)?.id || state.assets[0]?.id || "";
    if (state.selectedId) await selectAsset(state.selectedId);
    else renderInspector();
    if (thumbsEnabled) drainThumbQueue();
  }

  async function refreshCatalog({ silent = false } = {}) {
    if (!silent) {
      btnRefresh.classList.add("is-spinning");
      btnRefresh.disabled = true;
    }
    try {
      const resp = await fetch("/api/refresh", {
        method: "POST",
        headers: authHeaders(),
      });
      if (!resp.ok) throw new Error(`Refresh failed (${resp.status}).`);
      const data = await resp.json();
      await replaceCatalog(data);
      return { ok: true, count: state.assets.length };
    } catch (err) {
      if (!silent) showError(err?.message || "Failed to refresh folders.");
      return { ok: false, error: err?.message || "Failed to refresh folders." };
    } finally {
      if (!silent) {
        btnRefresh.classList.remove("is-spinning");
        btnRefresh.disabled = false;
      }
    }
  }

  async function addFolder(rawPath) {
    const path = String(rawPath || "").trim();
    if (!path) {
      showFolderError("Enter a folder path to connect.");
      folderPathInput.focus();
      return { ok: false, error: "Enter a folder path to connect." };
    }
    hideFolderError();
    btnAddFolder.disabled = true;
    try {
      const resp = await fetch("/api/folders", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ path }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        const msg = data?.error || `Could not add folder (${resp.status}).`;
        showFolderError(msg, data?.hint || "");
        return { ok: false, error: msg, hint: data?.hint || "" };
      }
      folderPathInput.value = "";
      await replaceCatalog(data);
      return { ok: true, folders: state.folders.map((f) => ({ ...f })) };
    } catch (err) {
      const msg = err?.message || "Failed to add folder.";
      showFolderError(msg);
      return { ok: false, error: msg };
    } finally {
      btnAddFolder.disabled = false;
    }
  }

  async function removeFolder(rawPath) {
    const path = String(rawPath || "").trim();
    if (!path) return { ok: false, error: "Missing folder path." };
    hideFolderError();
    try {
      const resp = await fetch("/api/folders", {
        method: "DELETE",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ path }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        const msg = data?.error || `Could not remove folder (${resp.status}).`;
        showFolderError(msg, data?.hint || "");
        return { ok: false, error: msg };
      }
      await replaceCatalog(data);
      return { ok: true, folders: state.folders.map((f) => ({ ...f })) };
    } catch (err) {
      const msg = err?.message || "Failed to remove folder.";
      showFolderError(msg);
      return { ok: false, error: msg };
    }
  }

  // Expose deterministic debug handle for headless verification.
  window.__B3D_STUDIO = {
    getState: () => ({ ...state, asset: currentAsset() }),
    getAssets: () => state.assets.map((a) => ({ ...a })),
    getFolders: () => state.folders.map((f) => ({ ...f })),
    refreshCatalog: () => refreshCatalog(),
    addFolder: (p) => addFolder(p),
    removeFolder: (p) => removeFolder(p),
    getCacheStats: () => ({ size: glbCache.size, hits: glbCacheHits, misses: glbCacheMisses, wasmBytes: host?.memoryBytes() }),
    selectAsset: (id) => selectAsset(id, { scrollIntoView: true }),
    setParam: (keyId, val) => host?.setParam(keyId, val) ?? false,
    trigger: (cmdId) => host?.trigger(cmdId) ?? false,
    tell: () => host?.tell() ?? null,
    getRecipe: recipe,
    copyRecipe: () => copyRecipe(),
  };

  async function loadAssetCatalog() {
    try {
      const resp = await fetch("/api/assets", { headers: authHeaders() });
      if (!resp.ok) throw new Error(`Catalog request failed (${resp.status}).`);
      const data = await resp.json();
      applyCatalogData(data);
    } catch (err) {
      applyCatalogData({});
      showError(err.message);
    }
    state.selectedId = state.assets[0]?.id || "";
    renderInspector();
  }

  async function boot() {
    if (!host) {
      await loadAssetCatalog();
      return;
    }
    try {
      await Promise.all([host.initWasm("./studio.wasm"), loadAssetCatalog()]);
      await selectAsset(state.selectedId);
      thumbsEnabled = true;
      drainThumbQueue();
    } catch (err) {
      thumbsEnabled = true;
      drainThumbQueue();
      showError(err?.message || "Could not start Blood Studio Wasm runtime.");
    }
  }

  boot();
}

if (typeof document !== "undefined" && document.getElementById("gl")) {
  initStudio();
}
