"""子采购合同使用用户 XLSX 底板；报关资料仍读取原 NS 接口。"""

from backend.core.errors import ApiError
from backend.integrations.netsuite import declaration_documents
from backend.integrations.netsuite.subpo_contract import read_contract, read_stamp_image, read_stamp_url

from ..mapper.contract_excel_mapper import TEMPLATE_STAMP_TITLE, render
from ..policy.contract_excel_policy import contract_buyer, stamp_url, view


class SubpoContractSource:
    def __init__(self, ns, context_reader=None, stamp_reader=None):
        self.ns = ns
        self.context_reader = context_reader
        self.stamp_reader = stamp_reader
        self.environment = ns.settings.account

    def unavailable_reason(self):
        settings = self.ns.settings
        if settings.missing():
            return "子采购合同下载连接配置不完整"
        if "rest_webservices" not in settings.scope:
            return "本地合同生成需要 NS rest_webservices 只读授权"
        return ""

    def download(self, number, supplier, declaration):
        data = read_contract(self.ns, number, supplier, declaration)
        if self.context_reader is None:
            raise ApiError(503, "海关合同上下文读取服务未配置，未生成采购合同")
        data["contract_context"] = self.context_reader(
            self.environment, data["declaration_id"], data["declaration_no"]
        )
        title = contract_buyer(data)
        stamp = self.stamp_reader(title) if title and self.stamp_reader else None
        fields = view(data, has_configured_stamp=stamp is not None)
        # 底板内的绎色章可直接离线使用；其他抬头必须嵌入其各自印章，不能套用绎色章。
        if stamp is None and title != TEMPLATE_STAMP_TITLE:
            url, file_id = read_stamp_url(self.ns, fields["stampFilename"])
            stamp = read_stamp_image(self.ns, stamp_url(self.environment, url, file_id))
        return {
            "ns_id": data["ns_id"],
            "environment": self.environment,
            "filename": f"subpo-contract-{data['ns_id']}.xlsx",
            "extension": ".xlsx",
            "format": "xlsx",
            "content": render(fields, stamp),
        }

    def declaration_unavailable_reason(self):
        if self.ns.settings.missing():
            return "报关资料下载连接配置不完整"
        return declaration_documents.unavailable_reason(self.ns.settings)

    def download_declaration(self, record_no, declaration_no, doc_type):
        """按 CD 编号与真实报关单号定位，files 每项含 content、format 和 extension。"""
        return declaration_documents.read_documents(self.ns, record_no, declaration_no, doc_type)
