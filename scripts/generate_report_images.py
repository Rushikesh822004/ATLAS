import os
import io
import math
from PIL import Image, ImageDraw, ImageFont

OUTPUT_DIR = r"d:\ATLAS\report_images"
os.makedirs(OUTPUT_DIR, exist_ok=True)
REF_DIR = r"d:\ATLAS\docs\reference_media"

FONT_DIR = r"C:\Windows\Fonts"
FONT_SANS = os.path.join(FONT_DIR, "segoeui.ttf")
FONT_SANS_BOLD = os.path.join(FONT_DIR, "segoeuib.ttf")
FONT_MONO = os.path.join(FONT_DIR, "consola.ttf")
FONT_MONO_BOLD = os.path.join(FONT_DIR, "consolab.ttf")

def get_font(font_path, size):
    try:
        return ImageFont.truetype(font_path, size)
    except Exception:
        return ImageFont.load_default()

print("Initializing image generation for ATLAS Chapter 3...")

