// Draw the home screen icons in icons/ from icons/icon.svg, which follows LedgerAI's icon style.
// Run with: node tools/make_icons.mjs  (needs Playwright with Chromium)
// The drawing fills the whole square, because phones cut the corners themselves, and keeps Pip
// inside the central 80% circle that Android may crop to.
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const dir = fileURLToPath(new URL('../icons/', import.meta.url));
const svg = await readFile(dir + 'icon.svg', 'utf8');
const browser = await chromium.launch();
const page = await browser.newPage();
for (const [file, size] of [['icon-192.png', 192], ['apple-touch-icon.png', 180]]) {
  await page.setViewportSize({ width: size, height: size });
  await page.setContent(`<style>body{margin:0}svg{display:block;width:100vw;height:100vh}</style>${svg}`);
  await page.screenshot({ path: dir + file });
}
await browser.close();
