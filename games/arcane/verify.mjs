// Player-facing checks at 1280x720. Use the displayed controls, not their key bindings.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";

export async function verifyArcane(page, url, dir, errors) {
  const report = { browser: page.context().browser().version(), node: process.version, frames: [] };
  const button = name => page.getByRole("button", { name });
  const step = ticks => page.evaluate(n => {
    window.__B3D.advance(n, true);
    return window.__B3D.tell();
  }, ticks);
  const capture = async (name, ticks, clip) => {
    const { tick, game } = await step(ticks);
    report.frames.push({ name, tick, game });
    return page.screenshot({ path: join(dir, `arcane-${name}.png`), clip });
  };
  const balance = async (gold, towers) => {
    const { game } = report.frames.at(-1);
    assert.deepEqual([game.gold, game.towers, game.wave], [gold, towers, 0]);
    const stat = page.locator("#hud-stats > :first-child");
    assert.ok(await stat.isVisible());
    assert.equal((await stat.innerText()).trim().split(/\s/)[0], String(gold));
  };
  try {
    Object.assign(report, await page.evaluate(() => {
      const gl = document.querySelector("#gl").getContext("webgl2");
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      return { renderer: gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER),
        viewport: [innerWidth, innerHeight], dpr: devicePixelRatio, quality: window.__B3D.quality?.() };
    }));
    await button(/^(Play|Defend the crystal)/).click();
    await capture("empty", 60);
    await balance(170, 0);
    await page.mouse.click(574, 441);
    await step(2);
    const arcane = button(/Arcane/);
    assert.equal(await arcane.locator("b").innerText(), "60");
    await arcane.click();
    await step(35);
    await page.mouse.click(574, 441);
    await capture("offer", 2);
    await balance(110, 1);
    const sell = button(/^Sell/);
    assert.ok(await sell.locator("b").isVisible(), "The Sell refund must be visible");
    assert.equal(await sell.locator("b").innerText(), "+42");
    await sell.click();
    await capture("sold", 3);
    await balance(152, 0);

    // The lead enemy crosses this rectangle on the first bend. Compare with
    // the same stretch of road before it arrives, independent of the pose hash.
    await button(/^Start/).click();
    await page.mouse.move(640, 360);
    const lane = { x: 315, y: 240, width: 80, height: 78 };
    const road = await capture("road", 70, lane);
    for (let i = 0; i < 5; i++) {
      const png = await capture(`lane-${i}`, i ? 1 : 88, lane);
      const frame = report.frames.at(-1);
      assert.equal(frame.tick, report.frames.at(-2).tick + (i ? 1 : 88));
      assert.equal(frame.game.enemies, 2);
      frame.changed = await page.evaluate(async images => {
        const [a, b] = await Promise.all(images.map(async bytes => {
          const image = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
          const ctx = new OffscreenCanvas(image.width, image.height).getContext("2d");
          ctx.drawImage(image, 0, 0);
          return ctx.getImageData(0, 0, image.width, image.height).data;
        }));
        let changed = 0;
        for (let j = 0; j < a.length; j += 4)
          if (Math.abs(a[j] - b[j]) > 55 || Math.abs(a[j+1] - b[j+1]) > 55 ||
              Math.abs(a[j+2] - b[j+2]) > 55) changed++;
        return changed;
      }, [new Uint8Array(road), new Uint8Array(png)]);
      assert.ok(frame.changed >= 400 && frame.changed <= 3600,
        `Check the first enemy at tick ${frame.tick}: ${frame.changed} changed pixels`);
    }
    assert.equal(await page.evaluate(() => document.querySelector("#gl").getContext("webgl2").getError()), 0);

    // A normal animation loop must also accept a real click and keep ticking.
    await page.goto("about:blank");
    await page.goto(url);
    await button(/^(Play|Defend the crystal)/).click();
    await page.waitForFunction(() => window.__B3D.tell().game.phase === "play");
    const start = await page.evaluate(() => window.__B3D.tell().tick);
    await page.waitForFunction(t => window.__B3D.tell().tick > t, start);
    assert.deepEqual(errors, []);
    report.live = true;
  } catch (error) {
    report.failure = error.message;
    await page.screenshot({ path: join(dir, "arcane-failure.png"), timeout: 3000 }).catch(() => {});
    throw error;
  } finally {
    writeFileSync(join(dir, "arcane.json"), JSON.stringify(report, null, 2) + "\n");
  }
}
