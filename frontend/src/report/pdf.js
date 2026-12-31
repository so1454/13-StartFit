import pdf from "pdfmake/build/pdfmake";
import normal from "./NanumGothic-Regular.ttf?url";
import bold from "./NanumGothic-Bold.ttf?url";
import logo from "./f3.svg?raw";
import { reportDefinition } from "./layout.js";
import { PDF_H, PDF_STYLES, PDF_W, buildPdfSheets } from "./pdfHtml.js";
import { sourceUrl } from "../data/report.js";

const fonts = {
  normal: new URL(normal, location.href).href,
  bold: new URL(bold, location.href).href,
};
pdf.setFonts({ Nanum: fonts });
pdf.setUrlAccessPolicy((url) => Object.values(fonts).includes(String(url)));

const A4_W_PT = 595.28;
const A4_H_PT = 841.89;
const SCALE = 2; // 2x Retina crisp text & vector rendering
const SOFT_FIT_MAX_H = 1185; // Tier 2: <= 5.5% overflow gets gentle proportional fit
const MIN_BODY_SCALE = 0.945;

let fontCssPromise = null;
async function toDataUrl(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error("font fetch failed");
  const buf = await res.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return "data:font/ttf;base64," + btoa(binary);
}

function getEmbeddedFontCss() {
  if (!fontCssPromise) {
    fontCssPromise = Promise.all([toDataUrl(fonts.normal), toDataUrl(fonts.bold)]).then(
      ([regUrl, boldUrl]) => `
        @font-face {
          font-family: "NanumPdf";
          src: url("${regUrl}") format("truetype");
          font-weight: 400;
          font-style: normal;
        }
        @font-face {
          font-family: "NanumPdf";
          src: url("${boldUrl}") format("truetype");
          font-weight: 700;
          font-style: normal;
        }
      `,
    );
  }
  return fontCssPromise;
}

function loadSvgImage(svgMarkup) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = (e) => reject(e);
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svgMarkup);
  });
}

function createShadowHost(fontCss) {
  const host = document.createElement("div");
  host.style.cssText =
    `position:fixed;left:-20000px;top:0;width:${PDF_W}px;pointer-events:none;z-index:-1;`;
  const shadow = host.attachShadow({ mode: "open" });
  document.body.appendChild(host);
  return {
    host,
    shadow,
    setHtml(sheetHtml) {
      shadow.innerHTML = `<style>${fontCss}${PDF_STYLES}</style>${sheetHtml}`;
    },
  };
}

function makeContinuationHeader(headerEl) {
  const wrap = document.createElement("div");
  const chBar = headerEl.querySelector(".ch-bar");
  if (chBar) {
    const barClone = chBar.cloneNode(true);
    const leftSpan = barClone.querySelector("span");
    if (leftSpan && !leftSpan.textContent.includes("(계속)")) {
      leftSpan.appendChild(document.createTextNode(" (계속)"));
    }
    wrap.appendChild(barClone);
  }
  return wrap;
}

function applySoftFitIfNeeded(sheetEl) {
  sheetEl.style.height = "auto";
  sheetEl.style.minHeight = PDF_H + "px";
  const measuredH = Math.ceil(sheetEl.scrollHeight);
  if (measuredH <= PDF_H) {
    sheetEl.style.height = PDF_H + "px";
    return measuredH;
  }
  if (measuredH <= SOFT_FIT_MAX_H) {
    const bodyEl = sheetEl.querySelector(".sheet-body");
    const footerEl = sheetEl.querySelector(".wm-footer");
    if (bodyEl) {
      const footerH = footerEl ? Math.ceil(footerEl.getBoundingClientRect().height) : 46;
      const bodyH = Math.ceil(bodyEl.scrollHeight);
      const availH = Math.max(100, PDF_H - footerH - 4);
      const scale = Math.max(MIN_BODY_SCALE, Math.min(0.999, availH / bodyH));
      bodyEl.style.flex = "none";
      bodyEl.style.width = (100 / scale).toFixed(3) + "%";
      bodyEl.style.transform = `scale(${scale.toFixed(4)})`;
      bodyEl.style.transformOrigin = "top left";
      bodyEl.style.marginBottom = `-${Math.ceil(bodyH * (1 - scale))}px`;
      sheetEl.style.height = PDF_H + "px";
      return PDF_H;
    }
  }
  sheetEl.style.height = measuredH + "px";
  return measuredH;
}

/**
 * 3-tier anti-squish sheet expander:
 * - Tier 1 (<= 1123px): keep untouched
 * - Tier 2 (1124..1185px): gentle proportional fit (scale >= 0.945)
 * - Tier 3 (> 1185px): split cleanly at direct block boundaries inside .sheet-body
 */
export function expandSheet(sheetHtml, { setHtml, shadow }) {
  setHtml(sheetHtml);
  const sheetEl = shadow.querySelector(".a4-sheet");
  if (!sheetEl) return [sheetHtml];

  // Cover sheets are never split by card boundaries
  if (sheetEl.classList.contains("cover-sheet")) {
    applySoftFitIfNeeded(sheetEl);
    return [sheetEl.outerHTML];
  }

  sheetEl.style.height = "auto";
  sheetEl.style.minHeight = PDF_H + "px";
  const rawH = Math.ceil(sheetEl.scrollHeight);

  if (rawH <= SOFT_FIT_MAX_H) {
    applySoftFitIfNeeded(sheetEl);
    return [sheetEl.outerHTML];
  }

  const bodyEl = sheetEl.querySelector(".sheet-body");
  if (!bodyEl || bodyEl.children.length <= 2) {
    return [sheetEl.outerHTML];
  }

  const headerEl = bodyEl.children[0];
  const blocks = Array.from(bodyEl.children).slice(1);
  const footerEl = sheetEl.querySelector(".wm-footer");
  const baseClass = sheetEl.className;
  const bodyClass = bodyEl.className;
  const bodyStyle = bodyEl.getAttribute("style") || "";
  const extraBg = Array.from(sheetEl.children).filter(
    (el) => el !== bodyEl && el !== footerEl,
  );

  const buildPageShell = (isCont) => {
    const sec = document.createElement("section");
    sec.className = baseClass;
    sec.style.height = "auto";
    sec.style.minHeight = PDF_H + "px";
    if (!isCont) {
      for (const bg of extraBg) sec.appendChild(bg.cloneNode(true));
    }
    const b = document.createElement("div");
    b.className = bodyClass;
    if (bodyStyle) b.setAttribute("style", bodyStyle);
    b.appendChild(isCont ? makeContinuationHeader(headerEl) : headerEl.cloneNode(true));
    sec.appendChild(b);
    if (footerEl) sec.appendChild(footerEl.cloneNode(true));
    return { sec, body: b };
  };

  const packed = [];
  let current = buildPageShell(false);
  shadow.appendChild(current.sec);
  let blockCount = 0;

  for (const block of blocks) {
    const clone = block.cloneNode(true);
    current.body.appendChild(clone);
    const h = Math.ceil(current.sec.scrollHeight);
    if (h > PDF_H && blockCount >= 1) {
      current.body.removeChild(clone);
      applySoftFitIfNeeded(current.sec);
      packed.push(current.sec.outerHTML);
      shadow.removeChild(current.sec);

      current = buildPageShell(true);
      shadow.appendChild(current.sec);
      current.body.appendChild(clone);
      blockCount = 1;
    } else {
      blockCount += 1;
    }
  }

  applySoftFitIfNeeded(current.sec);
  packed.push(current.sec.outerHTML);
  shadow.removeChild(current.sec);
  return packed;
}

function updateFooterNumber(sheetHtml, pageNo, totalBodyPages, { setHtml, shadow }) {
  setHtml(sheetHtml);
  const footerSpan = shadow.querySelector(".wm-footer span");
  if (footerSpan) {
    footerSpan.textContent =
      String(pageNo).padStart(2, "0") + " / " + String(totalBodyPages).padStart(2, "0");
  }
  const sheetEl = shadow.querySelector(".a4-sheet");
  return sheetEl ? sheetEl.outerHTML : sheetHtml;
}

async function renderSheetToImage(sheetHtml, fontCss, ctxHost) {
  ctxHost.setHtml(sheetHtml);
  const sheetEl = ctxHost.shadow.querySelector(".a4-sheet");
  if (!sheetEl) throw new Error("missing sheet element");

  // Preserve soft-fit height if already fixed, else measure natural height
  const measuredH = Math.max(PDF_H, Math.ceil(sheetEl.scrollHeight));
  sheetEl.style.height = measuredH + "px";

  const sheetRect = sheetEl.getBoundingClientRect();
  const links = Array.from(sheetEl.querySelectorAll("a[href]"))
    .map((a) => {
      const href = sourceUrl(a.getAttribute("href"));
      if (!href) return null;
      const r = a.getBoundingClientRect();
      return {
        href,
        x: r.left - sheetRect.left,
        y: r.top - sheetRect.top,
        w: r.width,
        h: r.height,
      };
    })
    .filter(Boolean);

  // Serialize valid XHTML for SVG foreignObject
  const xhtml = new XMLSerializer().serializeToString(sheetEl);
  const svgMarkup =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${PDF_W}" height="${measuredH}" viewBox="0 0 ${PDF_W} ${measuredH}">` +
    `<foreignObject width="100%" height="100%">` +
    `<div xmlns="http://www.w3.org/1999/xhtml">` +
    `<style>${fontCss}${PDF_STYLES}</style>` +
    xhtml +
    `</div>` +
    `</foreignObject>` +
    `</svg>`;

  const img = await loadSvgImage(svgMarkup);
  // Give Chromium one frame to finish decoding embedded font glyphs inside SVG
  if (document.fonts?.ready) await document.fonts.ready;

  const canvas = document.createElement("canvas");
  canvas.width = PDF_W * SCALE;
  canvas.height = measuredH * SCALE;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#FCFDFC";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

  // Slice vertically only if a single indivisible block still exceeds A4
  const pages = [];
  const slicePx = PDF_H * SCALE;
  for (let y = 0; y < canvas.height; y += slicePx) {
    const h = Math.min(slicePx, canvas.height - y);
    let dataUrl;
    if (y === 0 && h === canvas.height) {
      dataUrl = canvas.toDataURL("image/png");
    } else {
      const pageCanvas = document.createElement("canvas");
      pageCanvas.width = canvas.width;
      pageCanvas.height = slicePx;
      const pCtx = pageCanvas.getContext("2d");
      pCtx.fillStyle = "#FCFDFC";
      pCtx.fillRect(0, 0, pageCanvas.width, pageCanvas.height);
      pCtx.drawImage(canvas, 0, y, canvas.width, h, 0, 0, canvas.width, h);
      dataUrl = pageCanvas.toDataURL("image/png");
    }
    const pageTopCss = y / SCALE;
    const pageLinks = links
      .filter((l) => l.y + l.h > pageTopCss && l.y < pageTopCss + PDF_H)
      .map((l) => ({
        ...l,
        y: l.y - pageTopCss,
      }));
    pages.push({ dataUrl, links: pageLinks });
  }
  return pages;
}

export async function makePdf(r, m) {
  let ctxHost = null;
  try {
    const fontCss = await getEmbeddedFontCss();
    const rawSheets = buildPdfSheets(r, m, logo);
    ctxHost = createShadowHost(fontCss);
    if (document.fonts?.ready) await document.fonts.ready;

    // Expand sheets (cover + body sheets) with 3-tier anti-squish logic
    const coverHtml = rawSheets[0];
    const expandedBody = [];
    for (const html of rawSheets.slice(1)) {
      const parts = expandSheet(html, ctxHost);
      expandedBody.push(...parts);
    }

    const totalBodyPages = expandedBody.length;
    const finalSheets = [
      coverHtml,
      ...expandedBody.map((html, idx) =>
        updateFooterNumber(html, idx + 1, totalBodyPages, ctxHost),
      ),
    ];

    const allPages = [];
    for (const html of finalSheets) {
      const rendered = await renderSheetToImage(html, fontCss, ctxHost);
      allPages.push(...rendered);
    }

    const scaleX = A4_W_PT / PDF_W;
    const scaleY = A4_H_PT / PDF_H;
    const content = [];

    allPages.forEach((page, idx) => {
      const pageStack = [
        {
          image: page.dataUrl,
          width: A4_W_PT,
          height: A4_H_PT,
          absolutePosition: { x: 0, y: 0 },
        },
        ...page.links.map((l) => ({
          text: "\u00A0".repeat(Math.max(2, Math.min(80, Math.round(l.w / 5)))),
          link: l.href,
          fontSize: Math.max(6, l.h * scaleY),
          opacity: 0,
          absolutePosition: { x: l.x * scaleX, y: l.y * scaleY },
        })),
      ];
      if (idx === 0) {
        content.push({ stack: pageStack });
      } else {
        content.push({ text: "", pageBreak: "before" });
        content.push({ stack: pageStack });
      }
    });

    return await pdf
      .createPdf({
        info: { title: m.title, author: "StartFit" },
        pageSize: "A4",
        pageMargins: [0, 0, 0, 0],
        defaultStyle: { font: "Nanum" },
        content,
      })
      .getBlob();
  } catch (err) {
    console.warn("HTML-to-PDF fallback triggered:", err);
    return pdf.createPdf(reportDefinition(r, m, logo)).getBlob();
  } finally {
    ctxHost?.host?.remove();
  }
}
