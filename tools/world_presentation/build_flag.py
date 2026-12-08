"""Draw the labelled placeholder flag for Seterano (SET) in the three HOI4 flag sizes.

The picture is original geometry made by this script: a striped grey field, a dark
frame and the tag letters. It copies no game or third-party art and asserts nothing
about Seterano's real flag. Output is 32-bit uncompressed bottom-up TGA, the format
of the other flags in gfx/flags. Standard library only. `--check` fails on drift.
"""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wp_common import write_or_check  # noqa: E402

TAG = 'SET'
FLAGS = 'mod/2985041246/gfx/flags/'
SIZES = {FLAGS + TAG + '.tga': (82, 52), FLAGS + 'medium/' + TAG + '.tga': (41, 26), FLAGS + 'small/' + TAG + '.tga': (10, 7)}
FIELD, STRIPE, FRAME, PLATE, INK = (90, 96, 104), (112, 119, 127), (34, 38, 43), (44, 49, 55), (240, 240, 236)
GLYPHS = {
    'A': ('01110', '10001', '10001', '11111', '10001', '10001', '10001'),
    'C': ('01111', '10000', '10000', '10000', '10000', '10000', '01111'),
    'D': ('11110', '10001', '10001', '10001', '10001', '10001', '11110'),
    'E': ('11111', '10000', '10000', '11110', '10000', '10000', '11111'),
    'H': ('10001', '10001', '10001', '11111', '10001', '10001', '10001'),
    'L': ('10000', '10000', '10000', '10000', '10000', '10000', '11111'),
    'O': ('01110', '10001', '10001', '10001', '10001', '10001', '01110'),
    'P': ('11110', '10001', '10001', '11110', '10000', '10000', '10000'),
    'R': ('11110', '10001', '10001', '11110', '10100', '10010', '10001'),
    'S': ('01111', '10000', '10000', '01110', '00001', '00001', '11110'),
    'T': ('11111', '00100', '00100', '00100', '00100', '00100', '00100'),
}


def text_width(text, scale):
    return len(text) * 5 * scale + (len(text) - 1) * scale


def draw_text(pixels, text, left, top, scale):
    for index, char in enumerate(text):
        origin = left + index * 6 * scale
        for row, bits in enumerate(GLYPHS[char]):
            for column, bit in enumerate(bits):
                if bit == '1':
                    for dy in range(scale):
                        for dx in range(scale):
                            pixels[top + row * scale + dy][origin + column * scale + dx] = INK


def fill(pixels, left, top, right, bottom, colour):
    for y in range(top, bottom):
        for x in range(left, right):
            pixels[y][x] = colour


def picture(width, height):
    period = 8 if width > 20 else 4
    pixels = [[STRIPE if (x + y) % period < period // 2 else FIELD for x in range(width)] for y in range(height)]
    frame = 2 if width > 60 else 1
    for y in range(height):
        for x in range(width):
            if x < frame or y < frame or x >= width - frame or y >= height - frame:
                pixels[y][x] = FRAME
    if width >= 82:
        tag_scale, label = 3, 'PLACEHOLDER'
        tag_left, tag_top = (width - text_width(TAG, tag_scale)) // 2, 7
        label_left, label_top = (width - text_width(label, 1)) // 2, 37
        fill(pixels, tag_left - 4, tag_top - 3, tag_left + text_width(TAG, tag_scale) + 4, tag_top + 7 * tag_scale + 3, PLATE)
        fill(pixels, label_left - 3, label_top - 2, label_left + text_width(label, 1) + 3, label_top + 9, PLATE)
        draw_text(pixels, TAG, tag_left, tag_top, tag_scale)
        draw_text(pixels, label, label_left, label_top, 1)
    elif width >= 41:
        tag_left, tag_top = (width - text_width(TAG, 2)) // 2, (height - 14) // 2
        fill(pixels, tag_left - 2, tag_top - 2, tag_left + text_width(TAG, 2) + 2, tag_top + 16, PLATE)
        draw_text(pixels, TAG, tag_left, tag_top, 2)
    return pixels


def tga(pixels):
    height, width = len(pixels), len(pixels[0])
    header = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, width, height, 32, 8)
    body = bytearray()
    for row in reversed(pixels):
        for red, green, blue in row:
            body += bytes((blue, green, red, 255))
    return header + bytes(body) + b'\x00' * 8 + b'TRUEVISION-XFILE.\x00'


def build():
    return {relative: tga(picture(*size)) for relative, size in SIZES.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    stale = write_or_check(build(), args.check)
    print('placeholder flag: {} files for {}'.format(len(SIZES), TAG))
    print('written: ' + ', '.join(stale) if stale else 'up to date')


if __name__ == '__main__':
    main()
