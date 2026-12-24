// Rebuild the checked-in assets with Node and rsvg-convert. No runtime fonts.
// node relay.mjs emblem | rsvg-convert > plymouth-emblem.png
// node relay.mjs 3840 | rsvg-convert > grub-background.png
import { readFileSync } from 'node:fs';

const colors = Object.fromEntries([...readFileSync(new URL('brand-colors.toml', import.meta.url), 'utf8')
    .matchAll(/^(\w+)\s*=\s*"(#[\da-fA-F]{6})"/gm)].map(([, key, value]) => [key, value]));
const { dark_background: graphite, bright_foreground: ivory, accent: ember, foreground: stone } = colors;
if (![graphite, ivory, ember, stone].every(Boolean)) throw Error("Incomplete Relay palette");

// Each cell is 10 by 17 units. Only Plymouth animates these 24 columns.
const logo = [
    "      #############     ",
    "    /###############\\   ",
    "  /#####++++++++#####\\  ",
    " /####/          \\##### ",
    "#####      ///     #####",
    "####+     ///      +####",
    "####+    ///   /\\  +####",
    "####+   ///   //\\\\ +####",
    "####+  ///   //  \\ #####",
    "#####             /####/",
    " \\####\\         /#####/ ",
    "  \\#####++++++######/   ",
    "   \\##############/     ",
    "     ############       ",
];

const glyphs = {
    '#': '01010/01010/11111/01010/11111/01010/01010',
    '+': '00000/00100/00100/11111/00100/00100/00000',
    '/': '00011/00011/00110/00110/01100/11000/11000',
    '\\': '11000/11000/01100/01100/00110/00011/00011',
};

const width = process.argv[2] === 'emblem' ? 720 : Number(process.argv[2]);
if (![720, 3840, 5120].includes(width)) throw Error('Expected emblem, 3840 or 5120');
const height = width === 720 ? 720 : 2160;
console.log(`<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${width}" height="${height}"><defs>`);
for (const [char, bitmap] of Object.entries(glyphs)) {
    let path = '';
    bitmap.split('/').forEach((row, y) => [...row].forEach((bit, x) => {
        if (bit === '1') path += `M${x * 1.6 + 1} ${y * 2 + 2}h1.6v2h-1.6Z`;
    }));
    console.log(`<path id="g${char.charCodeAt(0)}" d="${path}"/>`);
}
console.log('</defs>');
function print(char, x, y, color) {
    if (!glyphs[char]) throw Error('Unknown glyph ' + char);
    console.log(`<use xlink:href="#g${char.charCodeAt(0)}" x="${x}" y="${y}" fill="${color}"/>`);
}

if (width !== 720) {
    console.log(`<rect width="100%" height="100%" fill="${graphite}"/>`);
    // The menu occupies the left 62%. Leave an uninterrupted margin on all sides.
    const center = Math.round(width * .78);
    console.log(`<g transform="translate(${center - 450} 630) scale(3.75)">`);
} else {
    console.log('<g transform="scale(3)">');
}
logo.forEach((row, y) => {
    if (row.length !== 24) throw Error(`Row ${y} has ${row.length} columns`);
    [...row].forEach((char, x) => {
        if (char === ' ') return;
        const core = y >= 4 && y <= 8 && x >= 7 && x <= 17;
        print(char, x * 10, y * 17 + 1, core ? ember : char === '+' ? stone : ivory);
    });
});
console.log('</g></svg>');
