"""单位码的纯展示转换；字典由调用方提供，不查询来源、不换算数量。"""

import re


def unit_label(value, names):
    original = "" if value is None else str(value)
    code = original.strip()
    # 只识别完整数字编号，文本单位、组合单位、未知编号均保留来源值。
    if re.fullmatch(r"[0-9]{1,10}", code):
        return (names or {}).get(str(int(code)), original)
    return original
