"""NS 报关资料原件适配器的身份、解析与文件校验；本地子采购 Excel 见 source 专项测试。"""

import base64
import json
from types import SimpleNamespace

import httpx
import pytest
from backend.core.errors import ApiError
from backend.integrations.netsuite.declaration_documents import read_documents

PDF = b"%PDF-1.4\nexample\n%%EOF"


def declaration_adapter(handler, *, real_no="REAL870", script="901"):
    settings = SimpleNamespace(
        account="5939865",
        declaration_doc_script=script,
        declaration_doc_deploy="1" if script else "",
        scope=["restlets", "rest_webservices"],
    )
    ns = SimpleNamespace(
        settings=settings,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        token=lambda: "test-token",
    )
    ns.filtered_ids = lambda kind, field, number: ["870"]
    ns.request = lambda *args: {"data": {"id": "870", "name": "CD870", "custrecord_swc_realno": real_no}}
    return ns


def files_payload(files, *, record="870", kind="invoice"):
    return {
        "id": record,
        "type": kind,
        "files": [
            {"filename": "x.pdf", "contentBase64": base64.b64encode(content).decode()} for content in files
        ],
    }


def test_declaration_documents_located_by_cd_number_and_return_all_pdfs():
    def respond(request):
        assert request.headers["Content-Type"] == "application/json"
        assert dict(request.url.params) == {"script": "901", "deploy": "1", "id": "870", "type": "invoice"}
        return httpx.Response(200, json=json.dumps(files_payload([PDF, PDF + b" "])))

    ns = declaration_adapter(respond)
    try:
        result = read_documents(ns, "CD870", "REAL870", "invoice")
        assert result["ns_id"] == "870" and [item["content"] for item in result["files"]] == [PDF, PDF + b" "]
        assert all(item["extension"] == ".pdf" for item in result["files"])
    finally:
        ns.client.close()


@pytest.mark.parametrize(
    ("payload", "status"),
    [
        (files_payload([]), 404),
        (files_payload([PDF], kind="sales_contract"), 502),
        (files_payload([PDF], record="871"), 502),
        (files_payload([b"%PDF-truncated"]), 502),
    ],
)
def test_declaration_documents_reject_empty_wrong_or_invalid_files(payload, status):
    ns = declaration_adapter(lambda request: httpx.Response(200, json=payload))
    try:
        with pytest.raises(ApiError) as error:
            read_documents(ns, "CD870", "REAL870", "invoice")
        assert error.value.status == status
    finally:
        ns.client.close()


def test_declaration_documents_refuse_identity_mismatch_and_missing_configuration():
    def no_download(request):
        pytest.fail("identity mismatch must not fetch files")

    ns = declaration_adapter(no_download, real_no="OTHER")
    try:
        with pytest.raises(ApiError) as error:
            read_documents(ns, "CD870", "REAL870", "invoice")
        assert error.value.status == 409
    finally:
        ns.client.close()
    ns = declaration_adapter(no_download, script="")
    try:
        with pytest.raises(ApiError, match="尚未配置") as error:
            read_documents(ns, "CD870", "REAL870", "invoice")
        assert error.value.status == 503
    finally:
        ns.client.close()
