"""名称规范化（数据库设计第 5.2 节）：供应商、公司、品名比对前统一处理。"""

import re
import unicodedata

# NFKC 已把全角圆括号转为半角；其余中文括号统一为半角方括号。
_BRACKETS = str.maketrans({"【": "[", "】": "]", "〔": "[", "〕": "]", "［": "[", "］": "]"})

ENTERPRISE_SUFFIXES = ("股份有限公司", "有限责任公司", "有限公司")

# 仅用于生成合同文件名的行业后缀；不影响供应商匹配与来源名称。
INDUSTRY_SUFFIXES = (
    "包装材料",
    "机械设备",
    "印刷设备",
    "数码科技",
    "智能科技",
    "环保科技",
    "电子科技",
    "纸制品",
    "纸业",
    "工贸",
    "包装",
    "电子",
    "机械",
    "设备",
    "贸易",
    "印刷",
    "科技",
    "实业",
)


def normalize_name(value):
    """全角转半角、去空白、括号统一、英文小写；不做模糊相似度计算。"""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = re.sub(r"\s+", "", text).translate(_BRACKETS)
    return text.lower()


def supplier_filename_name(value):
    """仅用于合同文件名的供应商简称，不改变来源名称或供应商匹配。"""
    name = (value or "").strip()
    short = next((name.removesuffix(suffix) for suffix in ENTERPRISE_SUFFIXES if name.endswith(suffix)), name)
    # 保留地区与商号，只去开头城市名称后的“市”，不推测省份、行政区或品牌。
    short = re.sub(r"^([\u4e00-\u9fff]{2,4})市", r"\1", short, count=1)
    for suffix in INDUSTRY_SUFFIXES:
        if short.endswith(suffix) and len(short.removesuffix(suffix)) >= 4:
            short = short.removesuffix(suffix)
            break
    # 过短或只有企业后缀的异常名称保留原文，不生成空名称。
    return short if len(short) >= 2 else name
