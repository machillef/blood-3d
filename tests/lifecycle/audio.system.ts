import { choice, expect, test } from "@anomaly/tear/mbt";
import { browser } from "@anomaly/tear-browser";

type Action = "hide" | "show" | "lose" | "restore";
type State = { hidden: boolean; lost: boolean };

const web = browser({
  dir: new URL("../../dist/", import.meta.url),
  url: "/starter.html#manual",
  viewport: { width: 384, height: 216 },
  // Tear disallows a live audio clock. Keep the real Web Audio graph and
  // observe the requests made by the host, without playing any samples.
  initScript: `window.AudioContext = class extends OfflineAudioContext {
    constructor() { super(1, 1, 48000); window.audio = this; }
    async suspend() { this.request = "suspended"; }
    async resume() { this.request = "running"; }
  }`,
  async start(page) {
    await page.waitForFunction(() => "__B3D" in window, null, { timeout: 15000 });
    await page.keyboard.press("a");
    await page.evaluate(async () => {
      const gl = document.querySelector<HTMLCanvasElement>("#gl")!.getContext("webgl2")!;
      if (!gl.getExtension("WEBGL_lose_context")) throw Error("Context loss unavailable");
    });
  },
  async act(page, action: Action) {
    await page.evaluate(async event => {
      if (event === "hide" || event === "show") {
        Object.defineProperty(document, "hidden", { configurable: true, value: event === "hide" });
        document.dispatchEvent(new Event("visibilitychange"));
      } else {
        const canvas = document.querySelector<HTMLCanvasElement>("#gl")!;
        // Extensions cannot be queried between loss and restoration.
        if (event === "lose") window.loss = canvas.getContext("webgl2")!.getExtension("WEBGL_lose_context")!;
        await new Promise<void>(resolve => {
          const type = event === "lose" ? "webglcontextlost" : "webglcontextrestored";
          canvas.addEventListener(type, () => resolve(), { once: true });
          if (event === "lose") window.loss.loseContext();
          else window.loss.restoreContext();
        });
      }
    }, action);
  },
  observe: page => page.evaluate(() => ({
    hidden: document.hidden,
    lost: document.querySelector<HTMLCanvasElement>("#gl")!.getContext("webgl2")!.isContextLost(),
    audio: window.audio.request,
  })),
});

declare global {
  interface Window { audio: { request: string }; loss: WEBGL_lose_context }
}

export default test<{ web: Action }, State, { web: typeof web }>({
  id: "webgl-audio",
  maxSteps: 6,
  hosts: { web },
  state: () => ({ hidden: false, lost: false }),
  choices({ state }) {
    return [choice({ web: state.hidden ? "show" : "hide" } as const),
            choice({ web: state.lost ? "restore" : "lose" } as const)];
  },
  act({ state, hosts }, { web: event }) {
    if (event === "hide" || event === "show") state.hidden = event === "hide";
    else state.lost = event === "lose";
    hosts.web.send(event);
  },
  check({ snapshots, state }) {
    const observed = snapshots.web as State & { audio: string };
    expect(observed.hidden, "visibility").toEqual(state.hidden);
    expect(observed.lost, "context").toEqual(state.lost);
    expect(observed.audio, "audio-state").toEqual(state.hidden || state.lost ? "suspended" : "running");
  },
});
