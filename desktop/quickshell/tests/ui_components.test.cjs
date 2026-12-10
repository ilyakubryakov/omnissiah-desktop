'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function loadQmlJs(relPath) {
    const src = fs.readFileSync(path.join(__dirname, relPath), 'utf8').replace(/^\.pragma library\s*/, '');
    const ctx = vm.createContext({ Math, Number, String, Date, JSON, Object, Array, isNaN });
    vm.runInContext(src, ctx);
    return ctx;
}

{
    const g = loadQmlJs('../bar/GlyphMetrics.js');

    const fit = g.fitGlyph({ x: -120, y: -1400, width: 1600, height: 1400 }, 100, 20, 20, 16, 15);
    assert.equal(fit.hasInk, true);
    assert.equal(fit.scale, 1);
    const cx = fit.x + (-1.2 + 8) * fit.scale;
    const cy = fit.y + (15 - 14 + 7) * fit.scale;
    assert.ok(Math.abs(cx - 10) < 1e-6);
    assert.ok(Math.abs(cy - 10) < 1e-6);

    const small = g.fitGlyph({ x: 100, y: -1100, width: 1200, height: 1200 }, 100, 20, 20, 16, 15);
    assert.ok(Math.abs(small.paintedWidth - 16) < 1e-6);
    assert.ok(Math.abs(small.paintedHeight - 16) < 1e-6);
    const scx = small.x + (1 + 6) * small.scale;
    const scy = small.y + (15 - 11 + 6) * small.scale;
    assert.ok(Math.abs(scx - 10) < 1e-6);
    assert.ok(Math.abs(scy - 10) < 1e-6);

    const clamped = g.fitGlyph({ x: 0, y: -1800, width: 2400, height: 2000 }, 100, 14, 14, 16, 18);
    assert.ok(Math.abs(clamped.paintedWidth - 14) < 1e-6);
    assert.ok(clamped.paintedHeight <= 14 + 1e-6);

    const raw = g.fitGlyph({ x: 200, y: -1200, width: 1000, height: 1000 }, 100, 24, 24, 0, 16);
    assert.equal(raw.scale, 1);
    assert.ok(Math.abs(raw.x + 2 + 5 - 12) < 1e-6);
    assert.ok(Math.abs(raw.y + 16 - 12 + 5 - 12) < 1e-6);

    const empty = g.fitGlyph({ x: 0, y: 0, width: 0, height: 0 }, 100, 20, 20, 16, 15);
    assert.equal(empty.hasInk, false);
    assert.equal(empty.scale, 1);
    console.log('GlyphMetrics: 100x ink normalisation and X/Y centring passed');
}

{
    const osd = loadQmlJs('../bar/OsdLogic.js');

    assert.equal(osd.glyphFor('Output', 0.8, false), osd.GLYPH_VOLUME_HIGH);
    assert.equal(osd.glyphFor('Output', 0.5, false), osd.GLYPH_VOLUME_MED);
    assert.equal(osd.glyphFor('Output', 0.15, false), osd.GLYPH_VOLUME_LOW);
    assert.equal(osd.glyphFor('Output', 0, false), osd.GLYPH_VOLUME_OFF);
    assert.equal(osd.glyphFor('Output', 0.7, true), osd.GLYPH_VOLUME_OFF);

    assert.equal(osd.glyphFor('Microphone', 0.5, false), osd.GLYPH_MIC_ON);
    assert.equal(osd.glyphFor('Microphone', 0.5, true), osd.GLYPH_MIC_OFF);

    assert.equal(osd.glyphFor('Brightness', 0.1, false), osd.GLYPH_BRIGHTNESS_LOW);
    assert.equal(osd.glyphFor('Brightness', 0.5, false), osd.GLYPH_BRIGHTNESS_MED);
    assert.equal(osd.glyphFor('Brightness', 0.9, false), osd.GLYPH_BRIGHTNESS_HIGH);

    assert.equal(osd.formatValue(0.654, false), '65%');
    assert.equal(osd.formatValue(1.0, false), '100%');
    assert.equal(osd.formatValue(1.5, false), '150%', 'external mixer over-100% displays actual percentage');
    assert.equal(osd.formatValue(12.0, false), '1200%');
    assert.equal(osd.formatValue(-0.2, false), '0%');
    assert.equal(osd.formatValue(0.5, true), 'Off');
    assert.equal(osd.progressRatio(0.5, true), 0);
    assert.equal(osd.progressRatio(1.5, false), 1, 'progress bar still clamps to 100% fill');
    assert.equal(osd.progressRatio(-0.2, false), 0);
    const allGlyphs = Array.from(osd.ALL_GLYPHS);
    assert.equal(allGlyphs.length, 9);
    for (const kind of ['Output', 'Microphone', 'Brightness']) {
        for (const lvl of [0, 0.1, 0.5, 0.9, 1.5]) {
            for (const muted of [false, true]) {
                assert.ok(allGlyphs.includes(osd.glyphFor(kind, lvl, muted)), `${kind}:${lvl}:${muted}`);
            }
        }
    }
    console.log('OsdLogic: volume/microphone/brightness glyphs, formatting and clamping passed');
}

{
    const clip = loadQmlJs('../bar/ClipboardLogic.js');

    assert.equal(clip.colorOf('#336699'), '#336699');
    assert.equal(clip.colorOf('112233ff'), '#ff112233');
    assert.equal(clip.colorOf('rgba(10, 20, 30, 0.5)'), 'rgba(10, 20, 30, 0.5)');
    assert.equal(clip.colorOf('hello'), '');

    assert.equal(clip.isJson('{"a": 1}'), true);
    assert.equal(clip.isJson('[1, 2, 3]'), true);
    assert.equal(clip.isJson('{not json'), false);
    assert.equal(clip.isJson('{' + 'x'.repeat(8192)), true, 'truncated long preview still offers Format JSON');

    assert.equal(clip.isBase64('SGVsbG8gd29ybGQhMTIz'), true);
    assert.equal(clip.isBase64('12345678901234567890'), false, 'plain numbers are not base64');
    assert.equal(clip.isBase64('short'), false);

    assert.match(clip.timestampOf('1700000000'), /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/);
    assert.match(clip.timestampOf('1700000000000'), /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/);
    assert.equal(clip.timestampOf('12345'), '');

    assert.equal(clip.previewLine('  line one\n\tline two  ', false), 'line one line two');
    assert.equal(clip.previewLine('', true), 'Screenshot');

    assert.equal(clip.foldedListHeight(0, 46, 4, 500), 0);
    assert.equal(clip.foldedListHeight(4, 46, 4, 500), 4 * 46 + 3 * 4, 'fits without clipping');
    const folded = clip.foldedListHeight(20, 46, 4, 500);
    assert.equal(folded, 9 * 50 + 25, '9 full rows + 55% peek of the 10th row');
    assert.ok(folded <= 500);
    const exactBoundary = clip.foldedListHeight(10, 46, 4, 246);
    assert.equal(exactBoundary, 4 * 50 + 25);
    assert.ok(exactBoundary < 246);
    console.log('ClipboardLogic: content detection and half-row fold peek passed');
}
