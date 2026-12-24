from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.covers.palette import palette_for

FONT_DIR = Path(__file__).parent / "fonts"
BOLD = FONT_DIR / "BeVietnamPro-Bold.ttf"
MEDIUM = FONT_DIR / "BeVietnamPro-Medium.ttf"
WIDTH, HEIGHT = 1200, 675
MARGIN = 72
TITLE_SIZES = (68, 60, 52, 46)
MAX_LINES = 4


def wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        candidate = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(candidate, font=font) <= width:
            lines[-1] = candidate
        else:
            lines.append(word)
    return lines


def fit_title(draw: ImageDraw.ImageDraw, title: str) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    for size in TITLE_SIZES:
        font = ImageFont.truetype(str(BOLD), size)
        lines = wrap(draw, title, font, WIDTH - 2 * MARGIN)
        if len(lines) <= MAX_LINES:
            return font, lines
    lines = wrap(draw, title, font, WIDTH - 2 * MARGIN)[:MAX_LINES]
    return font, [*lines[:-1], lines[-1].rstrip(".,:;") + "…"]


def render_cover(title: str, source: str, category: str) -> Image.Image:
    palette = palette_for(category)
    image = Image.new("RGB", (WIDTH, HEIGHT), palette.background)
    draw = ImageDraw.Draw(image)
    draw.ellipse((WIDTH - 260, -240, WIDTH + 140, 160), fill=palette.accent)
    draw.ellipse((WIDTH - 200, -180, WIDTH + 80, 100), fill=palette.background)
    label_font = ImageFont.truetype(str(MEDIUM), 30)
    draw.text((MARGIN, MARGIN), palette.label, font=label_font, fill=palette.accent)
    font, lines = fit_title(draw, title)
    line_height = int(font.size * 1.25)
    top = HEIGHT - MARGIN - 70 - line_height * len(lines)
    for index, line in enumerate(lines):
        draw.text((MARGIN, top + index * line_height), line, font=font, fill=palette.foreground)
    draw.rectangle((MARGIN, HEIGHT - MARGIN - 34, MARGIN + 72, HEIGHT - MARGIN - 26), fill=palette.accent)
    draw.text((MARGIN + 96, HEIGHT - MARGIN - 50), source, font=label_font, fill=palette.foreground)
    return image
