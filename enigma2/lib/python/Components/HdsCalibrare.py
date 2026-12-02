# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Own calibration geometry and descriptions, shared by native OSD and web previews."""
import math
import struct
import zlib


def N_(text):
	return text


PATTERNS = (
	("ebu", N_("EBU colour bars"), N_("75% RGB bars: white, yellow, cyan, green, magenta, red, blue. Adjust colour without losing the steps.")),
	("grey", N_("Grey steps"), N_("All 21 steps should be distinct, without a colour tint.")),
	("ramp", N_("Grey ramp and banding"), N_("A 256-level RGB ramp. Look for bands or a colour tint; the OSD is limited to 8 bits.")),
	("black", N_("Near black"), N_("RGB levels 0 to 32. Distinguish the dark steps without making black grey. This OSD test does not contain video levels below black.")),
	("white", N_("Near white"), N_("RGB levels 223 to 255. Keep the bright steps distinct. This OSD test does not contain video levels above white.")),
	("geometry", N_("Overscan and geometry"), N_("The outside border should be visible. The grid has square cells and the ring should be circular. Disable overscan on the display.")),
	("uniformity", N_("Uniformity"), N_("A uniform 50% grey field. Look for uneven brightness, tint or dirty patches.")),
	("colour", N_("Saturation and hue"), N_("Each primary and secondary colour has eleven saturation steps. Use a measurement instrument for accurate colour adjustment.")),
	("gamma", N_("Gamma comparison"), N_("Compare the solid grey centre with alternating black and white lines from a distance. This visual comparison assumes a 2.2 display gamma and no image scaling.")),
	("resolution", N_("Resolution and multiburst"), N_("Alternating lines at 1, 2, 3, 4, 6 and 8 OSD pixels. Look for blurred lines, ringing and false colours. Scaling changes this test.")),
	("checker", N_("Pixel checkerboard"), N_("One OSD pixel per square. Scaling or overscan can merge the squares; the OSD size can differ from the HDMI size.")),
	("pixels", N_("Dead pixels"), N_("Use UP/DOWN for black, white, red, green and blue full fields. Look closely for pixels which do not change.")),
)
COLOURS = (0, 0xffffff, 0xff0000, 0x00ff00, 0x0000ff)


def rgb(level):
	return level * 0x010101


def pattern(key, width, height, variant=0):
	"""Integer rectangles plus rings, at the exact OSD dimensions; no timed animation."""
	width, height = int(width), int(height)
	if not (64 <= width <= 4096 and 64 <= height <= 2160):
		raise ValueError("Invalid canvas size")
	if key not in dict((x[0], x) for x in PATTERNS):
		raise ValueError("Unknown calibration pattern")
	ops = [("rect", 0, 0, width, height, 0)]
	def rect(x, y, w, h, colour):
		if w > 0 and h > 0:
			ops.append(("rect", x, y, w, h, colour))
	def strips(values, y=0, h=None):
		for i, colour in enumerate(values):
			x, end = i * width // len(values), (i + 1) * width // len(values)
			rect(x, y, end-x, height if h is None else h, colour)
	if key == "ebu":
		strips([0xbfbfbf, 0xbfbf00, 0x00bfbf, 0x00bf00, 0xbf00bf, 0xbf0000, 0x0000bf])
	elif key in ("grey", "ramp", "black", "white"):
		values = {"grey": [round(i*255/20) for i in range(21)], "ramp": range(256),
			"black": range(0, 33, 2), "white": range(223, 256, 2)}[key]
		strips([rgb(v) for v in values])
	elif key in ("uniformity", "pixels"):
		rect(0, 0, width, height, rgb(128) if key == "uniformity" else COLOURS[int(variant) % len(COLOURS)])
	elif key == "geometry":
		step = max(16, min(width, height)//10)
		for x in range(0, width, step):rect(x, 0, 1, height, rgb(100))
		for y in range(0, height, step):rect(0, y, width, 1, rgb(100))
		for margin, colour in ((0, 0xffffff), (5, 0x00ff00), (10, 0xffff00)):
			mx, my = width*margin//100, height*margin//100
			rect(mx, my, width-2*mx, 2, colour);rect(mx, height-my-2, width-2*mx, 2, colour)
			rect(mx, my, 2, height-2*my, colour);rect(width-mx-2, my, 2, height-2*my, colour)
		ops.append(("ring", width/2, height/2, min(width, height)*0.35, 2, 0xffffff))
	elif key == "colour":
		for row, colour in enumerate((0xff0000, 0x00ff00, 0x0000ff, 0xffff00, 0x00ffff, 0xff00ff)):
			values=[]
			for i in range(11):
				channels=[round(128+(channel-128)*i/10) for channel in ((colour>>16)&255,(colour>>8)&255,colour&255)]
				values.append((channels[0]<<16)|(channels[1]<<8)|channels[2])
			y, end = row*height//6, (row+1)*height//6
			strips(values, y, end-y)
	elif key == "gamma":
		for y in range(height):rect(0, y, width, 1, 0xffffff if y%2 else 0)
		rect(width//3, height//3, width//3, height//3, rgb(round(255*math.pow(0.5, 1/2.2))))
	elif key == "resolution":
		for band, period in enumerate((1, 2, 3, 4, 6, 8)):
			left, right = band*width//6, (band+1)*width//6
			for x in range(left, right, 2*period):rect(x, 0, min(period, right-x), height, 0xffffff)
	elif key == "checker":
		# Bounded row runs keep the draw list small; preview alone uses an SVG pattern.
		return [("checker", width, height)]
	return ops


def svg(key, width, height, variant=0):
	ops = pattern(key, width, height, variant)
	parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" shape-rendering="crispEdges">' % (width, height)]
	if key == "checker":
		parts.append('<defs><pattern id="p" width="2" height="2" patternUnits="userSpaceOnUse"><rect width="2" height="2" fill="black"/><path d="M1 0h1v1H1zM0 1h1v1H0z" fill="white"/></pattern></defs><rect width="100%" height="100%" fill="url(#p)"/>')
	else:
		for op in ops:
			if op[0] == "rect":
				parts.append('<rect x="%s" y="%s" width="%s" height="%s" fill="#%06x"/>' % op[1:])
			else:
				parts.append('<circle cx="%s" cy="%s" r="%s" stroke-width="%s" stroke="#%06x" fill="none"/>' % op[1:])
	return ''.join(parts)+'</svg>'


def png(key, width, height, variant=0):
	"""Lossless RGB preview from the same primitives, without millions of canvas calls."""
	ops = pattern(key, width, height, variant)
	data = bytearray(width*height*3)
	for op in ops:
		if op[0] == "checker":
			rows = [bytes((255 if (x+y)%2 else 0) for x in range(width) for channel in range(3)) for y in range(2)]
			for y in range(height):data[y*width*3:(y+1)*width*3] = rows[y%2]
		elif op[0] == "rect":
			x, y, w, h, colour = op[1:]
			row = bytes(((colour>>16)&255, (colour>>8)&255, colour&255))*w
			for yy in range(y, y+h):
				i = (yy*width+x)*3;data[i:i+len(row)] = row
		else:
			cx, cy, radius, stroke, colour = op[1:]
			pixel = bytes(((colour>>16)&255, (colour>>8)&255, colour&255))
			for y in range(max(0, int(cy-radius-stroke)), min(height, int(cy+radius+stroke)+1)):
				outer = math.sqrt(max(0, (radius+stroke/2)**2-(y-cy)**2))
				inner = math.sqrt(max(0, (radius-stroke/2)**2-(y-cy)**2))
				for left, right in ((cx-outer, cx-inner), (cx+inner, cx+outer)):
					for x in range(max(0, math.ceil(left)), min(width, math.floor(right)+1)):
						i = (y*width+x)*3;data[i:i+3] = pixel
	def chunk(kind, body):
		return struct.pack('>I', len(body))+kind+body+struct.pack('>I', zlib.crc32(kind+body)&0xffffffff)
	compressor = zlib.compressobj(3)
	compressed = []
	for y in range(height):compressed.append(compressor.compress(b'\0'+data[y*width*3:(y+1)*width*3]))
	compressed.append(compressor.flush())
	return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
		+chunk(b'IDAT', b''.join(compressed))+chunk(b'IEND', b''))
