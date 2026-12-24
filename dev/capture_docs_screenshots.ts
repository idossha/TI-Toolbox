/**
 * Re-take the documentation website's app pictures from the real app on a demo project.
 *
 *   cd desktop && npx tsx ../dev/capture_docs_screenshots.ts --project DIR [--fill] [-g TITLE]
 *
 * The pictures may show only the public SimNIBS example heads, so DIR is a demo project made of
 * ernie and MNI152, never a maintainer dataset. Making one (APFS clones cost no disk; any project
 * that holds the example data works as the source, e.g. one where Overview ▸ Add example data ran):
 *
 *   SRC=/path/to/project-with-examples; DIR=~/ti-study
 *   mkdir -p $DIR/derivatives/SimNIBS/sub-ernie $DIR/derivatives/fastsurfer $DIR/code/ti-toolbox/config
 *   cp -cR $SRC/sub-ernie $SRC/sub-MNI152 $DIR/
 *   cp -cR $SRC/derivatives/SimNIBS/sub-ernie/m2m_ernie $DIR/derivatives/SimNIBS/sub-ernie/
 *   cp -cR $SRC/derivatives/SimNIBS/sub-MNI152 $DIR/derivatives/SimNIBS/
 *   cp -cR $SRC/derivatives/fastsurfer/sub-ernie $DIR/derivatives/fastsurfer/   # the thalamus atlas
 *   # ernie's EEG10-10_UI_Jurak_2007 leadfield (Optimizer ▸ Generate leadfield, ~20 min) in
 *   # $DIR/derivatives/SimNIBS/sub-ernie/leadfields/, and the study's montage:
 *   echo '{"nets":{"EEG10-10_UI_Jurak_2007.csv":{"uni_polar_montages":{"Thalamus":[["FT7","P7"],["FT8","P8"]]},"multi_polar_montages":{}}}}' \
 *     > $DIR/code/ti-toolbox/config/montage_list.json
 *   grep -rIl -e /Users/ -e /home/ $DIR   # logs and FreeSurfer stats can carry a home folder
 *
 * Then, once, `--fill`: through the pages it runs the Thalamus simulation, one analysis and one
 * small ex-search, one job at a time (~30 min under emulation); answer Overview's example-data
 * question first (Not now) so it does not cover the window. Then run again without `--fill` for
 * the pictures: that run is read-only against the project.
 *
 * Which server:
 * - by default the dev container for DIR, exactly as `npm run dev` does (desktop/.env.dev and
 *   TIT_DEV_* apply), started if needed and stopped afterwards only if this run started it;
 * - or a container you started yourself, when TIT_E2E_SERVER_URL and TIT_E2E_TOKEN are set (DIR
 *   is then the host folder it mounts). Its LOCAL_PROJECT_DIR is the path Overview prints, so give
 *   it one a reader may see, e.g. `-e LOCAL_PROJECT_DIR=/data/ti-study`; TIT_NO_TELEMETRY=1 keeps
 *   the runs out of the usage counts.
 *
 * The run builds the app with scene hooks, runs `tests/e2e/real/docs-shots.spec.ts` offscreen
 * under /tmp/tit-e2e.lock (it exits at once if another lane holds the lock: wait and retry), then
 * restores the plain build. Output: docs/assets/imgs/v3/*.png (2000 px wide for a full window) and
 * docs/assets/imgs/home/app-<step>-{light,dark}.webp (the home page's pipeline, `-g "Home"` and
 * the Simulator's). Read every picture before committing it.
 */
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { loadDevConfig } from "../desktop/scripts/devEnv";
import { DESKTOP_DIR, ensureDevStack, stopDevStack } from "../desktop/scripts/devStack";

function run(cmd: string[], env: NodeJS.ProcessEnv = process.env): number {
  const res = spawnSync(cmd[0], cmd.slice(1), { cwd: DESKTOP_DIR, env, stdio: "inherit" });
  return res.status ?? 1;
}

async function main(argv: string[]): Promise<number> {
  const i = argv.indexOf("--project");
  const fill = argv.includes("--fill");
  const shell = i >= 0 ? { ...process.env, TIT_DEV_PROJECT_DIR: argv[i + 1] } : process.env;
  const extra = (i >= 0 ? [...argv.slice(0, i), ...argv.slice(i + 2)] : argv).filter((a) => a !== "--fill");
  const config = loadDevConfig(DESKTOP_DIR, shell);
  const own = process.env.TIT_E2E_SERVER_URL && process.env.TIT_E2E_TOKEN;
  const stack = own
    ? { origin: process.env.TIT_E2E_SERVER_URL as string, token: process.env.TIT_E2E_TOKEN as string, attached: true }
    : await ensureDevStack(config);
  const bin = (name: string) => join(DESKTOP_DIR, "node_modules", ".bin", name);
  // Nonblocking, like dev/verify_release.py: a held lock means another lane is mid-run.
  const lock = existsSync("/usr/bin/flock") ? ["flock", "-n"] : ["lockf", "-t", "0"];
  let code = 1;
  try {
    code = run([bin("electron-vite"), "build"], { ...process.env, VITE_SCENE_HOOKS: "1" });
    if (code === 0) {
      code = run(
        [...lock, "/tmp/tit-e2e.lock", bin("playwright"), "test", "--project=real", "tests/e2e/real/docs-shots.spec.ts", ...extra],
        {
          ...process.env,
          TIT_E2E_SERVER_URL: stack.origin,
          TIT_E2E_TOKEN: stack.token,
          TIT_E2E_PROJECT_HOST: config.projectDir,
          TIT_E2E_OFFSCREEN: "1",
          ...(fill ? { TIT_DOCS_FILL: "1" } : {}),
        },
      );
    }
  } finally {
    run([bin("electron-vite"), "build"]);
    if (!stack.attached) await stopDevStack(config);
  }
  return code;
}

void main(process.argv.slice(2)).then(
  (code) => process.exit(code),
  (err: unknown) => {
    console.error(`[docs-shots] ${err instanceof Error ? err.message : String(err)}`);
    process.exit(1);
  },
);
