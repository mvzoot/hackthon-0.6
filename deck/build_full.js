const pptxgen = require("pptxgenjs");
const path = require("path");
// Rebuild the pitch deck:  cd deck && npm install pptxgenjs && node build.js
let applyTheme = async () => {};   // optional theme step (not needed: colours are set on every shape)

const OUT = path.join(__dirname, "..", "AutoCorp_full_presentation.pptx");
const BG = "0F0A1F", CARD = "1C1433", CARD2 = "261B45", LINE = "3B2D63";
const PURPLE = "C084FC", PINK = "EC4899", GREEN = "34D399", RED = "F87171", AMBER = "FBBF24", BLUE = "60A5FA", LIME = "4ADE80";
const TEXT = "F1F5F9", MUTED = "A9A3C4";
const HEAD = "Arial", BODY = "Calibri";

const THEME = {
  name: "AutoCorp Night", headFontFace: HEAD, bodyFontFace: BODY,
  colors: { dk1: BG, lt1: TEXT, dk2: CARD, lt2: MUTED, accent1: PURPLE, accent2: GREEN, accent3: RED,
            accent4: AMBER, accent5: BLUE, accent6: PINK, hlink: PURPLE, folHlink: PINK },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";           // 10 x 5.625 in
pres.title = "AutoCorp full presentation";
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };

pres.defineSlideMaster({
  title: "AC_TITLE",
  background: { color: BG },
  objects: [],
});
pres.defineSlideMaster({
  title: "AC_CONTENT",
  background: { color: BG },
  margin: [0.4, 0.5, 0.4, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.75, fontFace: HEAD, fontSize: 28,
                                bold: true, color: TEXT, valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "AUTOCORP", options: { x: 0.5, y: 5.2, w: 2, h: 0.25, fontFace: HEAD, fontSize: 9, bold: true, color: MUTED,
                                            charSpacing: 3, margin: 0 } } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.25, fontFace: BODY, fontSize: 10, color: MUTED, align: "right" },
});

const card = (s, name, x, y, w, h, fill = CARD) =>
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill }, line: { color: LINE, width: 0.75 }, objectName: name });
const dot = (s, name, x, y, d, color, label, fs = 14) => {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color, width: 0 }, objectName: name });
  if (label) s.addText(label, { x, y, w: d, h: d, align: "center", valign: "middle", fontFace: HEAD, fontSize: fs, bold: true,
                                 color: BG, margin: 0, isTextBox: true, objectName: name + " label" });
};
const txt = (s, name, text, o) => s.addText(text, { fontFace: BODY, color: TEXT, margin: 0, valign: "top", isTextBox: true, objectName: name, ...o });
const arrow = (s, name, x1, y1, x2, y2, color = MUTED) => {
  const o = { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.max(Math.abs(x2 - x1), 0.001), h: Math.max(Math.abs(y2 - y1), 0.001),
              line: { color, width: 1.5, endArrowType: "triangle" }, objectName: name };
  if (y2 < y1) o.flipV = true;
  s.addShape(pres.shapes.LINE, o);
};
require("./slides_full.js")(pres, { BG, CARD, CARD2, LINE, PURPLE, PINK, GREEN, RED, AMBER, BLUE, LIME, TEXT, MUTED, HEAD, BODY, OUT, card, dot, txt, arrow, path });
