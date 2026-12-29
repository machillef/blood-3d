// Process adapter for the shared Blood play command. Runs the project's own code.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { accessSync, constants, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { findChrome } from "./cdp.mjs";

const root = process.cwd();
const env = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
  /^(PATH|HOME|LANG|LD_LIBRARY_PATH|TMPDIR|XDG_(RUNTIME_DIR|CACHE_HOME)|BLOOD_(DB|JOBS|CC|WASM_LD|PKG_CACHE|STD_STORE)|B3D_(CHROME|GPU|SOFTWARE))$/.test(key)));
// Desktop clients can start servers without the shell's PATH.
env.PATH = `${env.PATH ?? "/usr/bin"}:${env.HOME}/.blood/bin`;
env.BLOOD_OFFLINE = "1";
env.BLOOD_NO_VERDICT_CACHE = "1";
const digest = data => createHash("sha256").update(data).digest("hex");

function check(ok, message) {
  if (!ok) throw new Error(message);
}

function run(program, args) {
  const p = spawnSync(program, args, { env, encoding:"utf8", maxBuffer: 2 << 20, stdio:["ignore","pipe","pipe"] });
  if (p.error?.code === "ENOENT") throw new Error(`Install ${program} or put it on PATH`);
  if (p.error) throw p.error;
  check(!p.signal, `Stopped by ${p.signal}`);
  return p;
}

function needsClang(output) {
  check(!output.includes("could not start clang"),
    "Compiling a game needs Clang 16 or later and wasm-ld. Install the packages clang and lld, then try again");
}

// Use the desktop GPU when this user can open one. CI and plain servers have none.
function desktopGPU() {
  try {
    return readdirSync("/dev/dri").some(name => {
      if (!name.startsWith("renderD")) return false;
      try { accessSync(`/dev/dri/${name}`, constants.R_OK | constants.W_OK); return true; } catch { return false; }
    });
  } catch { return false; }
}

function play(request) {
  check(fileURLToPath(import.meta.url) === resolve("engine/tools/play.mjs"), "Run from the external game with a local engine checkout");
  for (const dir of ["game","engine","build","dist"]) {
    if (dir === "build" || dir === "dist") mkdirSync(dir, { recursive:true });
    check(realpathSync(dir) === resolve(dir), `Expected a local ${dir} directory`);
  }
  const name = readFileSync("game/package.blood","utf8").match(/^\s*name:\s*"([a-z][a-z0-9_]*)"/m)?.[1];
  check(name && lstatSync("package.lock").isFile(), "Expected a prepared game package and lock");
  let revision;
  if (existsSync(".git")) {
    const pin = run("git", ["rev-parse","--verify",":engine"]);
    const checkout = run("git", ["-C","engine","rev-parse","--verify","HEAD"]);
    check(!pin.status && !checkout.status && pin.stdout === checkout.stdout, "Use the engine revision staged in the game gitlink");
    revision = checkout.stdout.trim();
  }
  const compiler = run("blood", ["--version"]).stdout.trim();
  const version = readFileSync("workspace.blood","utf8").match(/toolchain:\s*"([^"]+)"/)?.[1];
  check(version && compiler.split(" ")[1] === version, `Expected Blood ${version}; found ${compiler}`);
  const locked = run("blood", ["pkg","fetch","--offline","--frozen"]);
  check(locked.status === 0, `Prepare the matching package.lock and offline cache: ${locked.stderr || locked.stdout}`);
  const workspace = { revision, compiler, lockSha256:digest(readFileSync("package.lock")) };
  if (request.test) {
    check(request.test.length <= 200 && !request.test.startsWith("-"), "Use a short test name");
    const p = run("blood", ["test","game/","--offline","-k",request.test]);
    const output = p.stdout + p.stderr;
    needsClang(output);
    const counts = Object.fromEntries([...output.matchAll(/\b(picked|executed|passed|failed|skipped|refused)=(\d+)/g)]
      .map(([,key,value]) => [key,Number(value)]));
    const complete = counts.executed > 0 && counts.executed === counts.picked && counts.skipped === 0 && counts.refused === 0;
    const status = counts.failed > 0 ? "failed" :
      complete && p.status === 0 && counts.passed === counts.executed ? "passed" : "inconclusive";
    return { status, workspace, test:request.test, counts, output:output.slice(-4096) };
  }
  let input = request.keys;
  if (request.script !== undefined) {
    check(/^game\/[\w.-]+\.keys$/.test(request.script) && lstatSync(request.script).isFile()
      && lstatSync(request.script).size <= 65536, "Expected a regular game/*.keys file up to 64 KiB");
    input = readFileSync(request.script,"utf8").trim();
  }
  if (request.actions) {
    for (const step of request.actions) {
      for (const field of ["move","pointer"]) if (field in step) {
        const xy = step[field];
        check(Array.isArray(xy) && xy.length === 2 && xy.every((v,i) => Number.isInteger(v) && v >= 0 && v < [1280,720][i]),
          "Expected a point in the 1280x720 viewport");
      }
      if ("click" in step) check(typeof step.click === "string" && step.click.trim() && step.click.length <= 150, "Expected a button name");
      if ("key" in step) check(typeof step.key === "string" && /^(?:[a-z0-9]|Arrow(?:Up|Down|Left|Right)|Space|Escape|Enter|Tab)$/.test(step.key), "Unsupported key");
    }
    input = JSON.stringify(request.actions);
  }
  check(input?.trim(), "Empty input");
  check(!request.pairs || request.inspect, "pairs requires inspect");
  env.B3D_CHROME = findChrome(env);
  if (!env.B3D_GPU && !env.B3D_SOFTWARE && desktopGPU()) env.B3D_GPU = "auto";
  // Repack always includes current assets. The builder refuses stale compiled inputs.
  const build = ["--game",name,"web"];
  let p = run("engine/tools/build.sh", [...build,"--repack"]);
  if (p.status && p.stdout.includes('"stale_build"')) p = run("engine/tools/build.sh", build);
  needsClang(p.stderr);
  check(p.status === 0, `Build failed: ${p.stdout} ${p.stderr}`);
  const {html, htmlSha256, mode} = JSON.parse(p.stdout);
  check(html === `dist/${name}.html` && htmlSha256 === digest(readFileSync(html)), "Missing or stale standalone build");
  const dir = mkdtempSync("build/play-");
  const flags = request.actions ? [`--actions=${input}`] : [`--keys=${input}`,`--at=${request.at.join(",")}`];
  if (request.inspect) flags.push(`--inspect=${request.inspect}`);
  if (request.pairs) flags.push("--without-fx","--without-actors");
  const game = run(process.execPath, ["engine/tools/web-frame.mjs",html,dir,"--quality","ultra",...flags]);
  check(game.status === 0, `Capture failed: ${game.stderr}${env.B3D_GPU === "auto" ? " (B3D_SOFTWARE=1 skips the desktop GPU)" : ""}`);
  const report = `${dir}/report.json`;
  const r = JSON.parse(readFileSync(report,"utf8"));
  const replay = digest(request.actions ? `actions:${input}` : input);
  const expected = request.actions ? request.actions.reduce((a,s) => [...a,a.at(-1)+s.ticks],[0]) : request.at;
  const ticks = r.frames.map(f => f.tick);
  check(!r.incomplete && r.htmlSha256 === htmlSha256 && r.replaySha256 === replay &&
    ticks.length === expected.length && ticks.every((t,i) => t === expected[i]), "Capture does not match build, inputs or requested ticks");
  return { status:"measured", workspace, build:mode, input:request.actions ? "page" : "script", renderer:r.renderer,
    sequence:{ report, ticks, html_sha256:htmlSha256, replay_sha256:replay, actors:request.inspect ? {} : undefined },
    frames:r.frames.map(({tick,game,controls,recipient}) => ({tick,game,controls,recipient})) };
}

try {
  console.log(JSON.stringify(play(JSON.parse(process.argv[2]))));
} catch (e) {
  console.log(JSON.stringify({error:{code:"play_failed",says:e.message.slice(0,4096),
    hint:"Check the inputs and project prerequisites. No capture from this call can be accepted."}}));
}
