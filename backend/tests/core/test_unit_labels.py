"""共享单位展示：保留来源原值，纯规则导入不牵入来源门面或数据库。"""

import subprocess
import sys

import pytest
from backend.core.unit_labels import unit_label


@pytest.mark.parametrize(
    "value,names,expected",
    [
        (None, {"1": "千克"}, ""),
        ("", {"1": "千克"}, ""),
        (1, {"1": "千克"}, "千克"),
        ("001", {"1": "千克"}, "千克"),
        (" 001 ", {"1": "千克"}, "千克"),
        (" 001 ", {}, " 001 "),
        ("23", None, "23"),
        ("23.0", {"23": "千克"}, "23.0"),
        ("公斤/袋", {"1": "千克"}, "公斤/袋"),
        ("  kg  ", {}, "  kg  "),
        ("１", {"1": "千克"}, "１"),
        ("00000000001", {"1": "千克"}, "00000000001"),
    ],
)
def test_unit_labels_preserve_existing_display_semantics(value, names, expected):
    assert unit_label(value, names) == expected


def test_pure_unit_consumers_do_not_load_source_facade():
    program = """import importlib.abc,sys
class NoSource(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname == "backend.modules.source" or fullname.startswith("backend.modules.source."):
   raise AssertionError("纯单位展示不能依赖整个来源模块："+fullname)
sys.meta_path.insert(0,NoSource())
from backend.modules.matching.policy import conversion_policy,order_matching_policy,writeback_readiness
from backend.modules.review.policy import quantity_policy
from backend.modules.task.mapper import task_mapper
"""
    result = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
