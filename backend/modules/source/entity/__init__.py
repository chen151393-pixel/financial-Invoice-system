"""source 模块拥有的表；导入本包即把全部表登记到 schema_metadata。"""

from .company import companies
from .contract_stamp import contract_stamps
from .customs_declaration import customs_declarations
from .customs_line import customs_lines
from .customs_purchase_link import customs_purchase_links
from .logistics_check import logistics_checks
from .logistics_declaration import logistics_declarations, logistics_versions
from .logistics_declaration_source import logistics_declaration_sources
from .parent_order import parent_orders
from .parent_order_line import parent_order_lines
from .purchase_order import purchase_orders
from .purchase_order_line import purchase_order_lines
from .raw_record import raw_records
from .sales_order import sales_orders
from .supplier import suppliers

# NS 同步保存所需的表，供 NS 来源业务库连接检查使用；物流使用独立来源表。
SOURCE_TABLES = tuple(
    table.name
    for table in (
        companies,
        customs_declarations,
        customs_lines,
        customs_purchase_links,
        parent_orders,
        parent_order_lines,
        purchase_orders,
        purchase_order_lines,
        raw_records,
        sales_orders,
        suppliers,
    )
)

__all__ = [
    "logistics_checks",
    "logistics_declarations",
    "logistics_declaration_sources",
    "logistics_versions",
    "SOURCE_TABLES",
    "companies",
    "contract_stamps",
    "customs_declarations",
    "customs_lines",
    "customs_purchase_links",
    "parent_order_lines",
    "parent_orders",
    "purchase_order_lines",
    "purchase_orders",
    "raw_records",
    "sales_orders",
    "suppliers",
]
