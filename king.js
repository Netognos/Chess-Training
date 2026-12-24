// The coach: a chess king of the player's own colour that has come to life (our own drawing, plain SVG).
//   kingSvg(side, mood)   side is no longer used; mood: calm, happy, proud, sly, thinking, worried, grave, shocked, lost
// The king is made of what the pieces are made of (ivory or ebony), with gold, velvet and ermine. The eyes blink and
// the chest breathes (review.css, class rv-king; off when the device asks for less motion).
const LOOK = {
  white: { skin: ["#fbe3c4", "#ecc096", "#bf8a5c"], line: "#6b4f2e", hair: ["#ffffff", "#e9e2d4", "#b9ab92"], robe: ["#2f8a63", "#1c5a41", "#0f3527"], brow: "#a08c68", lip: "#b9705c", iris: "#2b7a57", velvet: ["#c2413a", "#7c1f22"], cheek: "#e79a7b" },
  black: { skin: ["#b4c1d4", "#7f91aa", "#46566f"], line: "#10161f", hair: ["#eef2f7", "#b3bfcd", "#6f7e92"], robe: ["#a83a3f", "#6f1f29", "#3b0e16"], brow: "#dfe6ee", lip: "#2a3547", iris: "#e0a52e", velvet: ["#3f6fb0", "#1d3a66"], cheek: "#a9b9d0" },
};
// l, r: the two brows as [outer y, inner y] shifts; open: the eyes; look: where the pupils point; pose: how the head is held;
// shut: eyes closed with joy; low: heavy upper lids; hand: what the glove does
const SMILE = "M46 85q14 5 28 0q-3 13-14 13t-14-13z";
const MOOD = {
  calm: { l: [0, 0], r: [0, 0], open: 1, look: [1.200, 0.400], mouth: "M50 88q10 6 20 0", pose: "rotate(1 60 100)" },
  happy: { l: [-2, -2.500], r: [-2, -2.500], open: 1, look: [1.200, 0], mouth: SMILE, fill: 1, cheeks: 1, pose: "rotate(4 60 100)" },
  proud: { l: [-4, -3.500], r: [-4, -3.500], shut: 1, open: 1, look: [0, 0], mouth: SMILE, fill: 1, cheeks: 1, pose: "translate(0 -1) rotate(-4 60 100)", hand: "thumb" },
  sly: { l: [1, 2], r: [-7, -5], open: 0.900, look: [2, 0.300], mouth: "M49 89q11 5 22-6", pose: "rotate(5 60 100)" },
  thinking: { l: [1.500, 2.500], r: [-6, -5], open: 0.950, look: [2.200, -2], mouth: "M54 91q7-3 13 0", pose: "rotate(6 60 100)" },
  worried: { l: [4, -5], r: [4, -5], open: 1.050, look: [0.800, 1.400], mouth: "M49 95q11-9 22 0", pose: "translate(0 2) rotate(-3 60 100)", drop: 1 },
  grave: { l: [3, -3], r: [3, -3], open: 0.950, look: [1, 1], mouth: "M51 92.500q10-4 20 0", pose: "translate(0 1) rotate(2 60 100)" },
  shocked: { l: [-7, -7], r: [-7, -7], open: 1.500, look: [0.500, 0], mouth: "M52 93a8 8.500 0 1 0 16 0a8 8.500 0 1 0-16 0z", fill: 2, pose: "translate(0 -1)", drop: 1 },
  lost: { l: [5, -4], r: [5, -4], open: 0.800, look: [0, 2.200], low: 1, mouth: "M50 95q10-7 20 0", pose: "translate(0 5) rotate(7 60 100)", tilt: 1 },
};
let n = 0;
// The drawn pictures (king/*.webp) in the app; a review file outside the app has no pictures and draws him itself (below).
// Moods of the review -> picture; a picture can also be asked for by its own name.
const PIC = { calm: "explain", happy: "thumb", proud: "cheer", sly: "wink", thinking: "wonder", worried: "warning", grave: "stern", lost: "sad" };
const PICS = new Set("thumb cheer explain think idea stern sad angry shocked wink wonder clap knightmove read teach relax fist love facepalm warning coffee trophy laptop wave".split(" "));
const DRAWN = { trophy: "proud", clap: "proud", idea: "happy", think: "thinking", wave: "happy" };
// always the white king, whichever colour the player has (the first argument is kept for the callers)
export function kingSvg(_side, mood = "calm") {
  const pic = PICS.has(mood) ? mood : PIC[mood] || PIC.calm;
  if (globalThis.ccKing) return `<img class="rv-king" src="${globalThis.ccKing}${pic}.webp" alt="Your coach, the king" width="260" height="260" decoding="async">`;
  mood = DRAWN[mood] || mood;
  const side = "white";
  const L = LOOK[side] || LOOK.white, M = MOOD[mood] || MOOD.calm, id = `k${++n}`;
  const u = (x) => `url(#${id}${x})`;
  const grad = (k, c, a = 'x1="0" y1="0" x2="0" y2="1"') => `<linearGradient id="${id}${k}" ${a}>${c.map((x, i) => `<stop offset="${(i / (c.length - 1)).toFixed(2)}" stop-color="${x}"/>`).join("")}</linearGradient>`;
  const brow = (x, d, [o, q]) => `<path d="M${x - 8 * d} ${57 + o}Q${x - d} ${51.500 + (o + q) / 2} ${x + 7.500 * d} ${57.500 + q}" fill="none" stroke="${L.line}" stroke-width="5.200" stroke-linecap="round"/><path d="M${x - 8 * d} ${57 + o}Q${x - d} ${51.500 + (o + q) / 2} ${x + 7.500 * d} ${57.500 + q}" fill="none" stroke="${L.brow}" stroke-width="3.600" stroke-linecap="round"/>`;
  const eye = (x, d, b) => `<g>${M.shut ? `<path d="M${x - 6.500} 67q6.500-8 13 0" fill="none" stroke="${L.line}" stroke-width="2.600" stroke-linecap="round"/>` : `<ellipse cx="${x}" cy="66" rx="6.600" ry="${(5 * M.open).toFixed(2)}" fill="#fffdf8" stroke="${L.line}" stroke-width="1"/>
      <g transform="translate(${M.look[0]} ${M.look[1]})"><circle cx="${x}" cy="66" r="3.500" fill="${L.iris}"/><circle cx="${x}" cy="66" r="1.900" fill="#14100c"/><circle cx="${x + 1.200}" cy="64.600" r="1.150" fill="#fff"/></g>
      ${M.low ? `<path d="M${x - 7} 66.500a7 6 0 0 1 14 0q-7-2-14 0z" fill="${u("s")}" stroke="${L.line}" stroke-width="1"/>` : `<path d="M${x - 7} ${66 - 3 * M.open}q7-${(4.600 * M.open).toFixed(1)} 14 0" fill="none" stroke="${L.line}" stroke-width="1.900" stroke-linecap="round"/>`}
      <path class="lid" d="M${x - 7} 66a7 5.600 0 0 1 14 0a7 5.600 0 0 1-14 0z" fill="${u("s")}" stroke="${L.line}" stroke-width=".9"/>`}${brow(x, d, b)}</g>`;
  // a hand with the thumb up
  const HAND = {
    thumb: `<path d="M88 142l3-13h22l4 13z" fill="${u("r")}" stroke="${L.robe[2]}" stroke-width="1.200"/><g transform="translate(0 -15)"><path d="M93 116c-1-7 1-12 3-17 1-4 7-3 7 1 0 4-1 8-1 11h9c4 0 5 5 2 6 3 2 2 6-1 7 2 2 1 6-2 6 1 3-1 6-4 6H94c-4 0-6-3-6-8s2-9 5-12z" fill="${u("s")}" stroke="${L.line}" stroke-width="1.300" stroke-linejoin="round"/><path d="M101 117h10M101 124h9M101 130h7" stroke="${L.line}" stroke-width="1" stroke-linecap="round" opacity=".7"/></g><path d="M89 119.500h23q3 0 3 4t-3 4H89q-3 0-3-4t3-4z" fill="${u("e")}" stroke="#a99c86" stroke-width="1.100"/>` };
  const orb = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${u("g")}" stroke="#6d4a0c" stroke-width=".9"/><circle cx="${x - r * 0.300}" cy="${y - r * 0.350}" r="${r * 0.280}" fill="#fff6d0"/>`;
  const gem = (x, c) => `<path d="M${x} 44.200l3 2.900-3 2.900-3-2.900z" fill="${c}" stroke="#6d4a0c" stroke-width=".7"/><path d="M${x} 45.200l1.400 1.700-2.600 0z" fill="#fff" opacity=".6"/>`;
  return `<svg class="rv-king m-${mood}" viewBox="1 -3 118 143" role="img" aria-label="Your coach, the king">
  <defs>${grad("s", L.skin, 'x1="0.1" y1="0" x2="0.9" y2="1"')}${grad("h", L.hair)}${grad("r", L.robe)}${grad("v", L.velvet)}${grad("g", ["#fff0a8", "#e8b93c", "#a8730f"])}${grad("e", ["#ffffff", "#e6dccb"])}</defs>
  <g class="body">
    <path d="M3 142C4 116 22 106 42 101h36c20 5 38 15 39 41z" fill="${u("r")}" stroke="${L.robe[2]}" stroke-width="1.500"/>
    <path d="M22 142q1-16 7-25M98 142q-1-16-7-25" fill="none" stroke="${L.robe[2]}" stroke-width="1.600" opacity=".7"/>
    <path d="M10 124q8-10 18-13M110 124q-8-10-18-13" fill="none" stroke="#fff" stroke-width="1.500" opacity=".18"/>
    <path d="M27 104C34 94 45 96 60 96s26-2 33 8c4 7-2 13-9 13-3 8-13 13-24 13s-21-5-24-13c-7 0-13-6-9-13z" fill="${u("e")}" stroke="#a99c86" stroke-width="1.200"/>
    <g fill="#2b2622"><path d="M34 105l1.500 5-3 0zM43 113l1.500 5-3 0zM86 105l1.500 5-3 0zM77 113l1.500 5-3 0zM51 121l1.500 5-3 0zM69 121l1.500 5-3 0z"/></g>
  </g>
  <g class="head"><g transform="${M.pose}"><g transform="translate(60 102) scale(1.200) translate(-60 -102)">
    <path d="M36 50C26 62 27 86 35 100c5 5 10 4 13 1L72 101c3 3 8 4 13 -1 8-14 9-38-1-50z" fill="${u("h")}" stroke="${L.line}" stroke-width="1.100"/>
    <ellipse cx="36.500" cy="68" rx="4" ry="6" fill="${u("s")}" stroke="${L.line}" stroke-width="1"/><ellipse cx="83.500" cy="68" rx="4" ry="6" fill="${u("s")}" stroke="${L.line}" stroke-width="1"/>
    <path d="M37 48h46c1 10 1 22-1 32-3 12-12 20-22 20s-19-8-22-20c-2-10-2-22-1-32z" fill="${u("s")}" stroke="${L.line}" stroke-width="1.200"/>
    <path d="M81 52c1 12 1 24-3 34-2 5-6 9-10 11 5-12 7-28 6-45z" fill="${L.skin[2]}" opacity=".45"/>
    <ellipse cx="45" cy="75" rx="4.500" ry="2.800" fill="${L.cheek}" opacity=".38"/><ellipse cx="75" cy="75" rx="4.500" ry="2.800" fill="${L.cheek}" opacity=".38"/>
    <path d="M37 70c1 7 4 11 9 11 4 0 8-3 14-3s10 3 14 3c5 0 8-4 9-11 3 14 0 27-8 35-5 6-10 9-12 13-6-4-13-7-18-13-8-8-11-21-8-35z" fill="${u("h")}" stroke="${L.line}" stroke-width="1.200"/>
    <path d="M44 88c1 8 5 15 10 20M76 88c-1 8-5 15-10 20M60 95v17M51 95c1 6 3 11 6 15M69 95c-1 6-3 11-6 15" fill="none" stroke="${L.hair[2]}" stroke-width="1.100" stroke-linecap="round" opacity=".8"/>
    ${M.cheeks ? `<g fill="${L.cheek}" opacity=".55"><ellipse cx="43" cy="76" rx="5.500" ry="3.200"/><ellipse cx="79" cy="76" rx="5" ry="3.200"/></g>` : ""}
    <g transform="translate(2 0)">
      <path d="${M.mouth}" fill="${M.fill ? "#5a1f1c" : "none"}" stroke="${M.fill ? L.line : side === "black" ? "#1d2635" : "#8a3f35"}" stroke-width="${M.fill ? 1.100 : 2.800}" stroke-linecap="round"/>
      ${M.fill === 1 ? `<path d="M48 86.500q12 4 24 0l-1.500 4q-10.500 3-21 0z" fill="#fff"/>` : ""}
      <path d="M60 80c-4-3-9-2-12 1-2 2-5 3-8 1 2 5 7 7 12 5 4-1.300 7-3 8-5 1 2 4 3.700 8 5 5 2 10 0 12-5-3 2-6 1-8-1-3-3-8-4-12-1z" fill="${u("h")}" stroke="${L.line}" stroke-width="1"/>
      <path d="M58 62c-1 6-3 9-4 12-.5 3 3 4 6 4s6.500-1 6-4c-1-3-3-6-4-12" fill="${u("s")}" stroke="${L.line}" stroke-width="1.100" stroke-linecap="round"/><path d="M59.500 63l-.8 10" stroke="#fff" stroke-width="1.500" opacity=".45" stroke-linecap="round"/>
    </g>
    ${eye(49.500, 1, M.l)}${eye(73, -1, M.r)}
    ${M.drop ? `<path d="M87 56c3 5 4 7 4 9a3.600 3.600 0 0 1-7.200 0c0-2 1-4 3.200-9z" fill="#8fd0f2" stroke="#3b7fa6" stroke-width=".9"/>` : ""}
    <g transform="${M.tilt ? "rotate(9 60 50)" : ""}"><g transform="translate(0 13.200) scale(1 .7)">
    <path d="M34 42C28 32 27 22 33 17c8 3 13 8 15 14 2-7 6-12 12-14 6 2 10 7 12 14 2-6 7-11 15-14 6 5 5 15-1 25z" fill="${u("v")}" stroke="#4a1012" stroke-width=".8"/>
    <path d="M32 43C24 32 24 20 32 14c9 3 15 9 17 17 1-8 5-14 11-17 6 3 10 9 11 17 2-8 8-14 17-17 8 6 8 18 0 29l-5 0c6-9 7-17 3-22-6 3-10 9-11 19l-6 0c0-9-3-15-9-19-6 4-9 10-9 19l-6 0c-1-10-5-16-11-19-4 5-3 13 3 22z" fill="${u("g")}" stroke="#6d4a0c" stroke-width="1"/>
    <path d="M58 1h4v4.500h4.500v4H62V16h-4V9.500h-4.500v-4H58z" fill="${u("g")}" stroke="#6d4a0c" stroke-width="1" stroke-linejoin="round"/>
    ${orb(60, 16, 3.200)}${orb(32, 14, 3)}${orb(88, 14, 3)}</g>
    <path d="M30.500 42q29.500-7 59 0l-1.500 10.500q-28-6-56 0z" fill="${u("g")}" stroke="#6d4a0c" stroke-width="1.200"/>
    <path d="M32 44q28-6 56 0" fill="none" stroke="#fff6d0" stroke-width="1" opacity=".8"/>
    ${gem(60, "#d2353a")}<g transform="translate(0 .7)">${gem(47, "#2e78c7")}${gem(73, "#2e78c7")}</g><g transform="translate(0 1.800)">${gem(36.500, "#2a9d63")}${gem(83.500, "#2a9d63")}</g>
    </g></g></g>
  </g>${M.hand ? `<g class="hand">${HAND[M.hand]}</g>` : ""}</svg>`;
}
