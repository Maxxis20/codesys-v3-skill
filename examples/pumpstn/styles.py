#!/usr/bin/env python3
"""styles.py: img/style*.png -> img/styles.png, the three styles below each other with their numbers (uv run --with pillow styles.py)"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

I = Path(__file__).parent / "img"
a = [("1", "grey, high performance: colour only for what is not normal", "style1-grey"), ("2", "light", "style2-light"), ("3", "dark (in use)", "style3-dark")]
w, h, t = 1200, 675, 44
out = Image.new("RGB", (w, 3 * (h + t)), "#ffffff")
d = ImageDraw.Draw(out)
f = ImageFont.load_default(28)
for i, (n, s, p) in enumerate(a):
    d.text((14, i * (h + t) + 5), f"{n}   {s}", fill="#101418", font=f)
    out.paste(Image.open(I / f"{p}.png").convert("RGB").resize((w, h), Image.LANCZOS), (0, i * (h + t) + t))
out.save(I / "styles.png", optimize=True)
