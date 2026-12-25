import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  renderIcpWallDiagram,
  renderRep105Diagram,
  renderPositiveNegativeObstaclesDiagram,
  renderMissionCycleDiagram,
  renderHardwareConnectionsDiagram,
  renderSubsystemLoopDiagram,
  renderCostmapInflationDiagram,
  renderSerialPacketDiagram,
  renderSkidSteerMathBlock,
  renderOusterMathBlock,
  renderAiWorkspaceDiagram,
  renderInterfacesSystemDiagram,
  renderInterfacesMuxDiagram,
  renderInterfacesLocalisationDiagram,
  renderInterfacesPerceptionDiagram,
  renderInterfacesMissionFsmDiagram,
} from "./diagrams.mjs";
import { GLOSSARY_VISUALS } from "./glossary-visuals.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const DIST_DIR = path.join(__dirname, "dist");
const FONTS_DIR = path.join(__dirname, "fonts");
const IMAGES_DIR = path.join(__dirname, "images");
const DOC_IMAGES_DIR = path.join(REPO_ROOT, "docs", "images");
const FIGURES_DIR = path.join(__dirname, "figures");

const imageDimCache = new Map();
function getImageDimensions(imgRel) {
  if (imageDimCache.has(imgRel)) return imageDimCache.get(imgRel);
  const abs = path.join(__dirname, imgRel);
  let dims = null;
  try {
    const buf = fs.readFileSync(abs);
    // PNG: 8-byte signature + IHDR chunk (width at 16, height at 20)
    if (buf.length >= 24 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) {
      dims = { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
    } else if (buf.length >= 4 && buf[0] === 0xff && buf[1] === 0xd8) {
      // JPEG: walk markers until SOF0..SOF3
      let off = 2;
      while (off + 8 < buf.length) {
        if (buf[off] !== 0xff) break;
        const marker = buf[off + 1];
        if (marker === 0xc0 || marker === 0xc1 || marker === 0xc2 || marker === 0xc3) {
          dims = { width: buf.readUInt16BE(off + 7), height: buf.readUInt16BE(off + 5) };
          break;
        }
        const segLen = buf.readUInt16BE(off + 2);
        if (segLen < 2) break;
        off += 2 + segLen;
      }
    }
  } catch {}
  imageDimCache.set(imgRel, dims);
  return dims;
}

const EXCLUDED_DOCS = new Set(["docs/sdr.md", "docs/software-sdr.md"]);

const START_ORDER = [
  "README.md",
  "ONBOARDING.md",
  "docs/setup-mac.md",
  "docs/setup-windows.md",
  "docs/setup-ubuntu.md",
];

const ARCHITECTURE_ORDER = [
  "docs/system-design.md",
  "docs/interfaces.md",
  "docs/hardware-software-icd.md",
  "docs/system/simulation.md",
];

const TELEOP_ORDER = [
  "docs/system/teleop-and-control.md",
  "docs/safety.md",
  "docs/jetson.md",
];

const AUTONOMY_ORDER = [
  "docs/system/sensors.md",
  "docs/system/perception.md",
  "docs/system/localisation.md",
  "docs/system/navigation-and-mission.md",
];

const COMMS_ORDER = [
  "docs/system/comms.md",
  "src/innex_video/README.md",
];

const AI_ORDER = [
  "docs/ai/overview.md",
  "docs/ai/setup.md",
  "docs/ai/workflows.md",
];

const REF_ORDER = [
  "docs/rules.md",
  "docs/glossary.md",
  "CONTRIBUTING.md",
  "docs/team-charter.md",
  "REVIEW.md",
  "AGENTS.md",
];

function slugify(text) {
  return text
    .replace(/`([^`]+)`/g, "$1")
    .trim()
    .toLowerCase()
    .replace(/[^\w\s-]/g, "")
    .replace(/\s+/g, "-");
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function escapeRegex(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function smartTypography(text) {
  return text
    .replace(/\.\.\./g, "…")
    .replace(/(\w)'(\w)/g, "$1’$2")
    .replace(/(^|[\s(])"([^"]+)"/g, "$1“$2”");
}

function extractTitle(md, fallback) {
  const m = md.match(/^#\s+(.+)$/m);
  if (!m) return fallback;
  const raw = m[1].replace(/`([^`]+)`/g, "$1").trim();
  if (raw === "INNEX-1") return "Overview";
  return raw;
}

function repoRelToOutRel(repoRel) {
  if (repoRel === "README.md") return "index.html";
  if (!repoRel.includes("/")) {
    return `${repoRel.replace(/\.md$/i, "").toLowerCase()}.html`;
  }
  if (repoRel.startsWith("docs/")) {
    return repoRel.replace(/\.md$/i, ".html");
  }
  const parts = repoRel.split("/");
  const base = parts[parts.length - 1];
  const stem =
    base.toLowerCase() === "readme.md" ? "index" : base.replace(/\.md$/i, "").toLowerCase();
  return path.posix.join("packages", ...parts.slice(1, -1), `${stem}.html`);
}

function parseGlossaryCatalogue() {
  const glossaryPath = path.join(REPO_ROOT, "docs/glossary.md");
  const raw = fs.readFileSync(glossaryPath, "utf8").replace(/\r\n/g, "\n");
  const sections = raw.split(/^##\s+/m).slice(1);

  const entries = {};
  const matchers = [];

  for (const sec of sections) {
    const lines = sec.split("\n");
    const title = lines[0].trim();
    const slug = slugify(title);
    let subtitle = "";
    const aliases = [];

    let bodyStart = 1;
    for (let k = 1; k < lines.length; k++) {
      const trimmed = lines[k].trim();
      if (!trimmed) continue;
      const metaMatch = trimmed.match(/^<!--\s*(.*?)\s*-->$/);
      if (metaMatch) {
        const parts = metaMatch[1].split("|").map((s) => s.trim());
        for (const p of parts) {
          if (p.startsWith("subtitle:")) {
            subtitle = p.slice("subtitle:".length).trim();
          } else if (p.startsWith("aliases:")) {
            for (const a of p.slice("aliases:".length).split(",")) {
              if (a.trim()) aliases.push(a.trim());
            }
          }
        }
        bodyStart = k + 1;
      }
      break;
    }

    const rawBody = lines
      .slice(bodyStart)
      .join(" ")
      .replace(/<!--[\s\S]*?-->/g, "")
      .replace(/\s+/g, " ")
      .trim();

    // Extract first external https:// link if present for the card footer
    let extUrl = "";
    let extLabel = "";
    for (const lm of rawBody.matchAll(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g)) {
      extLabel = lm[1].replace(/`([^`]+)`/g, "$1").trim();
      extUrl = lm[2].trim();
      break;
    }

    // Strip trailing "See ..." cross-reference sentence from the compact card summary
    let summaryMd = rawBody.replace(/\s*See\s+\[[^\n]+$/, "").trim();
    if (subtitle) {
      const leadPrefix = new RegExp(`^${escapeRegex(subtitle)},\\s+`, "i");
      if (leadPrefix.test(summaryMd)) {
        summaryMd = summaryMd.replace(leadPrefix, "");
        summaryMd = summaryMd.charAt(0).toUpperCase() + summaryMd.slice(1);
      }
    }
    const codeSpans = [];
    let summaryHtml = summaryMd.replace(/`([^`]+)`/g, (_, c) => {
      const idx = codeSpans.length;
      codeSpans.push(`<code>${escapeHtml(c)}</code>`);
      return `\u0000C${idx}\u0000`;
    });
    summaryHtml = summaryHtml.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
    summaryHtml = smartTypography(escapeHtml(summaryHtml));
    summaryHtml = summaryHtml.replace(/\u0000C(\d+)\u0000/g, (_, idx) => codeSpans[Number(idx)]);

    entries[slug] = {
      slug,
      title,
      subtitle,
      bodyHtml: summaryHtml,
      visual: GLOSSARY_VISUALS[slug] || "",
      extUrl,
      extLabel,
    };

    const candidatePhrases = new Set([title, ...aliases]);
    for (const phrase of [...candidatePhrases]) {
      // Add simple plural for regular multi-letter English nouns
      if (/^[A-Za-z][a-z]{3,}$/.test(phrase) && !phrase.endsWith("s")) {
        candidatePhrases.add(`${phrase}s`);
      }
    }

    for (const phrase of candidatePhrases) {
      // Skip ambiguous bare nouns (both singular and plural) so "serial frames" or "commit messages" never false-match
      if (/^(actions?|nodes?|messages?|topics?|frames?|bridges?)$/i.test(phrase)) {
        continue;
      }
      const isCaseSensitive = /^[A-Z0-9\s-]{2,8}$/.test(phrase) || phrase === "LiDAR";
      const flags = isCaseSensitive ? "g" : "gi";
      const regex = new RegExp(`(?<![\\w/-])(${escapeRegex(phrase)})(?![\\w/-])`, flags);
      matchers.push({ slug, phrase, length: phrase.length, regex });
    }
  }

  // Match longest phrases first ("LiDAR odometry" before "LiDAR" or "odometry")
  matchers.sort((a, b) => b.length - a.length);
  return { entries, matchers };
}

function discoverDocs() {
  const found = new Set();

  for (const rootFile of ["README.md", "ONBOARDING.md", "CONTRIBUTING.md", "REVIEW.md", "AGENTS.md"]) {
    if (fs.existsSync(path.join(REPO_ROOT, rootFile))) found.add(rootFile);
  }

  function scanDir(relDir) {
    const abs = path.join(REPO_ROOT, relDir);
    if (!fs.existsSync(abs)) return;
    for (const entry of fs.readdirSync(abs, { withFileTypes: true })) {
      const childRel = path.posix.join(relDir, entry.name);
      if (entry.isDirectory()) {
        scanDir(childRel);
      } else if (entry.isFile() && entry.name.endsWith(".md") && !EXCLUDED_DOCS.has(childRel)) {
        found.add(childRel);
      }
    }
  }
  scanDir("docs");

  for (const parentDir of ["src", "firmware"]) {
    const absParent = path.join(REPO_ROOT, parentDir);
    if (!fs.existsSync(absParent)) continue;
    for (const pkg of fs.readdirSync(absParent, { withFileTypes: true })) {
      if (!pkg.isDirectory()) continue;
      const pkgRel = path.posix.join(parentDir, pkg.name);
      for (const f of fs.readdirSync(path.join(REPO_ROOT, pkgRel), { withFileTypes: true })) {
        if (f.isFile() && f.name.endsWith(".md")) {
          found.add(path.posix.join(pkgRel, f.name));
        }
      }
    }
  }

  const assigned = new Set();
  function takeOrdered(preferredList, filterFn) {
    const items = [];
    for (const rel of preferredList) {
      if (found.has(rel) && !assigned.has(rel)) {
        items.push(rel);
        assigned.add(rel);
      }
    }
    const extras = [...found]
      .filter((rel) => !assigned.has(rel) && filterFn(rel))
      .sort();
    for (const rel of extras) {
      items.push(rel);
      assigned.add(rel);
    }
    return items;
  }

  const startItems = takeOrdered(START_ORDER, (r) => r.startsWith("docs/setup-"));
  const archItems = takeOrdered(ARCHITECTURE_ORDER, () => false);
  const teleopItems = takeOrdered(TELEOP_ORDER, () => false);
  const commsItems = takeOrdered(COMMS_ORDER, () => false);
  const autonomyItems = takeOrdered(AUTONOMY_ORDER, (r) => r.startsWith("docs/system/"));
  const packageItems = takeOrdered(
    [
      "src/innex_description/README.md",
      "src/innex_sim/README.md",
      "src/innex_teleop/README.md",
      "src/innex_drive_bridge/README.md",
      "firmware/teensy_drive/README.md",
      "firmware/teensy_drive/PROTOCOL.md",
    ],
    (r) => r.startsWith("src/") || r.startsWith("firmware/")
  );
  const aiItems = takeOrdered(AI_ORDER, (r) => r.startsWith("docs/ai/"));
  const refItems = takeOrdered(REF_ORDER, () => true);

  const groups = [
    { title: "Start here", files: startItems },
    { title: "Architecture", files: archItems },
    { title: "Teleop and control", files: teleopItems },
    { title: "Autonomy", files: autonomyItems },
    { title: "Comms and video", files: commsItems },
    { title: "Packages and firmware", files: packageItems },
    { title: "AI agents", files: aiItems },
    { title: "Reference", files: refItems },
  ].filter((g) => g.files.length > 0);

  const pageMap = new Map();
  const flatOrder = [];

  for (const group of groups) {
    group.pages = group.files.map((repoRel) => {
      const md = fs.readFileSync(path.join(REPO_ROOT, repoRel), "utf8");
      const outRel = repoRelToOutRel(repoRel);
      const fallback = path.basename(repoRel, ".md");
      const label =
        repoRel === "firmware/teensy_drive/PROTOCOL.md"
          ? "teensy_drive protocol"
          : extractTitle(md, fallback);
      const page = { repoRel, outRel, label, groupTitle: group.title, md };
      pageMap.set(repoRel, page);
      flatOrder.push(page);
      return page;
    });
  }

  return { groups, pageMap, flatOrder };
}

function relativeHref(fromOutRel, toOutRel) {
  const fromDir = path.posix.dirname(fromOutRel);
  let rel = path.posix.relative(fromDir === "." ? "" : fromDir, toOutRel);
  if (!rel.startsWith(".")) rel = `./${rel}`;
  return rel;
}

function resolveDocHref(rawHref, currentPage, pageMap) {
  if (/^(https?:|mailto:|#)/i.test(rawHref)) return rawHref;
  const [relPart, hashPart] = rawHref.split("#");
  const curDir = path.posix.dirname(currentPage.repoRel);
  const resolvedRepoRel = path.posix.normalize(
    curDir === "." ? relPart : path.posix.join(curDir, relPart)
  );
  const targetPage = pageMap.get(resolvedRepoRel);
  if (!targetPage) return rawHref;
  const href = relativeHref(currentPage.outRel, targetPage.outRel);
  return hashPart ? `${href}#${hashPart}` : href;
}

function formatInline(raw, currentPage, pageMap, glossaryCtx = null) {
  const protectedTokens = [];
  function stash(htmlFragment) {
    const idx = protectedTokens.length;
    protectedTokens.push(htmlFragment);
    return `\u0000TOK${idx}\u0000`;
  }

  const plainMeasurementRe =
    /^-?\d+(?:\.\d+)?\s*(?:m|cm|mm)?(?:\s*(?:x|×|\/|\*|=|-)\s*-?\d+(?:\.\d+)?\s*(?:m|cm|mm)?)?\s*(?:m|cm|mm|ms|s|W|Wh|kg|Hz|kbps|degrees?|per cent|m\^2)?$/i;

  let text = raw.replace(/`([^`]+)`/g, (_, code) => {
    if (plainMeasurementRe.test(code.trim())) {
      const cleanQty = escapeHtml(code)
        .replace(/\s+x\s+/g, "\u00a0×\u00a0")
        .replace(/m\^2/g, "m²")
        .replace(/\s+(m|cm|mm|ms|s|W|Wh|kg|Hz|kbps|m²)\b/g, "\u00a0$1");
      return stash(cleanQty);
    }
    const formattedCode = escapeHtml(code).replace(/ -&gt; /g, " → ");
    return stash(`<code>${formattedCode}</code>`);
  });

  text = text.replace(/<(https?:\/\/[^>]+)>/g, "[$1]($1)");
  text = escapeHtml(text);
  text = smartTypography(text);

  // Protect links and bold inline definitions before auto-matching glossary terms
  text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, label, href) => {
    const resolved = resolveDocHref(href, currentPage, pageMap);
    return stash(`<a href="${resolved}">${label}</a>`);
  });
  text = text.replace(/\*\*([^*]+)\*\*/g, (_, inner) => {
    // If a paragraph explicitly defines a term in bold ("is called **odometry**"), mark that concept as already seen on the page!
    if (glossaryCtx) {
      for (const m of glossaryCtx.matchers) {
        m.regex.lastIndex = 0;
        if (m.regex.test(inner) && inner.trim().length <= m.phrase.length + 6) {
          glossaryCtx.seen.add(m.slug);
        }
      }
    }
    return stash(`<strong>${inner}</strong>`);
  });
  text = text.replace(/\*([^*]+)\*/g, "<em>$1</em>");

  // Auto-match first occurrence per page of glossary terms in plain prose
  if (glossaryCtx && currentPage.repoRel !== "docs/glossary.md") {
    const glossaryHref = relativeHref(currentPage.outRel, "docs/glossary.html");
    for (const m of glossaryCtx.matchers) {
      if (glossaryCtx.seen.has(m.slug)) continue;
      m.regex.lastIndex = 0;
      let matchedOnce = false;
      text = text.replace(m.regex, (match) => {
        if (matchedOnce) return match;
        matchedOnce = true;
        glossaryCtx.seen.add(m.slug);
        return stash(
          `<a class="glossary-term" href="${glossaryHref}#${m.slug}" data-term="${m.slug}">${match}</a>`
        );
      });
    }
  }

  while (/\u0000TOK\d+\u0000/.test(text)) {
    text = text.replace(/\u0000TOK(\d+)\u0000/g, (_, idx) => protectedTokens[Number(idx)]);
  }
  return text;
}

function parseTableRow(line) {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim());
}

function renderCodeBlock(content) {
  return `<div class="code-wrap"><button type="button" class="code-copy" aria-label="Copy code"><span class="copy-label copy-idle">Copy</span><span class="copy-label copy-done" aria-hidden="true">Copied</span></button><pre><code>${escapeHtml(
    content
  )}</code></pre></div>`;
}

function parseListBlock(lines, startIdx, ordered, currentPage, pageMap, glossaryCtx) {
  const itemMarkerRe = ordered ? /^\s*\d+\.\s+(.*)$/ : /^\s*-\s+(.*)$/;
  const items = [];
  let i = startIdx;

  while (i < lines.length) {
    const m = lines[i].match(itemMarkerRe);
    if (!m) break;

    const itemParts = [`<p>${formatInline(m[1].trim(), currentPage, pageMap, glossaryCtx)}</p>`];
    i++;

    while (i < lines.length) {
      const cur = lines[i];
      if (!cur.trim()) {
        if (i + 1 < lines.length && (/^\s{2,}/.test(lines[i + 1]) || itemMarkerRe.test(lines[i + 1]))) {
          i++;
          continue;
        }
        break;
      }
      if (itemMarkerRe.test(cur) || /^#{1,4}\s+/.test(cur)) break;

      if (/^\s{2,}```/.test(cur)) {
        const block = [];
        i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) {
          block.push(lines[i].replace(/^\s{2,4}/, ""));
          i++;
        }
        i++;
        itemParts.push(renderCodeBlock(block.join("\n")));
        continue;
      }

      if (/^\s{2,}-\s+/.test(cur) || /^\s{2,}[a-z]\.\s+/.test(cur)) {
        const subOrdered = /^\s{2,}[a-z]\.\s+/.test(cur);
        const subRe = subOrdered ? /^\s{2,}[a-z]\.\s+(.*)$/ : /^\s{2,}-\s+(.*)$/;
        const subItems = [];
        while (i < lines.length && subRe.test(lines[i])) {
          const sm = lines[i].match(subRe);
          subItems.push(`<li>${formatInline(sm[1].trim(), currentPage, pageMap, glossaryCtx)}</li>`);
          i++;
        }
        const tag = subOrdered ? "ol" : "ul";
        itemParts.push(`<${tag}>${subItems.join("")}</${tag}>`);
        continue;
      }

      if (/^\s{2,}/.test(cur)) {
        const cont = [];
        while (
          i < lines.length &&
          lines[i].trim() &&
          /^\s{2,}/.test(lines[i]) &&
          !/^\s{2,}```/.test(lines[i]) &&
          !/^\s{2,}-\s+/.test(lines[i])
        ) {
          cont.push(lines[i].trim());
          i++;
        }
        itemParts.push(`<p>${formatInline(cont.join(" "), currentPage, pageMap, glossaryCtx)}</p>`);
        continue;
      }

      break;
    }

    if (itemParts.length === 1 && itemParts[0].startsWith("<p>")) {
      items.push(`<li>${itemParts[0].slice(3, -4)}</li>`);
    } else {
      items.push(`<li>${itemParts.join("\n")}</li>`);
    }
  }

  const tag = ordered ? "ol" : "ul";
  return { html: `<${tag}>\n${items.join("\n")}\n</${tag}>`, nextIdx: i };
}

// Figures live in docs/images so GitHub and the site show the same file.
// If site/figures/<name>.js exists, the site puts the SVG in the page and the script adds controls.
function renderDocFigure(src, alt, caption, currentPage) {
  const repoPath = path.posix.join(path.posix.dirname(currentPage.repoRel), src);
  const name = path.posix.basename(src, ".svg");
  const scriptPath = path.join(FIGURES_DIR, `${name}.js`);
  const captionHtml = caption ? `<figcaption class="figure-caption">${caption}</figcaption>` : "";
  if (src.endsWith(".svg") && fs.existsSync(scriptPath)) {
    const svg = fs.readFileSync(path.join(REPO_ROOT, repoPath), "utf8");
    const scriptHref = relativeHref(currentPage.outRel, `figures/${name}.js`);
    return `<figure class="tech-figure" data-figure="${name}"><div class="figure-frame">${svg}</div>${captionHtml}</figure><script src="${scriptHref}" defer></script>`;
  }
  const href = relativeHref(currentPage.outRel, repoPath);
  return `<figure class="tech-figure"><div class="figure-frame"><img src="${href}" alt="${escapeHtml(alt)}" loading="lazy" decoding="async"/></div>${captionHtml}</figure>`;
}

function parseMarkdown(md, currentPage, pageMap, glossaryCatalogue) {
  const cleaned = md.replace(/<!--[\s\S]*?-->/g, "").replace(/\r\n/g, "\n");
  const lines = cleaned.split("\n");
  const htmlParts = [];
  const tocSections = [];
  let currentH2Section = null;
  let currentH3 = "";
  let i = 0;

  const glossaryCtx = glossaryCatalogue
    ? { matchers: glossaryCatalogue.matchers, seen: new Set() }
    : null;

  while (i < lines.length) {
    const line = lines[i];

    if (!line.trim()) {
      i++;
      continue;
    }

    if (line.startsWith("```")) {
      const lang = line.slice(3).trim();
      const blockLines = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) {
        blockLines.push(lines[i]);
        i++;
      }
      i++;
      const content = blockLines.join("\n");

      const resolveImg = (imgRel) => relativeHref(currentPage.outRel, imgRel);

      if (lang === "mermaid") {
        if (currentPage.repoRel === "docs/system/localisation.md" && content.includes("base_link")) {
          htmlParts.push(renderRep105Diagram());
        } else if (currentPage.repoRel === "docs/system/navigation-and-mission.md") {
          htmlParts.push(renderMissionCycleDiagram());
        } else if (currentPage.repoRel === "docs/system-design.md" && content.includes("sabertooth")) {
          htmlParts.push(renderHardwareConnectionsDiagram());
        } else if (currentPage.repoRel === "docs/system-design.md") {
          htmlParts.push(renderSubsystemLoopDiagram(resolveImg, getImageDimensions));
        } else if (currentPage.repoRel === "docs/ai/overview.md") {
          htmlParts.push(renderAiWorkspaceDiagram(resolveImg, getImageDimensions));
        } else if (currentPage.repoRel === "docs/interfaces.md" && content.includes("Mission control laptop")) {
          htmlParts.push(renderInterfacesSystemDiagram(resolveImg, getImageDimensions));
        } else if (currentPage.repoRel === "docs/interfaces.md" && content.includes("/cmd_vel/teleop")) {
          htmlParts.push(renderInterfacesMuxDiagram(resolveImg, getImageDimensions));
        } else if (currentPage.repoRel === "docs/interfaces.md" && content.includes("lidar_odometry_node")) {
          htmlParts.push(renderInterfacesLocalisationDiagram());
        } else if (currentPage.repoRel === "docs/interfaces.md" && content.includes("hazard_detector")) {
          htmlParts.push(renderInterfacesPerceptionDiagram(resolveImg, getImageDimensions));
        } else if (currentPage.repoRel === "docs/interfaces.md" && content.includes("CHECK_READINESS")) {
          htmlParts.push(renderInterfacesMissionFsmDiagram(resolveImg, getImageDimensions));
        } else {
          htmlParts.push(renderCodeBlock(content));
        }
      } else if (
        currentPage.repoRel === "docs/system/perception.md" &&
        content.includes("Boulder") &&
        content.includes("Crater")
      ) {
        htmlParts.push(renderPositiveNegativeObstaclesDiagram(resolveImg, getImageDimensions));
      } else if (
        currentPage.repoRel === "docs/system/navigation-and-mission.md" &&
        content.includes("[XX]")
      ) {
        htmlParts.push(renderCostmapInflationDiagram(resolveImg, getImageDimensions));
      } else if (
        currentPage.repoRel === "docs/system/teleop-and-control.md" &&
        content.includes("44 52")
      ) {
        htmlParts.push(renderSerialPacketDiagram());
      } else if (
        currentPage.repoRel === "docs/system/teleop-and-control.md" &&
        content.includes("left wheel speed")
      ) {
        htmlParts.push(renderSkidSteerMathBlock());
      } else if (
        currentPage.repoRel === "docs/system/sensors.md" &&
        content.includes("nearest level-ground hit")
      ) {
        htmlParts.push(renderOusterMathBlock());
      } else {
        htmlParts.push(renderCodeBlock(content));
      }
      continue;
    }

    // An image on its own line is a figure. A following line in *italics* is its caption.
    const imageLine = line.trim().match(/^!\[([^\]]*)\]\(([^)\s]+)\)$/);
    if (imageLine) {
      i++;
      while (i < lines.length && !lines[i].trim()) i++;
      const captionLine = (lines[i] ?? "").trim().match(/^\*([^*].*)\*$/);
      if (captionLine) i++;
      const caption = captionLine ? formatInline(captionLine[1], currentPage, pageMap, null) : "";
      htmlParts.push(renderDocFigure(imageLine[2], imageLine[1], caption, currentPage));
      continue;
    }

    if (line.trim().startsWith("|") && i + 1 < lines.length && /^\s*\|[\s:-]+\|/.test(lines[i + 1])) {
      const headers = parseTableRow(lines[i]);
      i += 2;
      const bodyRows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        bodyRows.push(parseTableRow(lines[i]));
        i++;
      }
      const thead = `<thead><tr>${headers
        .map((h) => `<th>${formatInline(h, currentPage, pageMap, null)}</th>`)
        .join("")}</tr></thead>`;
      const tbody = `<tbody>${bodyRows
        .map(
          (row) =>
            `<tr>${row
              .map((cell) => `<td>${formatInline(cell, currentPage, pageMap, glossaryCtx)}</td>`)
              .join("")}</tr>`
        )
        .join("")}</tbody>`;
      htmlParts.push(`<div class="table-wrap"><table>${thead}${tbody}</table></div>`);
      continue;
    }

    if (line.startsWith(">")) {
      const qLines = [];
      while (i < lines.length && lines[i].startsWith(">")) {
        qLines.push(lines[i].replace(/^>\s?/, ""));
        i++;
      }
      const inner = parseMarkdown(qLines.join("\n"), currentPage, pageMap, null).bodyHtml;
      htmlParts.push(`<blockquote class="math-block">${inner}</blockquote>`);
      continue;
    }

    const hMatch = line.match(/^(#{1,4})\s+(.*)$/);
    if (hMatch) {
      const depth = Math.min(3, hMatch[1].length);
      const rawTitle = hMatch[2].trim();
      const id = slugify(rawTitle);
      const cleanTitle = rawTitle.replace(/`([^`]+)`/g, "$1");

      if (hMatch[1].length === 2) {
        currentH2Section = { id, title: cleanTitle, children: [] };
        tocSections.push(currentH2Section);
        currentH3 = "";
      } else if (hMatch[1].length === 3) {
        currentH3 = id;
        if (currentH2Section) {
          currentH2Section.children.push({ id, title: cleanTitle });
        }
      }
      htmlParts.push(
        `<h${depth} id="${id}">${formatInline(rawTitle, currentPage, pageMap, null)}</h${depth}>`
      );
      i++;
      continue;
    }

    if (/^\s*-\s+/.test(line)) {
      const { html, nextIdx } = parseListBlock(lines, i, false, currentPage, pageMap, glossaryCtx);
      htmlParts.push(html);
      i = nextIdx;
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      const { html, nextIdx } = parseListBlock(lines, i, true, currentPage, pageMap, glossaryCtx);
      htmlParts.push(html);
      i = nextIdx;
      continue;
    }

    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].startsWith("#") &&
      !lines[i].startsWith("```") &&
      !lines[i].startsWith(">") &&
      !(lines[i].trim().startsWith("|") && i + 1 < lines.length && /^\s*\|[\s:-]+\|/.test(lines[i + 1])) &&
      !/^\s*-\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }
    const paraText = paraLines.join(" ");
    htmlParts.push(`<p>${formatInline(paraText, currentPage, pageMap, glossaryCtx)}</p>`);

    function renderPhotoFigure(imgRel, alt, caption, variant = "") {
      const src = relativeHref(currentPage.outRel, imgRel);
      const dims = getImageDimensions(imgRel);
      const dimAttrs = dims ? ` width="${dims.width}" height="${dims.height}"` : "";
      const cls = variant ? ` ${variant}` : "";
      return `<figure class="photo-figure"><div class="photo-frame${cls}"><img src="${src}" alt="${escapeHtml(
        alt
      )}"${dimAttrs} loading="lazy" decoding="async"/></div><figcaption class="figure-caption">${caption}</figcaption></figure>`;
    }

    if (
      currentPage.repoRel === "docs/system/localisation.md" &&
      currentH3 === "lidar-odometry" &&
      paraText.includes("iterative closest point (ICP)")
    ) {
      htmlParts.push(
        renderIcpWallDiagram((rel) => relativeHref(currentPage.outRel, rel), getImageDimensions)
      );
    }
    if (
      currentPage.repoRel === "docs/system/localisation.md" &&
      currentH3 === "arena-beacon" &&
      paraText.includes("AprilTag detector")
    ) {
      htmlParts.push(
        renderPhotoFigure(
          "images/apriltag.png",
          "AprilTag 36h11 marker ID 0",
          "Real <code>tag36h11</code> AprilTag (ID 0) from <code>innex_sim</code>. Knowing the physical width of the printed square turns its apparent pixel size and tilt into a 3D pose relative to the camera.",
          "is-tag"
        )
      );
    }
    if (
      currentPage.repoRel === "docs/system/sensors.md" &&
      currentH2Section?.id === "stereo-depth-on-sand" &&
      paraText.includes("active stereo")
    ) {
      htmlParts.push(
        renderPhotoFigure(
          "images/oak-d-pro.png",
          "Luxonis OAK-D Pro active stereo camera",
          "Luxonis OAK-D Pro front face: left and right monochrome stereo lenses on the outer edges, centre colour camera, and the infrared dot projector and flood LED between them. Image: Luxonis.",
          "is-product"
        )
      );
    }
    if (
      currentPage.repoRel === "docs/system/sensors.md" &&
      currentH2Section?.id === "lidar-field-of-view" &&
      paraText.includes("Rev 7")
    ) {
      htmlParts.push(
        renderPhotoFigure(
          "images/ouster-os1.png",
          "Ouster OS1-128 Rev 7 LiDAR sensor",
          "Ouster OS1-128 3D spinning LiDAR sensor. Its 128 vertical laser beams sweep 360 degrees horizontally across a 42.4-degree vertical field of view. Image: Ouster."
        )
      );
    }
    if (
      currentPage.repoRel === "docs/system/perception.md" &&
      !currentH2Section &&
      paraText.includes("moving camera frame")
    ) {
      htmlParts.push(
        renderPhotoFigure(
          "images/point-cloud.jpg",
          "3D LiDAR point cloud captured by an Ouster OS1",
          "Example 3D point cloud captured by an Ouster OS1 LiDAR, coloured by surface reflectivity. Photo: Daniel L. Lu (CC BY 4.0)."
        )
      );
    }
    if (
      currentPage.repoRel === "docs/jetson.md" &&
      !currentH2Section &&
      paraText.includes("JetPack 7.2.1")
    ) {
      htmlParts.push(
        renderPhotoFigure(
          "images/jetson-orin-nano.jpg",
          "NVIDIA Jetson Orin Nano Super Developer Kit",
          "NVIDIA Jetson Orin Nano Super Developer Kit, the rover's main onboard compute module running ROS 2 Jazzy in 25 W mode. Image: NVIDIA."
        )
      );
    }
    if (
      currentPage.repoRel === "firmware/teensy_drive/README.md" &&
      !currentH2Section &&
      paraText.includes("LED_BUILTIN")
    ) {
      htmlParts.push(
        renderPhotoFigure(
          "images/teensy41.jpg",
          "PJRC Teensy 4.1 microcontroller board, top and bottom views",
          "PJRC Teensy 4.1 board (top and bottom views), showing the USB micro-B host port, IMXRT1062 processor and 3.3 V I/O pins. Photo: SpencerWF (CC0)."
        )
      );
    }
  }

  return { bodyHtml: htmlParts.join("\n"), tocSections };
}

function renderSidebar(groups, currentPage) {
  const chevronSvg = `<svg class="group-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5L10.5 8L6 12.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

  return groups
    .map((group) => {
      const containsCurrent = group.pages.some((p) => p.repoRel === currentPage.repoRel);
      const openAttr =
        containsCurrent ||
        group.title === "Start here" ||
        group.title === "Architecture" ||
        group.title === "Teleop and control" ||
        group.title === "Autonomy" ||
        group.title === "Comms and video"
          ? " open"
          : "";
      const links = group.pages
        .map((p) => {
          const href = relativeHref(currentPage.outRel, p.outRel);
          const currentAttr = p.repoRel === currentPage.repoRel ? ' aria-current="page"' : "";
          return `<li class="nav-item"><a href="${href}"${currentAttr}>${escapeHtml(p.label)}</a></li>`;
        })
        .join("\n          ");

      return `
      <details class="nav-group"${openAttr}>
        <summary>
          <span>${escapeHtml(group.title)}</span>
          ${chevronSvg}
        </summary>
        <ul class="nav-list">
          ${links}
        </ul>
      </details>`;
    })
    .join("\n");
}

function renderToc(tocSections) {
  if (tocSections.length === 0) return { desktopHtml: "", mobileHtml: "" };
  const flatItems = [];
  for (const sec of tocSections) {
    flatItems.push({ id: sec.id, title: sec.title, depth: 2 });
    for (const c of sec.children) {
      flatItems.push({ id: c.id, title: c.title, depth: 3 });
    }
  }

  const desktopItems = flatItems
    .map(
      (item, idx) =>
        `<li class="${item.depth === 3 ? "toc-sub" : "toc-chapter"}"><a class="toc-link" href="#${item.id}" data-toc-id="${item.id}"${idx === 0 ? ' aria-current="location"' : ""}>${escapeHtml(item.title)}</a></li>`
    )
    .join("");

  const sheetItems = flatItems
    .map(
      (item, idx) =>
        `<li class="${item.depth === 3 ? "toc-sub" : "toc-chapter"}"><a class="toc-sheet-link" href="#${item.id}" data-toc-sheet-id="${item.id}"${idx === 0 ? ' aria-current="location"' : ""}>${escapeHtml(item.title)}</a></li>`
    )
    .join("");

  const desktopHtml = `
    <aside class="toc-rail" aria-label="On this page">
      <div class="toc-sticky">
        <p class="toc-heading">Contents</p>
        <nav class="toc-nav" id="toc-nav">
          <div class="toc-indicator" id="toc-indicator" aria-hidden="true"></div>
          <ol class="toc-list">${desktopItems}</ol>
        </nav>
      </div>
    </aside>`;

  const mobileHtml = `
    <div class="toc-float-root" id="toc-float-root">
      <button type="button" class="toc-fab" id="toc-fab" aria-expanded="false" aria-controls="toc-sheet" aria-label="Open table of contents">
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true">
          <path d="M2.5 4h11M2.5 8h8M2.5 12h10"/>
        </svg>
        <span class="toc-fab-label" id="toc-fab-label">Contents</span>
        <span class="toc-fab-pct" id="toc-fab-pct" aria-hidden="true">0%</span>
      </button>
      <div class="toc-backdrop" id="toc-backdrop" hidden></div>
      <div class="toc-sheet" id="toc-sheet" role="dialog" aria-modal="true" aria-label="Table of contents" hidden>
        <div class="toc-sheet-head">
          <div class="toc-sheet-meta">
            <span class="toc-sheet-title">Contents</span>
            <span class="toc-sheet-pct" id="toc-sheet-pct">0%</span>
          </div>
          <div class="toc-sheet-actions">
            <button type="button" class="toc-sheet-top" id="toc-sheet-top">Top</button>
            <button type="button" class="toc-sheet-close" id="toc-sheet-close">Done</button>
          </div>
        </div>
        <div class="toc-sheet-scroll" id="toc-sheet-scroll">
          <ol class="toc-sheet-list">${sheetItems}</ol>
        </div>
      </div>
    </div>`;

  return { desktopHtml, mobileHtml };
}

function writeGlossaryClientScript(entries) {
  const script = `(() => {
  const GLOSSARY = ${JSON.stringify(entries)};
  const triggers = [...document.querySelectorAll("a.glossary-term[data-term]")];
  if (!triggers.length) return;

  const popover = document.createElement("div");
  popover.className = "glossary-popover";
  popover.id = "glossary-popover";
  popover.setAttribute("role", "tooltip");
  popover.setAttribute("aria-hidden", "true");
  document.body.appendChild(popover);

  let activeTrigger = null;
  let openTimer = 0;
  let closeTimer = 0;
  let lastClosedAt = -1000;

  const rootPrefix = document.documentElement.dataset.root || ".";
  function resolveAsset(relPath) {
    return rootPrefix === "." ? \`./\${relPath}\` : \`\${rootPrefix}/\${relPath}\`;
  }

  function renderCardContent(entry, glossaryHref) {
    let visualBlock = "";
    if (entry.visual) {
      if (typeof entry.visual === "string") {
        visualBlock = \`<div class="gp-visual">\${entry.visual}</div>\`;
      } else if (entry.visual.type === "img") {
        const cls = entry.visual.fit === "contain" ? " is-contain" : "";
        visualBlock = \`<div class="gp-visual\${cls}"><img src="\${resolveAsset(entry.visual.src)}" alt="\${entry.visual.alt}"/></div>\`;
      }
    }
    const subtitleBlock = entry.subtitle
      ? \`<p class="gp-subtitle">\${entry.subtitle}</p>\`
      : "";
    const extBlock = entry.extUrl
      ? \`<a href="\${entry.extUrl}" target="_blank" rel="noopener noreferrer">\${entry.extLabel} ↗</a>\`
      : "";

    popover.innerHTML = \`
      \${visualBlock}
      <div class="gp-content">
        <p class="gp-title">\${entry.title}</p>
        \${subtitleBlock}
        <p class="gp-body">\${entry.bodyHtml}</p>
      </div>
      <div class="gp-footer">
        <a href="\${glossaryHref}">Glossary entry →</a>
        \${extBlock}
      </div>
    \`;
  }

  function positionCard(trigger) {
    const rect = trigger.getBoundingClientRect();
    const cardW = popover.offsetWidth || 344;
    const cardH = popover.offsetHeight || 220;
    const margin = 16;
    const gap = 9;

    const triggerCenterX = rect.left + rect.width / 2;
    let left = triggerCenterX - cardW / 2;
    left = Math.max(margin, Math.min(window.innerWidth - cardW - margin, left));

    const spaceBelow = window.innerHeight - rect.bottom - margin;
    const placeAbove = spaceBelow < cardH + gap && rect.top > cardH + gap;
    const top = placeAbove ? rect.top - cardH - gap : rect.bottom + gap;

    const originX = Math.max(16, Math.min(cardW - 16, triggerCenterX - left));
    popover.dataset.placement = placeAbove ? "above" : "below";
    popover.style.transformOrigin = \`\${originX.toFixed(0)}px \${placeAbove ? "bottom" : "top"}\`;
    popover.style.left = \`\${left.toFixed(1)}px\`;
    popover.style.top = \`\${top.toFixed(1)}px\`;
  }

  function openFor(trigger, warm = false) {
    const slug = trigger.dataset.term;
    const entry = GLOSSARY[slug];
    if (!entry) return;

    clearTimeout(closeTimer);
    if (activeTrigger && activeTrigger !== trigger) {
      activeTrigger.removeAttribute("data-open");
      activeTrigger.removeAttribute("aria-describedby");
    }

    popover.dataset.instant = warm ? "true" : "false";
    activeTrigger = trigger;
    trigger.setAttribute("data-open", "true");
    trigger.setAttribute("aria-describedby", "glossary-popover");
    renderCardContent(entry, trigger.getAttribute("href"));
    popover.setAttribute("aria-hidden", "false");
    positionCard(trigger);
    requestAnimationFrame(() => {
      popover.classList.add("is-visible");
    });
  }

  function closeCard() {
    clearTimeout(openTimer);
    clearTimeout(closeTimer);
    if (!activeTrigger) return;
    activeTrigger.removeAttribute("data-open");
    activeTrigger.removeAttribute("aria-describedby");
    activeTrigger = null;
    lastClosedAt = performance.now();
    popover.classList.remove("is-visible");
    popover.setAttribute("aria-hidden", "true");
  }

  function scheduleClose() {
    clearTimeout(openTimer);
    clearTimeout(closeTimer);
    closeTimer = setTimeout(closeCard, 130);
  }

  for (const trigger of triggers) {
    trigger.addEventListener("pointerenter", (e) => {
      if (e.pointerType === "touch") return;
      clearTimeout(closeTimer);
      clearTimeout(openTimer);
      const warm = activeTrigger !== null || performance.now() - lastClosedAt < 450;
      const delay = warm ? 0 : 260;
      if (delay === 0) {
        openFor(trigger, true);
      } else {
        openTimer = setTimeout(() => openFor(trigger, false), delay);
      }
    });

    trigger.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "touch") return;
      scheduleClose();
    });

    // Touch devices: first tap opens preview card; tapping inside card or second tap navigates
    trigger.addEventListener("click", (e) => {
      const coarse = window.matchMedia("(hover: none)").matches;
      if (coarse && activeTrigger !== trigger) {
        e.preventDefault();
        openFor(trigger);
      }
    });

    trigger.addEventListener("focus", () => {
      if (!trigger.matches(":focus-visible")) return;
      clearTimeout(closeTimer);
      clearTimeout(openTimer);
      openTimer = setTimeout(() => openFor(trigger), 180);
    });

    trigger.addEventListener("blur", () => {
      scheduleClose();
    });
  }

  popover.addEventListener("pointerenter", () => {
    clearTimeout(closeTimer);
  });

  popover.addEventListener("pointerleave", () => {
    scheduleClose();
  });

  document.addEventListener("pointerdown", (e) => {
    if (!activeTrigger) return;
    if (!popover.contains(e.target) && !activeTrigger.contains(e.target)) {
      closeCard();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && activeTrigger) {
      closeCard();
    }
  });

  window.addEventListener(
    "scroll",
    () => {
      if (!activeTrigger) return;
      const r = activeTrigger.getBoundingClientRect();
      if (r.bottom < 56 || r.top > window.innerHeight) {
        closeCard();
      } else {
        positionCard(activeTrigger);
      }
    },
    { passive: true }
  );
  window.addEventListener(
    "resize",
    () => {
      if (activeTrigger) positionCard(activeTrigger);
    },
    { passive: true }
  );
})();
`;
  fs.writeFileSync(path.join(DIST_DIR, "glossary-card.js"), script, "utf8");
}

function buildSearchIndex(flatOrder) {
  const entries = [];
  for (const page of flatOrder) {
    const cleaned = page.md.replace(/<!--[\s\S]*?-->/g, "").replace(/\r\n/g, "\n");
    const chunks = cleaned.split(/^(?=#{1,3}\s+)/m);
    for (const chunk of chunks) {
      const hm = chunk.match(/^(#{1,3})\s+(.+)$/m);
      if (!hm) continue;
      const depth = hm[1].length;
      const secTitle = hm[2].replace(/`([^`]+)`/g, "$1").trim();
      const id = depth === 1 ? "" : slugify(secTitle);
      const bodyText = chunk
        .slice(hm[0].length)
        .replace(/```[\s\S]*?```/g, (b) => b.replace(/```\w*/g, " "))
        .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
        .replace(/[*`|#>]/g, " ")
        .replace(/\s+/g, " ")
        .trim();
      if (!bodyText && depth === 1) continue;
      let excerpt = bodyText;
      if (excerpt.length > 420) {
        const sp = excerpt.lastIndexOf(" ", 420);
        excerpt = (sp > 200 ? excerpt.slice(0, sp) : excerpt.slice(0, 420)).trim();
      }
      entries.push({
        page: page.label,
        sec: depth === 1 ? page.label : secTitle,
        group: page.groupTitle,
        url: id ? `${page.outRel}#${id}` : page.outRel,
        text: excerpt,
      });
    }
  }
  return entries;
}

function writeSearchAndCopyScript(searchEntries) {
  const script = `(() => {
  // 1. Copy button on code blocks with clean cross-fade and zero flash on fade-out
  for (const btn of document.querySelectorAll(".code-copy")) {
    let holdTimer = 0;
    let resetTimer = 0;
    const wrapper = btn.closest(".code-wrap");
    btn.addEventListener("click", async () => {
      const code = wrapper?.querySelector("pre code")?.textContent ?? "";
      try {
        await navigator.clipboard.writeText(code);
        clearTimeout(holdTimer);
        clearTimeout(resetTimer);
        btn.dataset.copied = "true";
        btn.dataset.visible = "true";
        holdTimer = setTimeout(() => {
          const hovered = wrapper?.matches(":hover") || document.activeElement === btn;
          if (hovered) {
            delete btn.dataset.copied;
            delete btn.dataset.visible;
          } else {
            delete btn.dataset.visible;
            resetTimer = setTimeout(() => {
              delete btn.dataset.copied;
            }, 200);
          }
        }, 1400);
      } catch {}
    });
  }

  // 2. Instant Cmd+K / "/" documentation search
  const INDEX = ${JSON.stringify(searchEntries)};
  const rootPrefix = document.documentElement.dataset.root || "./";
  const dialog = document.getElementById("search-dialog");
  const input = document.getElementById("search-input");
  const list = document.getElementById("search-results");
  const status = document.getElementById("search-status");
  const openBtn = document.getElementById("search-open");
  const escBtn = document.getElementById("search-esc");
  if (!dialog || !input || !list) return;

  let activeIdx = 0;
  let currentMatches = [];
  let lastTrigger = null;

  function esc(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function highlight(str, terms) {
    let out = esc(str);
    for (const t of terms) {
      if (t.length < 2) continue;
      const re = new RegExp(\`(\${t.replace(/[.*+?^$\${}()|[\\]\\\\]/g, "\\\\$&")})\`, "ig");
      out = out.replace(re, "<mark>$1</mark>");
    }
    return out;
  }

  function resolveUrl(relUrl) {
    return rootPrefix === "./" ? \`./\${relUrl}\` : \`\${rootPrefix}/\${relUrl}\`;
  }

  function renderResults(query) {
    const q = query.trim().toLowerCase();
    const terms = q ? q.split(/\\s+/).filter(Boolean) : [];

    if (!terms.length) {
      currentMatches = INDEX.slice(0, 10);
    } else {
      const scored = [];
      for (const item of INDEX) {
        const hayTitle = \`\${item.page} \${item.sec}\`.toLowerCase();
        const hayBody = item.text.toLowerCase();
        let score = 0;
        let allMatch = true;
        for (const t of terms) {
          const inT = hayTitle.includes(t);
          const inB = hayBody.includes(t);
          if (!inT && !inB) {
            allMatch = false;
            break;
          }
          if (inT) score += 10;
          if (inB) score += 2;
        }
        if (allMatch) scored.push({ item, score });
      }
      scored.sort((a, b) => b.score - a.score);
      currentMatches = scored.slice(0, 14).map((s) => s.item);
    }

    activeIdx = 0;
    if (!currentMatches.length) {
      list.innerHTML = '<li class="search-empty">No matching sections found.</li>';
      if (status) status.textContent = "0 results";
      return;
    }

    list.innerHTML = currentMatches
      .map((m, idx) => {
        const label = m.page === m.sec ? m.page : \`\${m.page} › \${m.sec}\`;
        let snippet = m.text;
        if (terms.length) {
          const pos = m.text.toLowerCase().indexOf(terms[0]);
          if (pos > 48) {
            const startSpace = m.text.indexOf(" ", Math.max(0, pos - 32));
            const cut = startSpace !== -1 && startSpace < pos ? startSpace + 1 : pos;
            snippet = "…" + m.text.slice(cut);
          }
        }
        if (snippet.length > 140) {
          const endSpace = snippet.lastIndexOf(" ", 140);
          snippet = (endSpace > 60 ? snippet.slice(0, endSpace) : snippet.slice(0, 140)) + "…";
        }
        return \`<li class="search-item" id="sr-\${idx}" role="option" aria-selected="\${idx === 0 ? "true" : "false"}">
          <a href="\${resolveUrl(m.url)}">
            <span class="search-item-top">
              <span class="search-item-title">\${highlight(label, terms)}</span>
              <span class="search-item-group">\${esc(m.group)}</span>
            </span>
            <span class="search-item-snippet">\${highlight(snippet, terms)}</span>
          </a>
        </li>\`;
      })
      .join("");
    input.setAttribute("aria-activedescendant", "sr-0");
    if (status) status.textContent = \`\${currentMatches.length} results\`;
  }

  function setSelection(nextIdx) {
    const items = [...list.querySelectorAll(".search-item")];
    if (!items.length) return;
    activeIdx = (nextIdx + items.length) % items.length;
    items.forEach((el, idx) => {
      el.setAttribute("aria-selected", idx === activeIdx ? "true" : "false");
    });
    input.setAttribute("aria-activedescendant", \`sr-\${activeIdx}\`);
    items[activeIdx].scrollIntoView({ block: "nearest" });
  }

  function openSearch() {
    if (dialog.open) return;
    lastTrigger = document.activeElement;
    dialog.showModal();
    renderResults(input.value);
    input.focus();
    input.select();
  }

  function closeSearch() {
    if (!dialog.open) return;
    dialog.close();
    if (lastTrigger && typeof lastTrigger.focus === "function") {
      lastTrigger.focus();
    }
  }

  openBtn?.addEventListener("click", openSearch);
  escBtn?.addEventListener("click", closeSearch);
  input.addEventListener("input", () => renderResults(input.value));

  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      closeSearch();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelection(activeIdx + 1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelection(activeIdx - 1);
    } else if (e.key === "Enter") {
      const link = list.querySelectorAll(".search-item a")[activeIdx];
      if (link) {
        e.preventDefault();
        const href = link.getAttribute("href");
        closeSearch();
        window.location.href = href;
      }
    }
  });

  list.addEventListener("click", (e) => {
    if (e.target.closest("a")) closeSearch();
  });

  dialog.addEventListener("click", (e) => {
    if (e.target === dialog) closeSearch();
  });

  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      dialog.open ? closeSearch() : openSearch();
      return;
    }
    if (
      e.key === "/" &&
      !dialog.open &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName || "") &&
      !document.activeElement?.isContentEditable
    ) {
      e.preventDefault();
      openSearch();
    }
  });
})();
`;
  fs.writeFileSync(path.join(DIST_DIR, "search-ui.js"), script, "utf8");
}

function copyStaticAssets() {
  fs.mkdirSync(DIST_DIR, { recursive: true });
  fs.writeFileSync(path.join(DIST_DIR, ".nojekyll"), "", "utf8");
  fs.copyFileSync(path.join(__dirname, "styles.css"), path.join(DIST_DIR, "styles.css"));
  const distFonts = path.join(DIST_DIR, "fonts");
  fs.mkdirSync(distFonts, { recursive: true });
  if (fs.existsSync(FONTS_DIR)) {
    for (const f of fs.readdirSync(FONTS_DIR)) {
      fs.copyFileSync(path.join(FONTS_DIR, f), path.join(distFonts, f));
    }
  }
  const distImages = path.join(DIST_DIR, "images");
  fs.mkdirSync(distImages, { recursive: true });
  if (fs.existsSync(IMAGES_DIR)) {
    for (const f of fs.readdirSync(IMAGES_DIR)) {
      fs.copyFileSync(path.join(IMAGES_DIR, f), path.join(distImages, f));
    }
  }
  fs.cpSync(DOC_IMAGES_DIR, path.join(DIST_DIR, "docs", "images"), { recursive: true });
  fs.cpSync(FIGURES_DIR, path.join(DIST_DIR, "figures"), { recursive: true });
}

function buildAllPages() {
  copyStaticAssets();
  const glossaryCatalogue = parseGlossaryCatalogue();
  writeGlossaryClientScript(glossaryCatalogue.entries);
  const { groups, pageMap, flatOrder } = discoverDocs();
  writeSearchAndCopyScript(buildSearchIndex(flatOrder));

  flatOrder.forEach((page, idx) => {
    const { bodyHtml, tocSections } = parseMarkdown(page.md, page, pageMap, glossaryCatalogue);
    const sidebarHtml = renderSidebar(groups, page);
    const { desktopHtml: tocHtml, mobileHtml: mobileTocHtml } = renderToc(tocSections);

    const outDir = path.posix.dirname(page.outRel);
    const rootPrefix = outDir === "." ? "." : path.posix.relative(outDir, "");
    const cssHref = relativeHref(page.outRel, "styles.css");
    const fontSansHref = relativeHref(page.outRel, "fonts/plus-jakarta-sans-latin-wght-normal.woff2");
    const fontBrandHref = relativeHref(page.outRel, "fonts/archivo-latin-standard-normal.woff2");
    const glossaryScriptHref = relativeHref(page.outRel, "glossary-card.js");
    const searchScriptHref = relativeHref(page.outRel, "search-ui.js");
    const homeHref = relativeHref(page.outRel, "index.html");
    const archHref = relativeHref(page.outRel, "docs/system-design.html");
    const teleopHref = relativeHref(page.outRel, "docs/system/teleop-and-control.html");
    const autonomyHref = relativeHref(page.outRel, "docs/system/localisation.html");
    const commsHref = relativeHref(page.outRel, "docs/system/comms.html");
    const glossaryHref = relativeHref(page.outRel, "docs/glossary.html");

    const articleBodyHtml = bodyHtml;

    const prevPage = idx > 0 ? flatOrder[idx - 1] : null;
    const nextPage = idx < flatOrder.length - 1 ? flatOrder[idx + 1] : null;

    const pagerHtml = `
      <nav class="doc-pager" aria-label="Page navigation">
        ${
          prevPage
            ? `<a class="pager-link prev" href="${relativeHref(page.outRel, prevPage.outRel)}">
                <span class="pager-dir"><span class="pager-arrow" aria-hidden="true">←</span> Previous</span>
                <span class="pager-title">${escapeHtml(prevPage.label)}</span>
              </a>`
            : "<span></span>"
        }
        ${
          nextPage
            ? `<a class="pager-link next" href="${relativeHref(page.outRel, nextPage.outRel)}">
                <span class="pager-dir">Next <span class="pager-arrow" aria-hidden="true">→</span></span>
                <span class="pager-title">${escapeHtml(nextPage.label)}</span>
              </a>`
            : ""
        }
      </nav>`;

    const html = `<!doctype html>
<html lang="en-GB" data-root="${rootPrefix}" data-theme="dark">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
  <title>${escapeHtml(page.label)} · INNEX-1</title>
  <link rel="preload" href="${fontSansHref}" as="font" type="font/woff2" crossorigin/>
  <link rel="preload" href="${fontBrandHref}" as="font" type="font/woff2" crossorigin/>
  <script>
    (() => {
      try {
        const stored = localStorage.getItem("innex-theme");
        const theme = stored === "light" || stored === "dark"
          ? stored
          : (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
        document.documentElement.dataset.theme = theme;
      } catch {}
    })();
  </script>
  <link rel="stylesheet" href="${cssHref}"/>
</head>
<body>
  <a class="skip-link" href="#main-content">Skip to content</a>

  <header class="topbar">
    <a class="brand" href="${homeHref}">
      <span class="brand-mark">INNEX-1</span>
      <span class="brand-sub">InnovaRobotics</span>
    </a>

    <div class="topbar-actions">
      <a class="topbar-text-link" href="${glossaryHref}">Glossary</a>
      <button type="button" class="search-trigger" id="search-open" aria-label="Search documentation (Command K)">
        <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="6.8" cy="6.8" r="4.8" fill="none" stroke="currentColor" stroke-width="1.5"/><line x1="10.4" y1="10.4" x2="14" y2="14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
        <span>Search</span>
        <kbd class="search-kbd">⌘K</kbd>
      </button>
      <button type="button" class="icon-btn" id="theme-toggle" aria-label="Toggle colour theme">
        <svg class="theme-icon-sun" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" aria-hidden="true">
          <circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1"/>
        </svg>
        <svg class="theme-icon-moon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M13.2 9.8A5.4 5.4 0 0 1 6.2 2.8a5.6 5.6 0 1 0 7 7Z"/>
        </svg>
      </button>
      <a class="icon-btn" href="https://github.com/InnovaRobotics/innex-1" aria-label="INNEX-1 GitHub repository">
        <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 1.5a6.5 6.5 0 0 0-2.05 12.67c.32.06.44-.14.44-.31v-1.1c-1.8.39-2.18-.87-2.18-.87-.3-.75-.72-.95-.72-.95-.59-.4.04-.4.04-.4.65.05 1 .67 1 .67.58 1 1.52.71 1.89.54.06-.42.23-.71.41-.87-1.44-.16-2.95-.72-2.95-3.2 0-.71.25-1.29.67-1.74-.07-.16-.29-.82.06-1.72 0 0 .55-.18 1.79.67a6.2 6.2 0 0 1 3.26 0c1.24-.85 1.79-.67 1.79-.67.35.9.13 1.56.06 1.72.42.45.67 1.03.67 1.74 0 2.49-1.52 3.04-2.96 3.2.24.2.44.6.44 1.21v1.79c0 .17.12.38.45.31A6.5 6.5 0 0 0 8 1.5Z"/></svg>
      </a>
    </div>
  </header>

  <dialog class="search-dialog" id="search-dialog" aria-label="Search documentation">
    <div class="search-header">
      <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="6.8" cy="6.8" r="4.8" fill="none" stroke="currentColor" stroke-width="1.5"/><line x1="10.4" y1="10.4" x2="14" y2="14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
      <label for="search-input" class="sr-only">Search documentation</label>
      <input id="search-input" class="search-input" type="text" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="search-results" placeholder="Search pages, ROS topics, commands…"/>
      <button type="button" class="search-esc" id="search-esc" aria-label="Close search">Esc</button>
    </div>
    <div id="search-status" class="sr-only" role="status"></div>
    <ul class="search-results" id="search-results" role="listbox" aria-label="Search results"></ul>
  </dialog>

  <details class="mobile-nav">
    <summary>
      <span>${escapeHtml(page.groupTitle)} · ${escapeHtml(page.label)}</span>
      <svg class="group-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5L10.5 8L6 12.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </summary>
    <nav class="mobile-nav-panel" aria-label="Mobile documentation">
      ${sidebarHtml}
    </nav>
  </details>

  <div class="shell">
    <aside class="sidebar">
      <nav aria-label="Documentation">
        ${sidebarHtml}
      </nav>
    </aside>

    <main id="main-content" class="content-wrap">
      <article class="doc-article" id="doc-article">
        ${articleBodyHtml}
      </article>
      ${pagerHtml}
    </main>

    ${tocHtml}
  </div>

  ${mobileTocHtml}

  <div class="lightbox" id="lightbox" role="dialog" aria-modal="true" aria-label="Image viewer" hidden>
    <div class="lightbox-bar">
      <div class="lightbox-zoom-group" role="group" aria-label="Zoom controls">
        <button type="button" class="lightbox-btn" id="lightbox-zoom-out" aria-label="Zoom out">&minus;</button>
        <button type="button" class="lightbox-btn lightbox-zoom-readout" id="lightbox-zoom-reset" aria-label="Reset zoom">100%</button>
        <button type="button" class="lightbox-btn" id="lightbox-zoom-in" aria-label="Zoom in">+</button>
      </div>
      <button type="button" class="lightbox-close" id="lightbox-close" aria-label="Close image">Close</button>
    </div>
    <div class="lightbox-stage" id="lightbox-stage">
      <img id="lightbox-img" src="" alt="" draggable="false"/>
    </div>
    <p class="lightbox-caption" id="lightbox-caption" hidden></p>
  </div>

  <script src="${glossaryScriptHref}" defer></script>
  <script src="${searchScriptHref}" defer></script>
  <script>
    (() => {
      // 1. Theme toggle (disable colour transitions during switch so nothing smears, then pop icon)
      const themeBtn = document.getElementById("theme-toggle");
      themeBtn?.addEventListener("click", () => {
        const htmlEl = document.documentElement;
        htmlEl.classList.add("theme-switching");
        const next = htmlEl.dataset.theme === "dark" ? "light" : "dark";
        htmlEl.dataset.theme = next;
        try { localStorage.setItem("innex-theme", next); } catch {}
        void htmlEl.offsetHeight;
        requestAnimationFrame(() => {
          htmlEl.classList.remove("theme-switching");
          themeBtn.classList.remove("is-popping");
          void themeBtn.offsetWidth;
          themeBtn.classList.add("is-popping");
        });
      });

      // Keep active sidebar link visible on navigation
      const activeSideLink = document.querySelector('.sidebar a[aria-current="page"]');
      if (activeSideLink) {
        activeSideLink.scrollIntoView({ block: "nearest", behavior: "instant" });
      }

      // 2. Reading progress + Scrollable desktop TOC + Mobile floating TOC sheet
      const progressBar = document.getElementById("read-progress");
      const tocNav = document.getElementById("toc-nav");
      const indicator = document.getElementById("toc-indicator");
      const desktopLinks = [...document.querySelectorAll(".toc-link")];
      const sheetLinks = [...document.querySelectorAll(".toc-sheet-link")];
      const fab = document.getElementById("toc-fab");
      const fabLabel = document.getElementById("toc-fab-label");
      const fabPct = document.getElementById("toc-fab-pct");
      const sheetPct = document.getElementById("toc-sheet-pct");
      const sheet = document.getElementById("toc-sheet");
      const sheetScroll = document.getElementById("toc-sheet-scroll");
      const backdrop = document.getElementById("toc-backdrop");
      const closeBtn = document.getElementById("toc-sheet-close");
      const topBtn = document.getElementById("toc-sheet-top");

      const openSheet = () => {
        if (!sheet || !backdrop || !fab) return;
        backdrop.hidden = false;
        sheet.hidden = false;
        document.documentElement.style.overflow = "hidden";
        requestAnimationFrame(() => {
          backdrop.dataset.open = "true";
          sheet.dataset.open = "true";
          const active = sheet.querySelector('.toc-sheet-link[aria-current="location"]');
          if (active && sheetScroll) active.scrollIntoView({ block: "center", behavior: "instant" });
        });
        fab.setAttribute("aria-expanded", "true");
      };

      const closeSheet = () => {
        if (!sheet || !backdrop || !fab) return;
        delete backdrop.dataset.open;
        delete sheet.dataset.open;
        document.documentElement.style.overflow = "";
        fab.setAttribute("aria-expanded", "false");
        setTimeout(() => {
          backdrop.hidden = true;
          sheet.hidden = true;
        }, 240);
      };

      fab?.addEventListener("click", () => (sheet?.dataset.open === "true" ? closeSheet() : openSheet()));
      backdrop?.addEventListener("click", closeSheet);
      closeBtn?.addEventListener("click", closeSheet);
      topBtn?.addEventListener("click", () => {
        closeSheet();
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
      sheetLinks.forEach((l) => l.addEventListener("click", closeSheet));
      window.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && sheet?.dataset.open === "true") closeSheet();
      });

      const targets = desktopLinks
        .map((link) => ({
          id: link.dataset.tocId || "",
          text: link.textContent?.trim() || "Contents",
          link,
          sheetLink: sheetLinks.find((s) => s.dataset.tocSheetId === link.dataset.tocId),
          el: document.getElementById(link.dataset.tocId || ""),
        }))
        .filter((x) => x.el);

      let activeId = "";
      const setActive = (item, instant = false) => {
        if (!item || item.id === activeId) return;
        activeId = item.id;
        desktopLinks.forEach((l) => {
          if (l === item.link) l.setAttribute("aria-current", "location");
          else l.removeAttribute("aria-current");
        });
        sheetLinks.forEach((l) => {
          if (l === item.sheetLink) l.setAttribute("aria-current", "location");
          else l.removeAttribute("aria-current");
        });
        if (fabLabel) fabLabel.textContent = item.text;

        if (tocNav && indicator) {
          const navRect = tocNav.getBoundingClientRect();
          const linkRect = item.link.getBoundingClientRect();
          if (linkRect.height > 0) {
            const top = linkRect.top - navRect.top + tocNav.scrollTop;
            if (instant) indicator.style.transition = "none";
            indicator.style.transform = \`translateY(\${top}px)\`;
            indicator.style.height = \`\${linkRect.height}px\`;
            indicator.style.opacity = "1";
            if (instant) {
              indicator.getBoundingClientRect();
              indicator.style.transition = "";
            }
            const viewTop = tocNav.scrollTop;
            const viewBottom = viewTop + tocNav.clientHeight;
            const pad = 28;
            if (top < viewTop + pad) {
              tocNav.scrollTo({ top: Math.max(0, top - pad), behavior: instant ? "instant" : "smooth" });
            } else if (top + linkRect.height > viewBottom - pad) {
              tocNav.scrollTo({ top: top + linkRect.height - tocNav.clientHeight + pad, behavior: instant ? "instant" : "smooth" });
            }
          }
        }
      };

      const onScroll = () => {
        const scrollable = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        const ratio = Math.min(1, Math.max(0, window.scrollY / scrollable));
        if (progressBar) progressBar.style.transform = \`scaleX(\${ratio})\`;
        const pct = \`\${Math.round(ratio * 100)}%\`;
        if (fabPct) fabPct.textContent = pct;
        if (sheetPct) sheetPct.textContent = pct;

        if (!targets.length) return;
        const scrollY = window.scrollY + 132;
        let current = targets[0];
        for (const item of targets) {
          if (item.el && item.el.offsetTop <= scrollY) current = item;
        }
        if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 40) {
          current = targets[targets.length - 1];
        }
        if (current) setActive(current);
      };

      if (targets.length) setActive(targets[0], true);
      onScroll();
      window.addEventListener("scroll", onScroll, { passive: true });
      window.addEventListener("resize", () => {
        onScroll();
        const cur = targets.find((t) => t.id === activeId);
        if (cur) setActive(cur, true);
      }, { passive: true });

      // 3. Interactive zoom + pan Lightbox
      const lightbox = document.getElementById("lightbox");
      const lbStage = document.getElementById("lightbox-stage");
      const lbImg = document.getElementById("lightbox-img");
      const lbCap = document.getElementById("lightbox-caption");
      const lbClose = document.getElementById("lightbox-close");
      const lbZoomIn = document.getElementById("lightbox-zoom-in");
      const lbZoomOut = document.getElementById("lightbox-zoom-out");
      const lbZoomReset = document.getElementById("lightbox-zoom-reset");

      const MIN_SCALE = 1;
      const MAX_SCALE = 4;
      let scale = 1, tx = 0, ty = 0;

      const clampPan = () => {
        if (!lbImg || !lbStage || scale <= 1) { tx = 0; ty = 0; return; }
        const rect = lbStage.getBoundingClientRect();
        const maxX = Math.max(0, (lbImg.offsetWidth * scale - rect.width) / 2 + 40);
        const maxY = Math.max(0, (lbImg.offsetHeight * scale - rect.height) / 2 + 40);
        tx = Math.min(maxX, Math.max(-maxX, tx));
        ty = Math.min(maxY, Math.max(-maxY, ty));
      };

      const renderTransform = (animate = false) => {
        if (!lbImg || !lightbox) return;
        clampPan();
        lbImg.style.transition = animate ? "transform 180ms cubic-bezier(0.22, 1, 0.36, 1)" : "none";
        lbImg.style.transform = \`translate3d(\${tx}px, \${ty}px, 0) scale(\${scale})\`;
        if (lbZoomReset) lbZoomReset.textContent = \`\${Math.round(scale * 100)}%\`;
        lightbox.dataset.zoomed = scale > 1.02 ? "true" : "false";
      };

      const setZoomAt = (nextScale, clientX, clientY, animate = false) => {
        if (!lbStage) return;
        const clamped = Math.min(MAX_SCALE, Math.max(MIN_SCALE, nextScale));
        if (clamped === 1) { scale = 1; tx = 0; ty = 0; renderTransform(animate); return; }
        const rect = lbStage.getBoundingClientRect();
        const cx = (clientX ?? rect.left + rect.width / 2) - (rect.left + rect.width / 2);
        const cy = (clientY ?? rect.top + rect.height / 2) - (rect.top + rect.height / 2);
        const ratio = clamped / scale;
        tx = cx - (cx - tx) * ratio;
        ty = cy - (cy - ty) * ratio;
        scale = clamped;
        renderTransform(animate);
      };

      const resetZoom = (animate = false) => { scale = 1; tx = 0; ty = 0; renderTransform(animate); };

      let lastLbTrigger = null;
      const openLightbox = (img) => {
        if (!lightbox || !lbImg || !lbCap) return;
        lastLbTrigger = img;
        lbImg.src = img.currentSrc || img.src;
        lbImg.alt = img.alt || "";
        const cap = img.closest("figure")?.querySelector("figcaption")?.textContent?.trim() || "";
        lbCap.textContent = cap;
        lbCap.hidden = !cap;
        resetZoom(false);
        document.documentElement.style.overflow = "hidden";
        lightbox.hidden = false;
        requestAnimationFrame(() => {
          lightbox.dataset.open = "true";
          lbClose?.focus();
        });
      };

      const closeLightbox = (instant = false) => {
        if (!lightbox) return;
        delete lightbox.dataset.open;
        document.documentElement.style.overflow = "";
        const finish = () => {
          lightbox.hidden = true;
          resetZoom(false);
          if (lastLbTrigger && typeof lastLbTrigger.focus === "function") lastLbTrigger.focus();
          lastLbTrigger = null;
        };
        if (instant) finish();
        else setTimeout(finish, 160);
      };

      document.querySelectorAll("#doc-article .figure-frame img, #doc-article .photo-frame img").forEach((img) => {
        img.setAttribute("tabindex", "0");
        img.setAttribute("role", "button");
        img.addEventListener("click", () => openLightbox(img));
        img.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openLightbox(img);
          }
        });
      });

      lbClose?.addEventListener("click", closeLightbox);
      lbZoomIn?.addEventListener("click", () => setZoomAt(scale * 1.45, null, null, true));
      lbZoomOut?.addEventListener("click", () => setZoomAt(scale / 1.45, null, null, true));
      lbZoomReset?.addEventListener("click", () => resetZoom(true));

      lbStage?.addEventListener("wheel", (e) => {
        if (lightbox?.dataset.open !== "true") return;
        e.preventDefault();
        const factor = e.ctrlKey ? Math.exp(-e.deltaY * 0.01) : Math.exp(-e.deltaY * 0.0025);
        setZoomAt(scale * factor, e.clientX, e.clientY, false);
      }, { passive: false });

      const pointers = new Map();
      let dragStart = null, moved = false, pinchStartDist = 0, pinchStartScale = 1, pinchLastMid = null;
      let lastTapTime = 0, lastTapX = 0, lastTapY = 0;

      lbStage?.addEventListener("pointerdown", (e) => {
        if (lightbox?.dataset.open !== "true") return;
        lbStage.setPointerCapture(e.pointerId);
        pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
        moved = false;
        if (pointers.size === 1) {
          dragStart = { x: e.clientX, y: e.clientY, tx, ty };
        } else if (pointers.size === 2) {
          const [p1, p2] = [...pointers.values()];
          pinchStartDist = Math.max(1, Math.hypot(p1.x - p2.x, p1.y - p2.y));
          pinchStartScale = scale;
          pinchLastMid = { x: (p1.x + p2.x) / 2, y: (p1.y + p2.y) / 2 };
          dragStart = null;
        }
      });

      lbStage?.addEventListener("pointermove", (e) => {
        if (!pointers.has(e.pointerId)) return;
        pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pointers.size === 2) {
          const [p1, p2] = [...pointers.values()];
          const dist = Math.max(1, Math.hypot(p1.x - p2.x, p1.y - p2.y));
          const mid = { x: (p1.x + p2.x) / 2, y: (p1.y + p2.y) / 2 };
          if (pinchLastMid) { tx += mid.x - pinchLastMid.x; ty += mid.y - pinchLastMid.y; }
          setZoomAt(pinchStartScale * (dist / pinchStartDist), mid.x, mid.y, false);
          pinchLastMid = mid;
          moved = true;
        } else if (pointers.size === 1 && dragStart && scale > 1.02) {
          const dx = e.clientX - dragStart.x;
          const dy = e.clientY - dragStart.y;
          if (Math.hypot(dx, dy) > 4) moved = true;
          tx = dragStart.tx + dx;
          ty = dragStart.ty + dy;
          renderTransform(false);
        }
      });

      const endPointer = (e) => {
        if (!pointers.has(e.pointerId)) return;
        const wasSingle = pointers.size === 1;
        pointers.delete(e.pointerId);
        if (pointers.size < 2) pinchLastMid = null;
        if (pointers.size === 1) {
          const [rem] = [...pointers.values()];
          dragStart = { x: rem.x, y: rem.y, tx, ty };
          return;
        }
        if (wasSingle && !moved) {
          if (e.target === lbStage) { closeLightbox(); return; }
          if (e.target === lbImg) {
            const now = Date.now();
            const isDoubleTap = e.pointerType === "touch" && now - lastTapTime < 300 && Math.hypot(e.clientX - lastTapX, e.clientY - lastTapY) < 40;
            if (e.pointerType !== "touch" || isDoubleTap) {
              if (scale > 1.05) resetZoom(true);
              else setZoomAt(2.2, e.clientX, e.clientY, true);
              lastTapTime = 0;
            } else {
              lastTapTime = now; lastTapX = e.clientX; lastTapY = e.clientY;
            }
          }
        }
        dragStart = null;
      };

      lbStage?.addEventListener("pointerup", endPointer);
      lbStage?.addEventListener("pointercancel", endPointer);

      window.addEventListener("keydown", (e) => {
        if (lightbox?.dataset.open !== "true") return;
        if (e.key === "Escape") closeLightbox(true);
        else if (e.key === "+" || e.key === "=") setZoomAt(scale * 1.4, null, null, false);
        else if (e.key === "-") setZoomAt(scale / 1.4, null, null, false);
        else if (e.key === "0") resetZoom(false);
      });
    })();
  </script>
</body>
</html>`;

    const destPath = path.join(DIST_DIR, page.outRel);
    fs.mkdirSync(path.dirname(destPath), { recursive: true });
    fs.writeFileSync(destPath, html, "utf8");
  });

  return flatOrder.length;
}

const count = buildAllPages();
console.log(`Built ${count} documentation pages into ${DIST_DIR}`);

if (process.argv.includes("--serve")) {
  const port = Number(process.env.PORT || 4321);
  const mime = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
  };
  const server = http.createServer((req, res) => {
    const urlPath = decodeURIComponent((req.url || "/").split("?")[0]);
    if (urlPath.endsWith(".html") || urlPath === "/" || urlPath.endsWith("/")) {
      buildAllPages();
    }
    let rel = urlPath.replace(/^\/+/, "");
    if (!rel || rel.endsWith("/")) rel = path.posix.join(rel, "index.html");
    const filePath = path.join(DIST_DIR, rel);
    if (!filePath.startsWith(DIST_DIR) || !fs.existsSync(filePath)) {
      res.writeHead(404);
      res.end("Not found");
      return;
    }
    const ext = path.extname(filePath);
    const headers = { "Content-Type": mime[ext] || "application/octet-stream" };
    if (ext === ".woff2" || ext === ".jpg" || ext === ".jpeg" || ext === ".png" || ext === ".webp") {
      headers["Cache-Control"] = "public, max-age=3600";
    }
    res.writeHead(200, headers);
    res.end(fs.readFileSync(filePath));
  });
  server.listen(port, "127.0.0.1", () => {
    console.log(`Serving all INNEX-1 docs on http://127.0.0.1:${port}`);
  });
}
