import { build } from "esbuild";
import fs from "node:fs";
const {
  outputFiles: [js],
} = await build({
  entryPoints: ["src/main.tsx"],
  bundle: true,
  minify: true,
  write: false,
  define: { "process.env.NODE_ENV": '"production"' },
});
const html = fs
  .readFileSync("index.html", "utf8")
  .replace(
    '<link href="/src/style.css" rel="stylesheet"></head>',
    () =>
      "<style>" + fs.readFileSync("src/style.css", "utf8") + "</style></head>",
  )
  .replace(
    /<script.*?<\/script>/,
    () =>
      "<script>" + js.text.replaceAll("</script", "<\\/script") + "</script>",
  );
fs.writeFileSync("../ResilienceIQ.html", html);
