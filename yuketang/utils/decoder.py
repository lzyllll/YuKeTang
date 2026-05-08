import io
import json
import urllib.request
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont
import ddddocr

def build_font_mapping_with_ocr(ttf_path_or_url, font_size=40, chars_to_map=None):
    """
    通过将字形渲染为图片并使用 OCR 识别来还原混淆的映射
    """
    print("正在初始化 OCR 引擎...")
    ocr = ddddocr.DdddOcr(show_ad=False)
    
    # 判断是否为 URL
    if isinstance(ttf_path_or_url, str) and ttf_path_or_url.startswith(('http://', 'https://')):
        print(f"检测到 URL，正在下载字体文件: {ttf_path_or_url}")
        req = urllib.request.Request(ttf_path_or_url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        font_bytes = urllib.request.urlopen(req).read()
        font_file_tt = io.BytesIO(font_bytes)
        font_file_pil = io.BytesIO(font_bytes)
    else:
        font_file_tt = ttf_path_or_url
        font_file_pil = ttf_path_or_url
    
    tt_font = TTFont(font_file_tt)
    cmap = tt_font.getBestCmap()
    pil_font = ImageFont.truetype(font_file_pil, font_size)
    
    mapping = {}
    for char_code, glyph_name in cmap.items():
        if glyph_name in ['cmap', 'head', 'hhea', 'maxp', 'hmtx'] or char_code < 33:
            continue
            
        obfuscated_char = chr(char_code)
        
        if chars_to_map is not None and obfuscated_char not in chars_to_map:
            continue
        
        img_size = font_size + 20
        img = Image.new('RGB', (img_size, img_size), color='white')
        draw = ImageDraw.Draw(img)
        
        # 将字符画到图片上
        draw.text((10, 10), obfuscated_char, font=pil_font, fill='black')
        
        img_byte_arr = io.BytesIO()
        img.save(img_byte_arr, format='PNG')
        img_bytes = img_byte_arr.getvalue()
        
        # OCR识别
        ocr_result = ocr.classification(img_bytes)
        
        if ocr_result:
            real_char = ocr_result[0]
        else:
            real_char = '?'
            
        # 建立映射 (混淆的Unicode字符 -> 真实的易读字符)
        mapping[obfuscated_char] = real_char
    return mapping

if __name__ == '__main__':
    font_file = 'exam_font.ttf'
    json_output_file = 'font_mapping.json'
    
    # 1. 提取映射
    mapping_dict = build_font_mapping_with_ocr(font_file)
    
    # 2. 将字典写入 JSON 文件
    with open(json_output_file, 'w', encoding='utf-8') as f:
        # ensure_ascii=False 保证中文字符能够正常显示而不是 \uXXXX 格式输出
        # indent=4 让 JSON 有易读的层级缩进
        json.dump(mapping_dict, f, ensure_ascii=False, indent=4)
        
    print(f"\n映射关系已成功导出到: {json_output_file}")
    
    # 作为完整字符串打印查看
    # print(json.dumps(mapping_dict, ensure_ascii=False))