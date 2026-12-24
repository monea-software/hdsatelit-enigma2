"""Build emoji-color.font: the colour layers (COLRv0 + CPAL) of Twemoji for the
emoji of emoji.font (HDS Emoji, Noto Emoji monochrome).

The colour font has the SAME glyph order as emoji.font for its first glyphs and
the same cmap, so enigma2 lays out the text with emoji.font and only swaps the
face when it draws an emoji on a 32 bit surface. The base glyphs are empty (no
outline from Noto: the two fonts stay separate, OFL and CC-BY 4.0); the layers
come from Twemoji Mozilla, scaled with one transform from the Twemoji em square
into the box of the Noto glyphs, so the colour emoji lands where the monochrome
one is drawn.

Usage: py -3.12 fa_emoji_color.py MONO.font Twemoji.Mozilla.ttf OUT.font [OUT.json]
"""
import hashlib
import json
import sys
from pathlib import Path

from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

TWEMOJI_URL = "https://github.com/mozilla/twemoji-colr/releases/download/v0.7.0/Twemoji.Mozilla.ttf"
UPM = 512
# Noto box of a full emoji (advance 2600 of 2048: x 260..2340, y -340..1740),
# in units of 512; Twemoji draws in the square x 0..512, y -64..448.
SCALE = 2080.0 / 2048.0          # 520 / 512
DX = 260.0 / 4.0                 # 65
# y' = SCALE * (y + 64) - 85
DY = SCALE * 64.0 - 85.0       # -20
ADVANCE = 2600 // 4              # 650, the Noto advance in units of 512
TIMESTAMP = 3880000000           # fixed head dates: the same input gives the same file


def main():
    mono_path, tw_path, out_path = (Path(a) for a in sys.argv[1:4])
    report_path = Path(sys.argv[4]) if len(sys.argv) > 4 else None
    mono = TTFont(mono_path, recalcTimestamp=False)
    tw = TTFont(tw_path, recalcTimestamp=False)
    order = mono.getGlyphOrder()
    mcmap = mono.getBestCmap()
    tcmap = tw.getBestCmap()
    layers_by_base = tw['COLR'].ColorLayers
    palette = tw['CPAL'].palettes[0]
    tgs = tw.getGlyphSet()

    colr = {}
    used_colors = {}
    layer_names = {}
    glyphs = {}
    without_colour = []
    for code in sorted(mcmap):
        base = mcmap[code]
        twbase = tcmap.get(code)
        if code in (0x200D, 0xFE0F):
            continue
        if not twbase or twbase not in layers_by_base:
            without_colour.append(f"{code:04X}")
            continue
        out_layers = []
        for layer in layers_by_base[twbase]:
            if layer.name not in layer_names:
                rec = DecomposingRecordingPen(tgs)
                tgs[layer.name].draw(rec)
                pen = TTGlyphPen(None)
                rec.replay(TransformPen(pen, (SCALE, 0, 0, SCALE, DX, DY)))
                new = f"c{len(layer_names) + 1:04d}"
                layer_names[layer.name] = new
                glyphs[new] = pen.glyph()
            cid = layer.colorID
            if cid != 0xFFFF:
                if cid not in used_colors:
                    used_colors[cid] = len(used_colors)
                cid = used_colors[cid]
            out_layers.append((layer_names[layer.name], cid))
        colr[base] = out_layers

    glyph_order = list(order) + sorted(glyphs)
    for name in order:
        glyphs[name] = TTGlyphPen(None).glyph()
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(dict(mcmap))
    fb.setupGlyf(glyphs)
    glyf = fb.font["glyf"]
    metrics = {}
    for name in glyph_order:
        g = glyf[name]
        g.recalcBounds(glyf)
        lsb = g.xMin if g.numberOfContours else 0
        # base glyphs: the advance of emoji.font (2048 units) in 512 units; layers: the emoji advance
        adv = round(mono["hmtx"][name][0] * UPM / mono["head"].unitsPerEm) if name in mono["hmtx"].metrics else ADVANCE
        metrics[name] = (adv, lsb)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=475, descent=-125)
    fb.setupOS2(sTypoAscender=475, sTypoDescender=-125, sTypoLineGap=0,
                usWinAscent=475, usWinDescent=125, fsType=0, achVendID="HDS ")
    fb.setupNameTable({
        "copyright": "Twemoji graphics Copyright 2019 Twitter, Inc and other contributors, CC-BY 4.0. "
                     "Twemoji Mozilla Copyright Mozilla Foundation. Adapted by moneasoftware.com & hdsatelit.com.",
        "familyName": "HDS Emoji Color",
        "styleName": "Regular",
        "uniqueFontIdentifier": "HDS Emoji Color Regular 1.0",
        "fullName": "HDS Emoji Color Regular",
        "version": "Version 1.000; Twemoji 14.0 (Twemoji Mozilla 0.7.0), subset and scaled for HDS Emoji",
        "psName": "HdsEmojiColor-Regular",
        "licenseDescription": "Creative Commons Attribution 4.0 International (CC-BY 4.0)",
        "licenseInfoURL": "https://creativecommons.org/licenses/by/4.0/",
    })
    fb.setupPost(keepGlyphNames=False)
    fb.setupHead(unitsPerEm=UPM, created=TIMESTAMP, modified=TIMESTAMP, fontRevision=1.0)
    colours = [None] * len(used_colors)
    for src, dst in used_colors.items():
        c = palette[src]
        colours[dst] = (c.red / 255.0, c.green / 255.0, c.blue / 255.0, c.alpha / 255.0)
    fb.font["CPAL"] = buildCPAL([colours])
    fb.font["COLR"] = buildCOLR(colr, version=0)
    fb.save(out_path)

    # The checks enigma2 relies on: same glyph number for every code of emoji.font.
    out = TTFont(out_path)
    assert out.getGlyphOrder()[:len(order)] == order
    ocmap = out.getBestCmap()
    assert ocmap == mcmap
    ids_mono = {c: mono.getGlyphID(g) for c, g in mcmap.items()}
    ids_out = {c: out.getGlyphID(g) for c, g in ocmap.items()}
    assert ids_mono == ids_out
    assert out['COLR'].version == 0
    data = out_path.read_bytes()
    report = {
        "twemoji_source": TWEMOJI_URL,
        "twemoji_sha256": hashlib.sha256(tw_path.read_bytes()).hexdigest(),
        "mono_sha256": hashlib.sha256(mono_path.read_bytes()).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "units_per_em": UPM,
        "transform": {"scale": SCALE, "dx": DX, "dy": DY},
        "emoji_colour": len(colr),
        "emoji_without_colour": without_colour,
        "layer_glyphs": len(layer_names),
        "layers": sum(len(v) for v in colr.values()),
        "palette_entries": len(colours),
        "glyphs": len(glyph_order),
        "tables": sorted(out.keys()),
    }
    if report_path:
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "tables"}))


if __name__ == "__main__":
    main()
