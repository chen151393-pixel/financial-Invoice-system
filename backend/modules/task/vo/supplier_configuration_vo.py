"""统一配置详情及预览；可操作性与影响均由后端返回。"""

from backend.core.dto import StrictModel

from .capability import Capability
from .supplier_group_vo import SupplierProfile
from .supplier_owner_vo import OwnerItem, OwnerOptions


class ConfigurationDetail(StrictModel):
    companyId: int | None = None
    companyName: str = ""
    companyRevision: int = 0
    inheritedRevision: str | None = None
    inherited: bool = False
    profile: SupplierProfile
    owners: list[OwnerItem]
    options: OwnerOptions
    manage: Capability


class OwnerConfigurationImpact(StrictModel):
    companyName: str
    memberName: str
    effectiveDate: str


class ConfigurationPreview(StrictModel):
    companyName: str = ""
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
