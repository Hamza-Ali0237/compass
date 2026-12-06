// Captures the README screenshots from a running local Compass.
//
// This is how docs/images/*.png were made. It adds no dependency to the repo:
// install Playwright's core package in a throwaway directory and point it at
// the Chrome you already have.
//
//   mkdir /tmp/shots && cd /tmp/shots && npm init -y && npm i playwright-core
//   cp <repo>/docs/images/capture-screenshots.mjs .
//   node capture-screenshots.mjs <repo>/docs/images http://localhost:8000
//
// Needs the app running with GROQ_API_KEY set (it asks real questions) and the
// evaluation documents at <repo>/backend/eval/docs.
import { chromium } from "playwright-core";
import path from "node:path";

const outDir = path.resolve(process.argv[2] ?? ".");
const base = process.argv[3] ?? "http://localhost:8000";
const docsDir = path.resolve(outDir, "../../backend/eval/docs");
const CHROME = process.env.CHROME_PATH ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const FILES = [
  "gsa-tts-leave.md",
  "gsa-tts-work-schedules.md",
  "gsa-tts-security-incidents.md",
  "nist-sp-800-61r2.pdf",
  "cisa-incident-response-playbooks.pdf",
];

// SCENES=3 retakes only the multi-document shot. Default is all five.
const scenes = new Set((process.env.SCENES ?? "1,2,3,4,5").split(","));
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
page.setDefaultTimeout(180_000);
await page.goto(base);
await page.getByRole("textbox").waitFor();

// 1. Upload the five documents, one at a time.
for (const [i, name] of FILES.entries()) {
  await page.locator('input[type="file"]').setInputFiles(path.join(docsDir, name));
  await page.waitForFunction((n) => document.body.innerText.includes(n), name);
  console.log(`uploaded ${i + 1}/5 ${name}`);
}
await page.waitForTimeout(800);
if (scenes.has("1")) {
  await page.screenshot({ path: path.join(outDir, "01-upload.png"), fullPage: true });
}

// One conversation turn: the block that holds the visitor's question bubble.
const turns = () => page.locator("div.space-y-4:has(> div.flex.flex-col.items-end)");
// Groq's free tier limits tokens per minute, so we space the questions out.
const ASK_DELAY_MS = Number(process.env.ASK_DELAY_MS ?? 55_000);

async function ask(question) {
  await page.waitForTimeout(ASK_DELAY_MS);
  const before = await turns().count();
  await page.getByRole("textbox").fill(question);
  await page.getByRole("textbox").press("Enter");
  await turns().nth(before).waitFor();
  // Wait for this turn's answer or error to land.
  await turns().nth(before).locator("section, .text-danger").first().waitFor();
  await page.waitForTimeout(600);
  if (await turns().nth(before).locator(".text-danger").count()) {
    throw new Error(`The question failed in the interface: ${question}`);
  }
  return before;
}

// Bounding box in page (document) coordinates, which is what a full-page clip needs.
const pageBox = (locator) =>
  locator.evaluate((el) => {
    const r = el.getBoundingClientRect();
    return { x: r.left + window.scrollX, y: r.top + window.scrollY, width: r.width, height: r.height };
  });

async function shootTurns(from, to, file) {
  const first = await pageBox(turns().nth(from));
  const last = await pageBox(turns().nth(to));
  const pad = 24;
  const top = Math.max(0, first.y - 44);
  await page.screenshot({
    path: path.join(outDir, file),
    fullPage: true,
    clip: {
      x: Math.max(0, first.x - pad),
      y: top,
      width: Math.min(1280, first.width + pad * 2),
      height: last.y + last.height + pad - top,
    },
  });
  console.log(`saved ${file}`);
}

// 2. A cited answer (PDF source, page number).
let i;
if (scenes.has("2")) {
  i = await ask("How long do the records of an incident have to be kept under General Records Schedule 24?");
  await turns().nth(i).locator("button", { hasText: /^1$/ }).first().click().catch(() => {});
  await page.waitForTimeout(700);
  await shootTurns(i, i, "02-cited-answer.png");
}

// 3. A multi-document answer (the security policy and NIST).
if (scenes.has("3")) {
  i = await ask("What should we do with evidence when an incident happens at TTS, and how long does NIST say it should be kept?");
  await shootTurns(i, i, "03-multi-document.png");
}

// 4. A follow-up, read in context.
if (scenes.has("4")) {
  const a = await ask("How much annual leave do I accrue per pay period if I have worked for the federal government fewer than 3 years?");
  const b = await ask("And between 3 and 15 years?");
  await shootTurns(a, b, "04-follow-up.png");
}

// 5. A refusal.
if (scenes.has("5")) {
  i = await ask("What is the capital of Australia?");
  await shootTurns(i, i, "05-refusal.png");
}

await browser.close();
