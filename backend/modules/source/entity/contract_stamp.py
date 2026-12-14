"""采购合同按需方全称配置的印章，图片和版本随业务数据库一起保存。"""

from sqlalchemy import Column, Integer, LargeBinary, String, Table
from sqlalchemy.dialects.mysql import MEDIUMBLOB

from backend.core.schema import identifier, schema_metadata, table_options, timestamps

contract_stamps = Table(
    "source_contract_stamps",
    schema_metadata,
    Column("title", identifier(500), primary_key=True, comment="合同需方全称"),
    Column("content", LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False, comment="PNG 印章"),
    Column("revision", Integer, nullable=False, comment="配置版本"),
    Column("updated_by", String(255), nullable=False, comment="最近维护人"),
    *timestamps(),
    comment="采购合同印章配置",
    **table_options,
)
