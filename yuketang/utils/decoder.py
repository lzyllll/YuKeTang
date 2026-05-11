import abc
import io
import re
import ssl
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Set

from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

try:
    import ddddocr
    HAS_DDDDOCR = True
except ImportError:
    HAS_DDDDOCR = False


class BaseFontDecoder(abc.ABC):
    """
    抽象的字体解码器基类
    """
    
    @abc.abstractmethod
    def build_font_mapping(self, font_path_or_url: str, chars_to_map: Optional[Set[str]] = None) -> Dict[str, str]:
        """
        构建混淆字符到真实字符的映射
        :param font_path_or_url: 字体文件路径或URL
        :param chars_to_map: 可选的需要解析的字符集合
        :return: 混淆字符到真实字符的映射字典
        """
        pass


class OCRFontDecoder(BaseFontDecoder):
    """
    基于 OCR (ddddocr) 的字体解码器实现
    """
    def __init__(self, font_size: int = 40):
        self.font_size = font_size
        self._ocr = None

    def _get_ocr(self):
        if not HAS_DDDDOCR:
            raise ImportError("未安装 ddddocr，请执行 pip install ddddocr")
        if self._ocr is None:
            self._ocr = ddddocr.DdddOcr(show_ad=False)
        return self._ocr

    def build_font_mapping(self, font_path_or_url: str, chars_to_map: Optional[Set[str]] = None) -> Dict[str, str]:
        ocr = self._get_ocr()
        
        if isinstance(font_path_or_url, str) and font_path_or_url.startswith(('http://', 'https://')):
            req = urllib.request.Request(font_path_or_url, headers={'User-Agent': 'Mozilla/5.0'})
            font_bytes = urllib.request.urlopen(req).read()
            font_file_tt = io.BytesIO(font_bytes)
            font_file_pil = io.BytesIO(font_bytes)
        else:
            font_file_tt = font_path_or_url
            font_file_pil = font_path_or_url
            
        tt_font = TTFont(font_file_tt)
        cmap = tt_font.getBestCmap()
        pil_font = ImageFont.truetype(font_file_pil, self.font_size)
    
        mapping = {}
        for char_code, glyph_name in cmap.items():
            if glyph_name in ['cmap', 'head', 'hhea', 'maxp', 'hmtx'] or char_code < 33:
                continue
                
            obfuscated_char = chr(char_code)
            if chars_to_map is not None and obfuscated_char not in chars_to_map:
                continue
            
            img_size = self.font_size + 20
            img = Image.new('RGB', (img_size, img_size), color='white')
            draw = ImageDraw.Draw(img)
            draw.text((10, 10), obfuscated_char, font=pil_font, fill='black')
            
            img_byte_arr = io.BytesIO()
            img.save(img_byte_arr, format='PNG')
            img_bytes = img_byte_arr.getvalue()
            
            ocr_result = ocr.classification(img_bytes)
            mapping[obfuscated_char] = ocr_result[0] if ocr_result else '?'

        return mapping


# --- Bitmap/Reference Font Decoder implementation ---

SPAN_RE = re.compile(r'<span class="xuetangx-com-encrypted-font">(.*?)</span>')
DEFAULT_REF_FONT_URL = (
    "https://github.com/adobe-fonts/source-han-sans/raw/release/Variable/TTF/"
    "SourceHanSansSC-VF.ttf"
)
WINDOWS_REF_FONTS = (
    Path(r"C:\Windows\Fonts\NotoSansSC-VF.ttf"),
    Path(r"C:\Windows\Fonts\SourceHanSansSC-VF.ttf"),
)
_REFERENCE_FONT_CACHE: dict[tuple[str, int], "ReferenceFont"] = {}

def is_cjk(cp: int) -> bool:
    return 0x4E00 <= cp <= 0x9FFF

def resolve_workdir(workdir: Path | str | None = None) -> Path:
    if workdir is None:
        path = Path(tempfile.gettempdir()) / "autoyuketang_exam_fonts"
    else:
        path = Path(workdir)
    path.mkdir(parents=True, exist_ok=True)
    return path

def download_file(url: str, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    context = ssl._create_unverified_context()
    with urllib.request.urlopen(url, context=context) as response:
        target.write_bytes(response.read())
    return target

def resolve_reference_font(workdir: Path) -> Path:
    local_candidates = (
        workdir / "SourceHanSansSC-VF.ttf",
        workdir / "NotoSansSC-VF.ttf",
    )
    for candidate in local_candidates:
        if candidate.exists():
            return candidate
    for candidate in WINDOWS_REF_FONTS:
        if candidate.exists():
            return candidate
    target = workdir / "SourceHanSansSC-VF.ttf"
    return download_file(DEFAULT_REF_FONT_URL, target)

def font_file_name(font_url: str) -> str:
    return font_url.rstrip("/").rsplit("/", 1)[-1]

def ensure_exam_font(font_url: str, workdir: Path) -> Path:
    target = workdir / font_file_name(font_url)
    if target.exists():
        return target
    return download_file(font_url, target)

def render_bits(char: str, font: ImageFont.FreeTypeFont, canvas: int = 128, out_size: int = 64) -> int:
    image = Image.new("L", (canvas, canvas), 255)
    draw = ImageDraw.Draw(image)
    bbox = draw.textbbox((0, 0), char, font=font)
    if bbox is None:
        raise ValueError(f"Unable to render character: {char!r}")
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    x = (canvas - width) // 2 - bbox[0]
    y = (canvas - height) // 2 - bbox[1]
    draw.text((x, y), char, fill=0, font=font)
    content_bbox = image.getbbox()
    if content_bbox is None:
        raise ValueError(f"Rendered image was blank for character: {char!r}")
    crop = image.crop(content_bbox).resize((out_size, out_size))
    binary = crop.point(lambda pixel: 0 if pixel > 200 else 255, mode="1")
    return int.from_bytes(binary.tobytes(), "big")

@dataclass
class ReferenceFont:
    path: Path
    font: ImageFont.FreeTypeFont
    bitmaps: dict[int, int]

    @classmethod
    def load(cls, path: Path, size: int = 96) -> "ReferenceFont":
        font = ImageFont.truetype(str(path), size)
        cmap = TTFont(str(path))["cmap"].getcmap(3, 1).cmap
        codepoints = sorted({cp for cp in cmap if is_cjk(cp)})
        bitmaps = {cp: render_bits(chr(cp), font) for cp in codepoints}
        return cls(path=path, font=font, bitmaps=bitmaps)

def get_reference_font(workdir: Path, size: int = 96) -> ReferenceFont:
    path = resolve_reference_font(workdir)
    cache_key = (str(path.resolve()), size)
    if cache_key not in _REFERENCE_FONT_CACHE:
        _REFERENCE_FONT_CACHE[cache_key] = ReferenceFont.load(path, size)
    return _REFERENCE_FONT_CACHE[cache_key]


class BitmapFontDecoder(BaseFontDecoder):
    """
    基于字形位图对比的字体解码器实现（准确率更高，运行更快，不依赖 ddddocr）
    """
    def __init__(self, size: int = 96, workdir: Path | str | None = None):
        self.size = size
        self.workdir = resolve_workdir(workdir)
        # 延迟加载，防止未使用时也被阻塞或报错
        self.reference_font = None

    def build_font_mapping(self, font_path_or_url: str, chars_to_map: Optional[Set[str]] = None) -> Dict[str, str]:
        if self.reference_font is None:
            self.reference_font = get_reference_font(self.workdir, size=self.size)

        if isinstance(font_path_or_url, str) and font_path_or_url.startswith(('http://', 'https://')):
            exam_font_path = ensure_exam_font(font_path_or_url, self.workdir)
        else:
            exam_font_path = Path(font_path_or_url)
            
        font = ImageFont.truetype(str(exam_font_path), self.size)
        tt_font = TTFont(str(exam_font_path))
        cmap = tt_font.getBestCmap()

        mapping = {}
        for char_code, glyph_name in cmap.items():
            if glyph_name in ['cmap', 'head', 'hhea', 'maxp', 'hmtx'] or char_code < 33:
                continue
                
            obfuscated_char = chr(char_code)
            if chars_to_map is not None and obfuscated_char not in chars_to_map:
                continue
            
            try:
                target_bits = render_bits(obfuscated_char, font, out_size=64)
                best_codepoint = min(
                    self.reference_font.bitmaps,
                    key=lambda cp: (target_bits ^ self.reference_font.bitmaps[cp]).bit_count()
                )
                mapping[obfuscated_char] = chr(best_codepoint)
            except Exception:
                mapping[obfuscated_char] = '?'
                
        return mapping
