// Rebuild the checked-in assets with Node and rsvg-convert. No runtime fonts.
// node relay.mjs emblem | rsvg-convert > plymouth-emblem.png
// node relay.mjs 3840 | rsvg-convert > grub-background.png
import { readFileSync } from 'node:fs';

const colors = Object.fromEntries([...readFileSync(new URL('brand-colors.toml', import.meta.url), 'utf8')
    .matchAll(/^(\w+)\s*=\s*"(#[\da-fA-F]{6})"/gm)].map(([, key, value]) => [key, value]));
const { dark_background: graphite, bright_foreground: ivory, accent: ember, foreground: stone } = colors;
if (![graphite, ivory, ember, stone].every(Boolean)) throw Error("Incomplete Relay palette");

// One 10 x 18 cell per character. Each column falls as a unit at startup.
const logo = [
    '         #####################      ',
    '       /#######################\\    ',
    '     /#######+++++++++++++######\\   ',
    '   /#######/              \\######\\  ',
    ' /#######/                 \\######\\ ',
    '/######/                    +#######',
    '#######          /////      +#######',
    '######+         /////       +#######',
    '######+        /////  /\\    +#######',
    '######+       /////  //\\\\   +#######',
    '######+      /////  ///\\\\   +#######',
    '######+     /////  ///  \\\\  +#######',
    '######+    /////  ///    \\  #######/',
    '######+                    /######/ ',
    '######+                  /#######/  ',
    '\\######\\               /########/   ',
    ' \\######++++++++++++++########/     ',
    '  \\#########################/       ',
    '    #######################         ',
    '      ###################           ',
];

const glyphs = {
    '#': '01010/01010/11111/01010/11111/01010/01010',
    '+': '00000/00100/00100/11111/00100/00100/00000',
    '/': '00011/00011/00110/00110/01100/11000/11000',
    '\\': '11000/11000/01100/01100/00110/00011/00011',
    '0': '01110/10001/10011/10101/11001/10001/01110',
    '1': '00100/01100/00100/00100/00100/00100/01110',
    ':': '00000/00100/00100/00000/00100/00100/00000',
    '.': '00000/00000/00000/00000/00000/00100/00100',
};

const width = process.argv[2] === 'emblem' ? 720 : Number(process.argv[2]);
if (![720, 3840, 5120].includes(width)) throw Error('Expected emblem, 3840 or 5120');
const height = width === 720 ? 720 : 2160;
console.log(`<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${width}" height="${height}"><defs>`);
for (const [char, bitmap] of Object.entries(glyphs)) {
    let path = '';
    bitmap.split('/').forEach((row, y) => [...row].forEach((bit, x) => {
        if (bit === '1') path += `M${x * 1.65 + .875} ${y * 2 + 2}h1.65v2h-1.65Z`;
    }));
    console.log(`<path id="g${char.charCodeAt(0)}" d="${path}"/>`);
}
console.log('</defs>');
function print(char, x, y, color, opacity = 1) {
    if (!glyphs[char]) throw Error('Unknown glyph ' + char);
    console.log(`<use xlink:href="#g${char.charCodeAt(0)}" x="${x}" y="${y}" fill="${color}" opacity="${opacity}"/>`);
}

if (width !== 720) {
    console.log(`<rect width="100%" height="100%" fill="${graphite}"/>`);
    // Keep streams clear of the menu and the footer, when fitted to the screen width.
    const center = Math.round(width * .76);
    for (let col = -23; col <= 23; ++col) {
        const length = 3 + ((col + 29) * (col + 23) * 7 % 17) + Math.max(0, Math.abs(col) - 15) * 3;
        const x = center + col * 30;
        const ink = col % 3 === 0 ? stone : ember;
        for (let row = 0; row < length; ++row) {
            const char = '01:/+..1'[(row * 5 + col * col + length + col + 24) % 8];
            const opacity = (col % 4 === 0 ? .90 : .50) * Math.pow((row + 1) / length, 2);
            console.log(`<g transform="translate(${x} ${row * 30}) scale(1.6)">`);
            print(char, 0, 0, ink, opacity);
            console.log('</g>');
        }
    }
    console.log(`<g transform="translate(${center - 450} 630) scale(2.5)">`);
} else {
    console.log('<g transform="scale(2)">');
}
logo.forEach((row, y) => {
    if (row.length !== 36) throw Error(`Row ${y} has ${row.length} columns`);
    [...row].forEach((char, x) => {
        if (char === ' ') return;
        const core = y >= 6 && y <= 12 && x >= 10 && x <= 25;
        print(char, x * 10, y * 18, core ? ember : char === '+' ? stone : ivory);
    });
});
console.log('</g></svg>');
