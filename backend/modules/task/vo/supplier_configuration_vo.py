"""统一配置详情及预览；可操作性与影响均由后端返回。"""

from backend.core.dto import StrictModel

from .capability import Capability
from .supplier_group_vo import SupplierProfile
from .supplier_owner_vo import OwnerItem, OwnerOptions


class ConfigurationDetail(StrictModel):
    profile: SupplierProfile
    owners: list[OwnerItem]
    options: OwnerOptions
    manage: Capability


class OwnerConfigurationImpact(StrictModel):
    memberName: str
    effectiveDate: str
    purchaseTitle: str | None = None
    enabled: bool = True


class ConfigurationPreview(StrictModel):
    previewToken: str
    supplierName: str
    businessLine: str
    notifyEnabled: bool
    groupName: str
    groupEnabled: bool
    ownerChanges: list[OwnerConfigurationImpact]
    reason: str


class ConfigurationSaved(StrictModel):
    supplierId: int
    savedOwners: int
    message: str
