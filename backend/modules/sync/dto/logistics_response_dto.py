"""校验上游快照结构；十进制原文只校验，不换算、不补零。"""

import re
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SnapshotModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")


def decimal_text(value):
    if value is not None and (
        not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value) or not Decimal(value).is_finite()
    ):
        raise ValueError("金额和数量须为有限十进制字符串")
    return value


class LogisticsHeader(SnapshotModel):
    grossWeight: str | None
    netWeight: str | None
    packageCount: str | None
    tradeTerm: str | None

    numeric_text = field_validator("grossWeight", "netWeight", "packageCount")(decimal_text)


class LogisticsRow(SnapshotModel):
    sequence: str | None
    hsCode: str | None
    declarationName: str | None
    quantity: str | None
    declarationUnit: str | None
    unitPrice: str | None
    totalAmount: str | None
    currency: str | None
    cartons: str | None = None
    netWeight: str | None = None
    grossWeight: str | None = None
    volume: str | None = None
    sku: str | None = None
    mergedSkus: str | list[str] | None = None
    model: str | None = None
    purchaseTitle: str | None = None
    warehouse: str | None = None
    originCountry: str | None = None
    destinationCountry: str | None = None
    origin: str | None = None
    taxMode: str | None = None
    sources: list["LogisticsSource"] | None = None

    numeric_text = field_validator(
        "quantity", "unitPrice", "totalAmount", "cartons", "netWeight", "grossWeight", "volume"
    )(decimal_text)


class LogisticsSource(SnapshotModel):
    """报关项汇入的 PO/箱单行；按稳定 ID 关联，不按品名猜配。"""

    poLineId: str | None = None
    packingLineId: str | None = None
    purchaseOrderNo: str | None = None
    customOrderNo: str | None = None
    supplier: str | None = None
    skuCode: str | None = None
    taxIncludedUnitPrice: str | None = None
    taxIncludedAmount: str | None = None
    quantity: str | None = None
    unit: str | None = None
    allocatedQuantity: str | None = None

    numeric_text = field_validator(
        "taxIncludedUnitPrice", "taxIncludedAmount", "quantity", "allocatedQuantity"
    )(decimal_text)


class LogisticsDeclaration(SnapshotModel):
    declarationId: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    versionId: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    returnVersionId: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    versionNo: int = Field(ge=1)
    containerNo: str = Field(min_length=1, max_length=190)
    actualLoadingDate: str | None = None
    declarationNo: str = Field(min_length=1, max_length=190)
    customsTitle: str
    scopeKey: str
    confirmedAt: str
    publishedAt: str
    importedAt: None
    priceEditedAt: None
    header: LogisticsHeader
    rows: list[LogisticsRow] = Field(min_length=1, max_length=500)

    @field_validator("confirmedAt", "publishedAt")
    @classmethod
    def zoned_time(cls, value):
        if not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})",
            value,
        ):
            raise ValueError("确认与发布时间须为带时区的 ISO 8601 字符串")
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if moment.utcoffset() is None:
            raise ValueError("确认与发布时间须包含时区")
        return value

    @model_validator(mode="after")
    def matching_version(self):
        if self.returnVersionId != self.versionId:
            raise ValueError("returnVersionId 必须等于 versionId，不能混用旧回传版本")
        return self

    @field_validator("actualLoadingDate")
    @classmethod
    def loading_date(cls, value):
        if value is not None and (
            len(value) != 10 or datetime.fromisoformat(value).date().isoformat() != value
        ):
            raise ValueError("实际装柜日期须为 YYYY-MM-DD")
        return value

    @field_validator("declarationId", "returnVersionId", "containerNo", "declarationNo")
    @classmethod
    def nonblank_identity(cls, value):
        if not value.strip():
            raise ValueError("物流来源身份、柜号与真实报关单号不能为空白")
        return value


class LogisticsPage(SnapshotModel):
    requestId: str = Field(min_length=1)
    data: list[LogisticsDeclaration]
    page: "PageCursor"


class PageCursor(SnapshotModel):
    hasMore: bool
    nextCursor: str | None
