"""将 NS 印章的白色底转换为透明，保持尺寸和白底上的原有印文外观。"""

from io import BytesIO

from PIL import Image


def transparent_stamp(content):
    with Image.open(BytesIO(content)) as source:
        image = source.convert("RGBA")
    pixels = bytearray(image.tobytes())
    changed = False
    for offset in range(0, len(pixels), 4):
        red, green, blue, alpha = pixels[offset : offset + 4]
        white = min(red, green, blue)
        if not alpha or not white:
            continue
        opacity = 255 - white
        if not opacity:
            pixels[offset + 3] = 0
        else:
            # 反解白底混合，避免只删除纯白后在红色边缘留下不透明白圈。
            colors = tuple(((value - white) * 255 + opacity // 2) // opacity for value in (red, green, blue))
            pixels[offset : offset + 4] = bytes((*colors, (alpha * opacity + 127) // 255))
        changed = True
    if not changed:
        return content
    image = Image.frombytes("RGBA", image.size, bytes(pixels))
    output = BytesIO()
    image.save(output, format="PNG", compress_level=9)
    return output.getvalue()
