from __future__ import annotations

import ctypes
import os
import sys
from io import BytesIO

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except ImportError:
    cv2 = None
    np = None

try:
    import qrcode
except ImportError:
    qrcode = None

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None
    ImageOps = None


def _configure_console() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

    if os.name != "nt":
        return

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)
    mode = ctypes.c_uint()
    if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        kernel32.SetConsoleMode(handle, mode.value | 0x0004)


def decode_qr_payload(image_bytes: bytes) -> str | None:
    if cv2 is None or np is None:
        return None

    image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None

    value, _, _ = cv2.QRCodeDetector().detectAndDecode(image)
    return value or None


def matrix_to_unicode_lines(matrix: list[list[bool]]) -> list[str]:
    lines: list[str] = []
    height = len(matrix)
    width = len(matrix[0]) if matrix else 0

    for y in range(0, height, 2):
        chars: list[str] = []
        top_row = matrix[y]
        bottom_row = matrix[y + 1] if y + 1 < height else [False] * width
        for top, bottom in zip(top_row, bottom_row):
            if top and bottom:
                chars.append("█")
            elif top and not bottom:
                chars.append("▀")
            elif not top and bottom:
                chars.append("▄")
            else:
                chars.append(" ")
        lines.append("".join(chars))
    return lines


def matrix_to_ascii_lines(matrix: list[list[bool]]) -> list[str]:
    return ["".join("##" if cell else "  " for cell in row) for row in matrix]


def render_matrix(matrix: list[list[bool]], render_mode: str = "unicode") -> None:
    _configure_console()
    print()
    if render_mode == "ansi":
        for row in matrix:
            black = "\x1b[40m  \x1b[0m"
            white = "\x1b[47m  \x1b[0m"
            print("".join(black if cell else white for cell in row))
    elif render_mode == "ascii":
        for line in matrix_to_ascii_lines(matrix):
            print(line)
    else:
        for line in matrix_to_unicode_lines(matrix):
            print(line)
    print()


def render_qr_content(content: str, render_mode: str = "unicode") -> None:
    if qrcode is None:
        raise RuntimeError("缺少 qrcode 库，无法将二维码内容重新渲染到终端。")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=1,
        border=4,
    )
    qr.add_data(content)
    qr.make(fit=True)
    render_matrix(qr.get_matrix(), render_mode)


def render_qr_image(image_bytes: bytes, render_mode: str = "unicode") -> None:
    if Image is None or ImageOps is None:
        raise RuntimeError("缺少 Pillow，无法回退到图片二维码渲染。")

    image = Image.open(BytesIO(image_bytes)).convert("L")
    image = image.point(lambda pixel: 0 if pixel < 180 else 255, mode="1")
    inverted = ImageOps.invert(image.convert("L"))
    bbox = inverted.getbbox()
    if bbox:
        image = image.crop(bbox)
    image = ImageOps.expand(image, border=12, fill=255)
    image = image.resize((48, 48), Image.NEAREST).convert("1")

    matrix: list[list[bool]] = []
    for y in range(image.height):
        row: list[bool] = []
        for x in range(image.width):
            row.append(image.getpixel((x, y)) == 0)
        matrix.append(row)

    render_matrix(matrix, render_mode)


__all__ = [
    "decode_qr_payload",
    "matrix_to_ascii_lines",
    "matrix_to_unicode_lines",
    "render_matrix",
    "render_qr_content",
    "render_qr_image",
]
