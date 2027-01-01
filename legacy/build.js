// Erzeugt static/legacy.js aus derselben Oberfläche, die neue Geräte bekommen.
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { transformAsync } from "@babel/core";
import { parse } from "acorn";
import { build } from "esbuild";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
const source = here("../roxy/app/roxy_app/static/");

const babel = {
  name: "babel",
  setup(setup) {
    setup.onLoad({ filter: /static\/(app|chart)\.js$/ }, async ({ path }) => {
      const { code } = await transformAsync(await readFile(path, "utf8"), {
        filename: path,
        cwd: here("."),
        configFile: false,
        babelrc: false,
        targets: { ios: "9" }, // gilt für Umwandlung und Ergänzungen
        presets: [["@babel/preset-env", { forceAllTransforms: true, modules: false }]],
        plugins: [["babel-plugin-polyfill-corejs3", { method: "usage-global", version: "3.52" }]],
      });
      return { contents: code, resolveDir: here("."), loader: "js" };
    });
    // Die umgewandelten Dateien suchen core-js in diesem Ordner, chart.js aber bei der Quelle.
    setup.onResolve({ filter: /^\.\/chart\.js$/ }, () => ({ path: `${source}chart.js` }));
  },
};

const result = await build({
  stdin: { contents: `import "./shims.js"; import ${JSON.stringify(`${source}app.js`)};`, resolveDir: here(".") },
  bundle: true,
  minify: true,
  write: false,
  target: "es5",
  format: "iife",
  charset: "ascii",
  legalComments: "none",
  plugins: [babel],
});
const code = result.outputFiles[0].text;
parse(code, { ecmaVersion: 5 }); // wirft, wenn etwas Neueres übrig blieb
await writeFile(`${source}legacy.js`, `/* Erzeugt mit legacy/build.js, nicht von Hand ändern. Enthält core-js und whatwg-fetch, siehe THIRD_PARTY.md. */\n${code}`);
console.log(`legacy.js: ${Math.round(code.length / 1024)} KB`);
