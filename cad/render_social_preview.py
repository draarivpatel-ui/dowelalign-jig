#!/usr/bin/env python3
"""Build the DowelAlign social preview from the labeled CAD hero render."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
SOURCE = DOCS_DIR / "render_hero_cad.png"
TARGET = DOCS_DIR / "og-preview.png"
TITLE = "DowelAlign 6/8/10"
LABEL = "CAD RENDER - NOT A PRINTED PART PHOTO"
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def load_font(size):
    for candidate in FONT_CANDIDATES:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def cover_resize(image, width, height):
    scale = max(width / image.width, height / image.height)
    resized = image.resize((int(image.width * scale + 0.5), int(image.height * scale + 0.5)), Image.Resampling.LANCZOS)
    x0 = max(0, (resized.width - width) // 2)
    y0 = max(0, (resized.height - height) // 2)
    return resized.crop((x0, y0, x0 + width, y0 + height))


def main():
    if not SOURCE.exists():
        raise SystemExit("missing " + str(SOURCE))
    image = cover_resize(Image.open(SOURCE).convert("RGB"), 1200, 630)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle((0, 0, 1200, 630), fill=(3, 8, 14, 58))

    title_font = load_font(72)
    label_font = load_font(24)
    title_bounds = draw.textbbox((0, 0), TITLE, font=title_font)
    title_w = title_bounds[2] - title_bounds[0]
    title_h = title_bounds[3] - title_bounds[1]
    tx = 56
    ty = 48
    draw.rounded_rectangle((tx - 22, ty - 16, tx + title_w + 22, ty + title_h + 20), radius=12, fill=(4, 10, 18, 218))
    draw.text((tx, ty - title_bounds[1]), TITLE, font=title_font, fill=(245, 250, 255, 255))

    label_bounds = draw.textbbox((0, 0), LABEL, font=label_font)
    label_w = label_bounds[2] - label_bounds[0]
    label_h = label_bounds[3] - label_bounds[1]
    lx = 34
    ly = 630 - 34 - label_h - 20
    draw.rounded_rectangle((lx - 14, ly - 9, lx + label_w + 14, ly + label_h + 11), radius=7, fill=(5, 9, 15, 224), outline=(255, 112, 32, 255), width=2)
    draw.text((lx, ly - label_bounds[1]), LABEL, font=label_font, fill=(255, 255, 255, 255))

    result = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("HonestyLabel", LABEL)
    result.save(TARGET, format="PNG", optimize=True, pnginfo=metadata)
    print(str(TARGET) + ": social preview written")


if __name__ == "__main__":
    main()
