"use strict";

window.villageArt = function villageArt(canvas) {
  let ctx = canvas.getContext("2d", { alpha: false });
  const ink = "#292a29";
  const cream = "#f4e3ba";
  const tile = 16;
  const still = new Map();
  const textCache = new Map();
  // Seven rows per glyph. The last two rows leave room for descenders and accents.
  const pixelFont = {
    A: ".##./#..#/####/#..#/#..#/..../....",
    B: "###./#..#/###./#..#/###./..../....",
    C: ".##/#../#../#../.##/.../...",
    D: "###./#..#/#..#/#..#/###./..../....",
    E: "###/#../##./#../###/.../...",
    F: "###/#../##./#../#../.../...",
    G: ".###/#.../#.##/#..#/.###/..../....",
    H: "#..#/#..#/####/#..#/#..#/..../....",
    I: "###/.#./.#./.#./###/.../...",
    J: "..#/..#/..#/#.#/.#./.../...",
    K: "#..#/#.#./##../#.#./#..#/..../....",
    L: "#../#../#../#../###/.../...",
    M: "#...#/##.##/#.#.#/#...#/#...#/...../.....",
    N: "#..#/##.#/#.##/#..#/#..#/..../....",
    O: ".##./#..#/#..#/#..#/.##./..../....",
    P: "###./#..#/###./#.../#.../..../....",
    Q: ".##../#..#./#..#./#.##./.####/...../.....",
    R: "###./#..#/###./#.#./#..#/..../....",
    S: ".###/#.../.##./...#/###./..../....",
    T: "#####/..#../..#../..#../..#../...../.....",
    U: "#..#/#..#/#..#/#..#/.##./..../....",
    V: "#...#/#...#/.#.#./.#.#./..#../...../.....",
    W: "#...#/#...#/#.#.#/#.#.#/.#.#./...../.....",
    X: "#...#/.#.#./..#../.#.#./#...#/...../.....",
    Y: "#...#/.#.#./..#../..#../..#../...../.....",
    Z: "####/..#./.#../#.../####/..../....",
    a: "..../.###/#..#/#..#/.###/..../....",
    b: "#../##./#.#/#.#/##./.../...",
    c: ".../.##/#../#../.##/.../...",
    d: "..#/.##/#.#/#.#/.##/.../...",
    e: ".../.#./###/#../.##/.../...",
    f: ".##/#../##./#../#../.../...",
    g: ".../.##/#.#/#.#/.##/..#/##.",
    h: "#../##./#.#/#.#/#.#/.../...",
    i: "#/./#/#/#/./.",
    j: ".#/../.#/.#/.#/.#/#.",
    k: "#../#.#/##./#.#/#.#/.../...",
    l: "#./#./#./#./.#/../..",
    m: "...../##.#./#.#.#/#.#.#/#.#.#/...../.....",
    n: ".../##./#.#/#.#/#.#/.../...",
    o: ".../.#./#.#/#.#/.#./.../...",
    p: ".../##./#.#/#.#/##./#../#..",
    q: ".../.##/#.#/#.#/.##/..#/..#",
    r: ".../#.#/##./#../#../.../...",
    s: ".../.##/#../..#/##./.../...",
    t: ".#./###/.#./.#./..#/.../...",
    u: ".../#.#/#.#/#.#/.##/.../...",
    v: ".../#.#/#.#/#.#/.#./.../...",
    w: "...../#...#/#.#.#/#.#.#/.#.#./...../.....",
    x: ".../#.#/.#./.#./#.#/.../...",
    y: ".../#.#/#.#/#.#/.##/..#/##.",
    z: ".../###/..#/.#./###/.../...",
    "0": ".#./#.#/#.#/#.#/.#./.../...",
    "1": ".#./##./.#./.#./###/.../...",
    "2": ".#./#.#/..#/.#./###/.../...",
    "3": "##./..#/.##/..#/##./.../...",
    "4": "#.#/#.#/###/..#/..#/.../...",
    "5": "###/#../##./..#/##./.../...",
    "6": ".##/#../##./#.#/.#./.../...",
    "7": "###/..#/.#./.#./.#./.../...",
    "8": ".#./#.#/.#./#.#/.#./.../...",
    "9": ".#./#.#/.##/..#/##./.../...",
    " ": ".../.../.../.../.../.../...",
    ".": "././././#/./.",
    ",": "../../../../.#/#./..",
    ":": "./#/./#/././.",
    ";": "../.#/../.#/.#/#./..",
    "!": "#/#/#/./#/./.",
    "?": "##./..#/.#./.../.#./.../...",
    "'": "#/#/././././.",
    '"': "#.#/#.#/.../.../.../.../...",
    "-": ".../.../###/.../.../.../...",
    "_": ".../.../.../.../.../###/...",
    "/": "..#/..#/.#./#../#../.../...",
    "(": ".#/#./#./#./.#/../..",
    ")": "#./.#/.#/.#/#./../..",
    "+": ".../.#./###/.#./.../.../...",
    "=": ".../###/.../###/.../.../...",
    "%": "#...#/...#./..#../.#.../#...#/...../.....",
    "#": ".#.#./#####/.#.#./#####/.#.#./...../.....",
    "&": ".##../#..#./.##../#..#./.##.#/...../.....",
    "·": "././#/./././.",
    "…": "...../...../...../...../#.#.#/...../.....",
    "→": "..#../...#./#####/...#./..#../...../.....",
    "←": "..#../.#.../#####/.#.../..#../...../.....",
    "«": "...../.#.#./#.#../.#.#./...../...../.....",
    "»": "...../.#.#./..#.#/.#.#./...../...../.....",
    ç: ".../.##/#../#../.##/.#./#..",
    Ç: ".##/#../#../#../.##/.#./#..",
    Œ: ".####/#.#../#.##./#.#../.####/...../.....",
    œ: "...../.#.##/#.#.#/#.##./.#.##/...../....."
  };
  const missingGlyph = "###/#.#/#.#/#.#/###/.../...";
  const riverBanks = [
    [209, 250], [211, 253], [214, 257], [218, 263], [224, 267], [225, 270],
    [219, 263], [211, 257], [204, 249], [198, 245], [196, 243], [199, 246],
    [204, 253], [213, 259], [222, 268], [228, 276], [232, 280]
  ];
  const forest = [
    ["#293d39", "#263a36", "#304540"], ["#48654c", "#49684e", "#4e6d50"]
  ];
  const pasture = ["#7e925e", "#829662", "#849863", "#778b59"];
  const pineColors = [
    ["#253832", "#345146", "#446358", "#526d5d"],
    ["#29423a", "#3b6250", "#54795d", "#66916d"]
  ];
  const trees = [
    [0, 27, 24], [20, 32, 24], [41, 22, 21], [58, 25, 16], [102, 24, 21], [122, 34, 24],
    [147, 29, 21], [166, 29, 16], [188, 31, 24], [202, 44, 18], [0, 64, 26], [18, 60, 16],
    [42, 59, 23], [105, 61, 17], [8, 92, 23], [27, 86, 20], [56, 83, 14], [99, 87, 16],
    [192, 92, 23], [213, 102, 19], [6, 133, 27], [20, 119, 17], [101, 80, 14],
    [3, 173, 21], [14, 201, 16], [103, 172, 12], [187, 176, 12], [190, 219, 18],
    [2, 247, 25], [17, 266, 24], [43, 268, 18], [68, 267, 23], [91, 265, 22],
    [117, 266, 24], [137, 255, 17], [160, 266, 20], [178, 257, 21], [204, 246, 17], [213, 269, 19]
  ];
  const grove = [
    [274, 27, 15], [293, 32, 19], [317, 24, 16], [346, 21, 17],
    [397, 26, 19], [429, 28, 17], [466, 40, 23], [478, 78, 20],
    [284, 77, 14], [469, 111, 16], [478, 151, 15], [480, 203, 22],
    [283, 179, 14], [274, 217, 14], [277, 238, 17], [290, 267, 15], [466, 268, 18], [483, 263, 21]
  ];
  const boxTags = {
    groupe: "#93bd85", gpo: "#a59ac7", fsmo: "#efce81", partage: "#7fb4c2",
    politique: "#d68d81", lecteur: "#83baaa"
  };

  function rect(x, y, w, h, color) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  }

  function sprite(x, y, rows, colors) {
    rows.forEach((row, dy) => {
      for (let dx = 0; dx < row.length; dx++) {
        const color = colors[row[dx]];
        if (color) rect(x + dx, y + dy, 1, 1, color);
      }
    });
  }

  function line(x, y, endX, endY, color) {
    const dx = Math.abs(endX - x);
    const dy = -Math.abs(endY - y);
    const sx = x < endX ? 1 : -1;
    const sy = y < endY ? 1 : -1;
    let error = dx + dy;
    while (true) {
      rect(x, y, 1, 1, color);
      if (x === endX && y === endY) break;
      const twice = 2 * error;
      if (twice >= dy) { error += dy; x += sx; }
      if (twice <= dx) { error += dx; y += sy; }
    }
  }

  // Accented letters = base glyph + a mark in the two rows reserved above every glyph.
  const marks = { acute: ["..#", ".#."], grave: ["#..", ".#."], circ: [".#.", "#.#"], uml: ["...", "#.#"] };
  const composed = {
    é: ["e", "acute"], è: ["e", "grave"], ê: ["e", "circ"], ë: ["e", "uml"],
    à: ["a", "grave"], â: ["a", "circ"], ä: ["a", "uml"],
    î: ["ı", "circ"], ï: ["ı", "uml"], ô: ["o", "circ"], ö: ["o", "uml"],
    ù: ["u", "grave"], û: ["u", "circ"], ü: ["u", "uml"],
    É: ["E", "acute"], È: ["E", "grave"], Ê: ["E", "circ"], À: ["A", "grave"]
  };
  pixelFont["ı"] = "./#/#/#/#/./.";

  function glyphRows(letter) {
    const parts = composed[letter];
    const base = (pixelFont[parts ? parts[0] : letter] ?? missingGlyph).split("/");
    const top = ["", ""];
    if (parts) {
      const mark = marks[parts[1]];
      const width = Math.max(base[0].length, mark[0].length);
      const pad = (row, size) => ".".repeat(Math.floor((width - size) / 2)) + row
        + ".".repeat(width - size - Math.floor((width - size) / 2));
      return [...mark.map(row => pad(row, row.length)), ...base.map(row => pad(row, row.length))];
    }
    const width = base[0].length;
    return [...top.map(() => ".".repeat(width)), ...base];
  }

  function bitmap(value, color, size) {
    const key = [value, color, size].join("|");
    if (textCache.has(key)) return textCache.get(key);
    const scale = Math.max(1, Math.round(size / 8));
    const glyphs = Array.from(value.normalize("NFC"), glyphRows);
    const width = glyphs.reduce((sum, rows) => sum + rows[0].length + 1, 0) - 1;
    const image = document.createElement("canvas");
    image.width = Math.max(1, width * scale);
    image.height = 9 * scale;
    const pen = image.getContext("2d");
    pen.fillStyle = color;
    let left = 0;
    for (const rows of glyphs) {
      rows.forEach((row, y) => {
        for (let x = 0; x < row.length; x++) {
          if (row[x] === "#") pen.fillRect(left + x * scale, y * scale, scale, scale);
        }
      });
      left += (rows[0].length + 1) * scale;
    }
    textCache.set(key, image);
    return image;
  }

  function plaque(x, y, text, wood = "#4d4739") {
    const label = bitmap(text, cream, 8);
    const left = x - Math.floor(label.width / 2);
    rect(left - 2, y + 1, label.width + 4, 10, ink);
    rect(left - 2, y, label.width + 4, 10, wood);
    ctx.drawImage(label, left, y);
  }

  function bubble(x, y, value, hover = false) {
    const letters = Array.from(value);
    const words = letters.length > 39 ? letters.slice(0, 38).join("").trimEnd() + "…" : value;
    const label = bitmap(words, hover ? cream : "#352d2b", 9);
    const width = label.width + 6;
    const left = Math.max(2, Math.min(canvas.width - width - 2, x - Math.floor(width / 2)));
    const tip = Math.max(1, Math.min(canvas.width - 2, x));
    y = Math.max(2, Math.min(canvas.height - 16, y));
    rect(left, y, width, 13, ink);
    rect(left + 1, y + 1, label.width + 4, 11, hover ? "#30372f" : "#f1dfb8");
    rect(tip - 1, y + 12, 3, 2, ink);
    ctx.drawImage(label, left + 3, y + 1);
  }

  function pine(x, y, size, cleared) {
    const [shadow, below, mid, light] = pineColors[Number(cleared)];
    rect(x - 3, y - 4, 10, 4, cleared ? "#314433" : "#253230");
    rect(x - 2, y - 8, 4, 8, "#4c4239");
    rect(x - 1, y - 6, 1, 5, "#82674d");
    for (let row = 0; row < size; row++) {
      const tier = (row / size * 3) | 0;
      const width = Math.floor(row * .42 + tier * 2 - (row % (size / 3) < 1 ? 2 : 0));
      rect(x - width, y - size - 4 + row, 2 * width + 1, 1, row > size - 4 ? shadow : below);
      if (width > 1 && row < size - 3) {
        rect(x - width + 1, y - size - 4 + row, width, 1, mid);
        if (row % 4 === 1) rect(x - width + 2, y - size - 4 + row, Math.ceil(width / 2), 1, light);
      }
    }
    rect(x, y - size - 5, 1, 2, light);
  }

  function broadleaf(x, y, size) {
    rect(x - 8, y - 3, 22, 4, "#6c7d51");
    rect(x - 2, y - 11, 4, 12, "#544937");
    rect(x - 1, y - 7, 1, 7, "#96724c");
    sprite(x - 11, y - size - 4, [
      "........ooooooo........", ".....ooohhhhhmmoo......", "...oohhhhhhhhhmmmoo....",
      "..ohhllhhhhmmmmmmmo....", ".ohllhhhhhhmmmmmmsso...", ".ohhhhhmmmmmmmmmmmso...",
      "ohhmmmmmmmmmmmmmmmsoo..", "ohmmmmmmmmssmmmmmmmsso.", ".ommmmmmmssssmmmmmsso..",
      ".osmmmmmssssssssmmso...", "..ossmmmmssssssmsoo....", "....oosssssssssoo......",
      ".......oooooooo........"
    ], { o: "#455d43", s: "#57734a", m: "#6d8b54", h: "#8da460", l: "#a8b470" });
  }

  function stone(x, y, light = false) {
    const tone = light ? ["#637252", "#89906e", "#a4a287"] : ["#394138", "#505a50", "#68756a"];
    sprite(x, y, [".hh..", "hmmh.", "mmmmo", ".ooo."], { o: tone[0], m: tone[1], h: tone[2] });
  }

  function tracks(x, y, width, height, left) {
    const [edge, clay, dust] = left ? ["#5d604c", "#898064", "#a29572"] : ["#92915d", "#b8a774", "#c5b07d"];
    rect(x, y, width, height, edge);
    rect(x + 1, y + 1, width - 2, height - 2, clay);
    for (let col = x + 3; col < x + width - 3; col += 6) {
      for (let row = y + 2; row < y + height - 1; row += 5) {
        if ((col * row + row) % 17 < 9) rect(col + row % 3, row, 2, 1, dust);
      }
    }
  }

  function ground(cleared) {
    for (let row = 0; row < 17; row++) {
      const [left, right] = riverBanks[row];
      const y = row * tile;
      for (let col = 0; col < 30; col++) {
        const x = col * tile;
        const seed = (row * 67 + col * 29 + row * col * 7) % 113;
        const west = x < left;
        const tones = west ? forest[Number(cleared)] : pasture;
        rect(x, y, tile, tile, tones[seed % tones.length]);
        for (let i = 0; i < 4; i++) {
          const px = x + (seed * (i + 1) + i * 7) % 15;
          const py = y + (seed * (i + 3) + i * 5) % 15;
          rect(px, py, i % 2 + 1, 1, west ? (cleared ? "#66805a" : "#3d5347") : "#6e8353");
        }
        if (((!west && x > right + 3) || (west && cleared && x + 12 < left)) && seed % 7 === 0) {
          sprite(x + seed % 9, y + 5, [".f.", "gfg", ".g."], { f: "#d9c67f", g: "#60794b" });
        }
        if (seed % 11 === 0 && (x + 7 < left || x > right)) stone(x + 3, y + 6, !west);
      }
      rect(left - 3, y, right - left + 7, tile, "#586658");
      rect(left, y, right - left + 1, tile, "#70918a");
      rect(left + 2, y, right - left - 3, tile, "#416f79");
      rect(left + 7, y, right - left - 13, tile, "#487983");
      for (let i = 0; i < 3; i++) {
        rect(left + 5 + (row * 7 + i * 11) % (right - left - 11), y + 3 + i * 5, 4 + i * 2, 1, "#578790");
      }
    }
    tracks(94, 132, 115, 24, true);
    tracks(136, 108, 27, 32, true);
    tracks(113, 162, 74, 66, true);
    tracks(251, 132, 221, 24, false);
    tracks(311, 100, 25, 36, false);
    tracks(368, 92, 83, 25, false);
    tracks(412, 109, 13, 30, false);
    tracks(280, 153, 14, 113, false);
    tracks(457, 149, 12, 111, false);
    for (const y of [187, 222, 257]) tracks(288, y, 174, 8, false);
    for (const [x, y, size] of trees) pine(x, y, size, cleared);
    for (const [x, y, size] of grove) broadleaf(x, y, size);
    for (const x of [25, 34, 44, 59, 70, 83, 97]) {
      sprite(x, 235 + x % 9, [".gl.", "gglg", ".gg."], { g: "#45654e", l: "#a99868" });
    }
    plaque(70, 13, "Forêt Microsoft", "#384942");
    plaque(384, 11, "Village Samba", "#546645");
  }

  function bridge() {
    rect(190, 134, 83, 25, "#3b453d");
    rect(192, 133, 80, 24, "#655143");
    for (let x = 193; x < 272; x += 4) {
      rect(x, 135, 3, 20, x % 3 === 0 ? "#a77850" : "#b98c5d");
      rect(x, 137 + x % 6, 1, 7, "#ca9b6b");
      rect(x + 1, 152 - x % 5, 2, 1, "#7f5a46");
    }
    for (const y of [131, 156]) {
      rect(190, y, 84, 3, "#483a33");
      rect(193, y, 78, 1, "#d4a778");
      for (const x of [191, 208, 228, 248, 271]) {
        rect(x, y - 3, 3, 7, "#594438");
        rect(x, y - 3, 3, 1, "#d8aa7d");
      }
    }
    for (const x of [188, 274]) {
      rect(x, 136, 2, 17, "#d4b989");
      rect(x, 152, 2, 2, "#7f6d54");
    }
  }

  function windowPane(x, y, w, h, lit, trim) {
    rect(x - 2, y + h, w + 4, 2, trim);
    rect(x - 1, y - 1, w + 2, h + 1, "#3a3b37");
    rect(x, y, w, h, lit ? "#f5ca7a" : "#333b3d");
    rect(x, y, w, 1, lit ? "#ffe0a2" : "#535c55");
    rect(x + Math.floor(w / 2), y, 1, h, trim);
    if (h > 6) rect(x, y + Math.floor(h / 2), w, 1, trim);
  }

  function dc01(off, cleared) {
    if (cleared) {
      tracks(126, 109, 48, 16, true);
      for (const [x, y] of [[122, 105], [138, 108], [161, 99], [170, 112]]) stone(x, y);
      for (const [x, y] of [[131, 98], [147, 87], [161, 111]]) pine(x, y, 16, true);
      return;
    }
    rect(119, 107, 69, 13, "#253932");
    rect(121, 67, 60, 45, "#474e49");
    rect(122, 71, 48, 42, "#92908a");
    rect(170, 70, 10, 42, "#6d716c");
    rect(124, 75, 43, 3, "#a9a495");
    rect(119, 65, 64, 7, "#3c4846");
    rect(124, 59, 55, 7, "#5c6963");
    rect(124, 59, 55, 1, "#87928a");
    rect(128, 62, 45, 2, "#465652");
    rect(166, 51, 10, 10, "#525b54");
    rect(165, 51, 12, 2, "#a29e8e");
    rect(170, 43, 1, 8, "#b2b29f");
    rect(166, 45, 8, 1, "#8c9389");
    for (const x of [129, 143, 157]) windowPane(x, 83, 7, 10, !off, "#655e53");
    rect(142, 100, 12, 14, "#343b3c");
    rect(143, 101, 10, 10, off ? "#282d30" : "#515950");
    rect(137, 114, 22, 3, "#7a786b");
    rect(130, 102, 2, 2, off ? "#403940" : "#ba8870");
    plaque(151, 72, "DC01", "#444b46");
  }

  function roof(x, y, w, rise, colors) {
    const [outline, base, light, shade] = colors;
    const half = Math.floor(w / 2);
    for (let row = 0; row <= rise; row++) {
      const edge = Math.floor((rise - row) * (half - 2) / rise);
      rect(x + edge, y + row, w - edge * 2, 1, base);
      rect(x + edge, y + row, 2, 1, outline);
      rect(x + edge + 2, y + row, 2, 1, light);
      rect(x + half + row % 4, y + row, Math.max(0, half - edge - row % 4), 1, shade);
      rect(x + w - edge - 2, y + row, 2, 1, outline);
      if (row % 4 === 3 && edge < half - 7) {
        for (let shingle = x + edge + 5 + row % 3; shingle < x + w - edge - 5; shingle += 7) {
          rect(shingle, y + row, 3, 1, light);
        }
      }
    }
    rect(x - 1, y + rise, w + 2, 2, outline);
    rect(x + 2, y + rise, w - 4, 1, shade);
  }

  function hall() {
    rect(300, 103, 61, 9, "#65794e");
    rect(299, 74, 55, 34, "#4b5143");
    rect(301, 76, 43, 30, "#dfc495");
    rect(344, 76, 8, 30, "#ac9b74");
    rect(303, 79, 38, 2, "#ead4a6");
    rect(303, 94, 39, 2, "#c7a77b");
    roof(295, 46, 63, 26, ["#4c4541", "#ad654e", "#c88262", "#875346"]);
    rect(333, 49, 6, 11, "#8d6b5b");
    rect(332, 48, 8, 2, "#d3a386");
    windowPane(306, 86, 8, 8, true, "#8e775d");
    windowPane(332, 86, 7, 8, true, "#8e775d");
    rect(318, 91, 11, 16, "#4c483d");
    rect(320, 93, 7, 13, "#83634c");
    rect(325, 99, 1, 2, "#e4c28a");
    rect(316, 108, 15, 2, "#9f946f");
    plaque(326, 75, "dc02 · Samba", "#624838");
  }

  function warehouse(ready) {
    rect(394, 96, 65, 10, "#6e7c50");
    if (ready) {
      rect(396, 62, 58, 37, "#5a5340");
      rect(398, 65, 47, 33, "#bd9662");
      rect(445, 64, 7, 34, "#876c4d");
      for (let y = 71; y < 97; y += 4) rect(398, y, 47, 1, "#a17b54");
      roof(391, 42, 67, 24, ["#434f43", "#6b7851", "#92a16b", "#586847"]);
      rect(416, 79, 20, 20, "#584937");
      rect(420, 82, 12, 17, "#7d5e43");
      rect(425, 82, 1, 17, "#563e32");
      windowPane(402, 82, 6, 7, true, "#775c44");
      windowPane(439, 82, 4, 7, true, "#775c44");
    } else {
      tracks(396, 83, 58, 17, false);
      for (const y of [83, 93]) rect(395, y, 60, 3, "#87826c");
      for (const x of [397, 423, 449]) {
        rect(x, 59, 3, 42, "#6d4e38");
        rect(x, 59, 1, 41, "#ba935e");
      }
      for (const y of [62, 80]) {
        rect(395, y, 59, 3, "#694f39");
        rect(395, y, 59, 1, "#dfb47a");
        line(399, y + 2, 423, y + 16, "#87603f");
        line(450, y + 2, 426, y + 16, "#87603f");
      }
      for (const y of [87, 90, 93, 96]) rect(446, y, 7, 1, "#ce9e65");
      rect(447, 85, 1, 14, "#71553e");
      rect(452, 85, 1, 14, "#71553e");
    }
    plaque(423, 66, "fichiers", "#594b39");
  }

  function hut(ready) {
    if (!ready) {
      tracks(413, 145, 41, 9, false);
      for (const x of [414, 451]) {
        rect(x, 136, 2, 14, "#775f47");
        rect(x, 136, 3, 1, cream);
      }
      line(415, 139, 452, 139, "#e3c586");
      return;
    }
    rect(412, 142, 44, 13, "#667a50");
    rect(413, 130, 39, 20, "#514e3d");
    rect(414, 132, 32, 17, "#cbad7b");
    rect(446, 131, 5, 18, "#937b5c");
    roof(410, 112, 45, 17, ["#404b49", "#61868a", "#81a3a0", "#507475"]);
    rect(418, 137, 8, 12, "#55493c");
    windowPane(436, 136, 7, 6, true, "#785e47");
    plaque(433, 121, "poste-test", "#43585a");
  }

  function fence(x, y, count) {
    rect(x, y, count * 7, 2, "#9f8b5a");
    rect(x, y + 4, count * 7, 1, "#a69464");
    for (let i = 0; i <= count; i++) {
      rect(x + 7 * i, y - 2, 2, 9, "#665a44");
      rect(x + 7 * i, y - 2, 2, 1, "#d3b77f");
    }
  }

  function map(options) {
    ground(options.cleared);
    bridge();
    dc01(options.off, options.cleared);
    hall();
    warehouse(options.warehouse);
    hut(options.hut);
    fence(270, 130, 3);
    fence(276, 158, 4);
    fence(466, 122, 2);
    fence(465, 228, 2);
    rect(56, 56, 38, 9, "#263734");
    rect(60, 48, 32, 13, "#423a31");
    rect(58, 46, 36, 12, "#876447");
    rect(59, 47, 35, 1, "#b69363");
    rect(67, 48, 19, 8, "#d7cba3");
    line(70, 53, 77, 50, "#6d8f88");
    line(77, 50, 84, 53, "#6d8f88");
    rect(73, 52, 4, 2, "#ae8766");
    rect(80, 50, 3, 2, "#ad886a");
  }

  function land(options) {
    const key = [options.cleared, options.off, options.warehouse, options.hut].join();
    if (!still.has(key)) {
      const foreground = ctx;
      const background = document.createElement("canvas");
      background.width = canvas.width;
      background.height = canvas.height;
      ctx = background.getContext("2d");
      map(options);
      still.set(key, background);
      ctx = foreground;
    }
    ctx.drawImage(still.get(key), 0, 0);
    for (let row = 0; row < 17; row++) {
      if (row === 8 || row === 9) continue;
      const [left] = riverBanks[row];
      const t = Math.floor(options.time / 240 + row * 2) % 16;
      rect(left + 13 + row % 7, row * tile + t, 3 + row % 7, 1, "#66939a");
      if (row % 2 === 0) rect(left + 27, row * tile + (t + 8) % 16, 5, 1, "#5f8d96");
    }
  }

  function home(x, y, coat, lit) {
    rect(x - 12, y - 3, 25, 5, "#708252");
    rect(x - 11, y - 15, 22, 15, "#554a3b");
    rect(x - 10, y - 14, 17, 13, "#d8bc8c");
    rect(x + 7, y - 14, 3, 13, "#a88a65");
    roof(x - 13, y - 25, 25, 10, ["#4d4942", coat, "#c0ad89", "#665e52"]);
    rect(x + 4, y - 24, 3, 5, "#725a48");
    rect(x + 3, y - 24, 5, 1, "#a88664");
    rect(x - 1, y - 10, 5, 10, "#66513e");
    rect(x, y - 9, 3, 8, "#8e6e51");
    rect(x + 2, y - 5, 1, 1, "#dbbc81");
    windowPane(x - 8, y - 10, 4, 5, lit > 0, "#897453");
    if (lit === 2) rect(x - 8, y - 10, 1, 3, "#fff0b8");
  }

  function crate(x, y, type, small = false) {
    if (small) {
      sprite(x - 2, y - 4, ["oooooo", "ottmso", "otmgso", "otmmso", "oooooo"],
        { o: "#40342d", t: "#d8aa70", m: "#b28a5d", g: boxTags[type], s: "#876046" });
      return;
    }
    sprite(x - 4, y - 7, [
      ".oooooo..", "ottllttto", "ocmmmmcso", "ocmggmcso", "ocmmmmcso", "ocmmmmcso", "ottttttso", "oooooooo."
    ], { o: "#40342d", t: "#b28a5d", l: "#e7b77a", c: "#96694a", m: "#bd905e", s: "#75523b", g: boxTags[type] });
  }

  function splash(x, y, progress, time) {
    const radius = Math.max(2, Math.round(7 * progress));
    const wave = Math.floor(time / 180) % 2;
    rect(x - radius, y - 2, radius * 2, 5, "#385d66");
    rect(x - radius - wave, y, 3, 1, "#a1bdac");
    rect(x + radius - 2 + wave, y, 3, 1, "#a1bdac");
    rect(x - radius + 1, y + 3, radius * 2 - 2, 1, "#80a5a1");
  }

  function person({ item, x, y, walking, working, cargo }, time) {
    const { coat, shade, skin, hair, id } = item;
    const phase = time ? time + x * 7 + y * 11 : 0;
    const stride = walking ? Math.floor(phase / 95) % 4 : 0;
    const action = working ? Math.floor(phase / 210) % 4 : 0;
    const blink = phase % 3800 > 3650;
    const bob = stride % 2;
    const head = y - 19 + bob;
    const tone = { o: ink, s: skin, h: hair, c: coat, d: shade, l: cream };
    rect(x - 6, y, 13, 2, "#4b5041");
    rect(x - 4, y - 4 + [0, 1, 1, 0][stride], 3, 4, ink);
    rect(x + 1, y - 4 + [1, 0, 0, 1][stride], 3, 4, ink);
    rect(x - 3, y - 4, 2, 2, shade);
    rect(x + 1, y - 4, 2, 2, shade);
    sprite(x - 6, y - 12 + bob, [
      "....oooo....", "...occcdo...", "..occlccdo..", ".occcccccdo.", ".occccccddo.",
      "..odccccdo..", "..oddddddo..", "...oooooo..."
    ], tone);
    sprite(x - 5, head, [
      "..ohhhho..", ".ohhhhhho.", "ohhhhshhho", "ohssssshho",
      "ohsssssso.", ".ossssssso", "..osssso..", "...oooo..."
    ], tone);
    if (!blink) {
      rect(x - 2, head + 4, 1, 1, ink);
      rect(x + 2, head + 4, 1, 1, ink);
    }
    if (item.style === 1) rect(x - 3, head + 3, 7, 1, "#624a42");
    if (item.style === 2) rect(x + 4, head + 5, 2, 2, hair);
    if (item.style === 3) rect(x - 4, head + 2, 8, 1, coat);
    rect(x - 6, y - 9 + (stride === 2), 2, 2, skin);
    rect(x + 4, y - 9 + (stride === 0), 2, 2, skin);

    switch (id) {
      case "inventaire":
        rect(x + 4, y - 11 - bob - (action % 2), 5, 6, "#514338");
        rect(x + 5, y - 10 - bob - (action % 2), 3, 4, "#e7d5a5");
        rect(x + 6, y - 9 - bob - (action % 2), 2, 1, "#8b7557");
        break;
      case "architecte":
        rect(x - 4, head + 3, 8, 1, "#5b4b55");
        line(x + 3, y - 10, x + 6 + (working ? action : Math.floor(phase / 600) % 2), y - 13, cream);
        break;
      case "retour-arriere": {
        const up = working ? [1, 4, 5, 2][action] : 0;
        rect(x + 2, y - 12 - up, 9, 6, "#33373a");
        rect(x + 3, y - 11 - up, 7, 1, "#aba19a");
        rect(x + 7, y - 10 - up, 3, 3, "#6f9ca4");
        if (working && time && action === 2) {
          sprite(x + 10, y - 21, ["..f..", "..f..", "fffff", "..f..", "..f.."], { f: "#f4e6ab" });
        }
        break;
      }
      case "construction": {
        rect(x - 4, head - 1, 7, 4, "#d6aa59");
        rect(x - 5, head + 2, 11, 1, "#efc971");
        const swing = [0, 3, 6, 3][action];
        line(x + 4, y - 8, x + 6, y - 13 - swing, "#634633");
        rect(x + 4, y - 14 - swing, 6, 3, "#777c75");
        if (working && action === 0) rect(x + 10, y - 10, 2, 1, "#f1cf82");
        break;
      }
      case "migrateur":
        line(x - 3, y - 2, x + 3, y - 11, "#ceaa79");
        if (working && !walking && !cargo) {
          rect(x - 7, y - 13 + action % 2, 3, 6, "#5e7d86");
          rect(x - 7, y - 13 + action % 2, 3, 1, "#b0c9bd");
        }
        break;
      case "securite":
        sprite(x + 3, y - 11 + (action % 2), [
          ".ooo.", "occco", "oclco", "occco", ".oco.", "..o.."
        ], { o: "#544438", c: "#be9865", l: "#e3c784" });
        break;
      case "testeur":
        rect(x + 5, y - 8 - (action % 3), 5, 1, "#f0d283");
        rect(x + 5, y - 9 - (action % 3), 2, 3, "#c9a557");
        rect(x + 9, y - 8 - (action % 3), 1, 2, "#f0d283");
        break;
      case "redacteur":
        rect(x - 8, y - 8, 19, 5, "#6e4b40");
        rect(x - 7, y - 10, 8, 5, "#f0d9a7");
        rect(x + 2, y - 10, 8, 5, "#e0c397");
        rect(x - 5, y - 8, 4, 1, "#b59874");
        line(x + 4 + action, y - 8, x + 7 + action, y - 14, cream);
        break;
    }
  }

  return { land, home, crate, splash, person, bubble };
};
