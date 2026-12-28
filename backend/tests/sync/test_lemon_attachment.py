"""云财务附件下载必须限定原账套、原发票与该版本的网盘。"""

import httpx
import pytest
from backend.core.errors import ApiError
from backend.tests.sync.lemon_detail_fixtures import full_invoice
from backend.tests.sync.test_lemon_account_services import reply as pro_reply
from backend.tests.sync.test_lemon_free_detail_protocol import client, reply

CONTENT = b"%PDF-1.7\nmock\n%%EOF"


def download(pro, change, calls, status=200, content=CONTENT):
    asid = 21 if pro else 7
    raw = full_invoice()
    invoice = {"invoice_no": raw["Number"], "external_id": "1", "invoice_type": 1170, "invoice_code": None}
    host = "prolemondisk.ningmengyun.com" if pro else "lemondisk.ningmengyun.com"
    attachment = {
        "asId": asid,
        "invId": 1,
        "fileSize": len(content),
        "fileName": "invoice.PDF",
        "webDiskPath": f"https://{host}/invoice?key=private-signature",
    }
    data = dict(
        raw["Detail"], asId=asid, invoiceCategory=10080, attachFilesList=[attachment], attachFileCount=1
    )
    change(data, attachment)

    def handler(request):
        if request.url.path == "/api/Invoice":
            assert request.url.host == ("jproapi.ningmengyun.com" if pro else "japi.ningmengyun.com")
            assert ("serviceId" in request.url.params) == pro
            assert request.url.params["invoiceId"] == "1" and request.url.params["invoiceType"] == "1170"
            return httpx.Response(200, json={"state": 1000, "data": {"invoiceData": data}})
        if request.url.path == "/invoice":
            calls.append(request.url.host)
            assert request.url.host == host
            assert "appasid" not in request.headers and "authorization" not in request.headers
            assert request.headers["cookie"] == "auth=private-cookie"
            return httpx.Response(
                status, stream=httpx.ByteStream(content), headers={"Location": "https://example.invalid/"}
            )
        return (pro_reply if pro else reply)(request)

    upstream = client(handler)
    try:
        return upstream.invoice_attachment(
            "private-user-token" if pro else "private-token", str(asid), invoice, professional=pro
        )
    finally:
        upstream.close()


@pytest.mark.parametrize("pro", [True, False])
def test_only_authorized_disk(pro):
    calls = []
    assert download(pro, lambda *_: None, calls) == ("invoice.PDF", CONTENT)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "change",
    [
        lambda d, f: d.update(asId=8),
        lambda d, f: d.update(invoiceId=8),
        lambda d, f: d.update(number="123"),
        lambda d, f: d.update(isInvalid=1),
        lambda d, f: d.update(invoiceCategory=10070),
        lambda d, f: d.update(attachFilesList=[]),
        lambda d, f: d.update(attachFilesList=[f, f], attachFileCount=2),
        lambda d, f: f.update(invId=2),
        lambda d, f: f.update(asId=21),
        lambda d, f: f.update(fileSize=10485761),
        lambda d, f: f.update(webDiskPath="https://prolemondisk.ningmengyun.com/invoice"),
        lambda d, f: f.update(webDiskPath="https://lemondisk.ningmengyun.com@invalid.example/invoice"),
    ],
)
def test_wrong_target_never_downloads(change):
    calls = []
    with pytest.raises(ApiError):
        download(False, change, calls)
    assert not calls


def test_reject_redirect_and_size_mismatch():
    with pytest.raises(ApiError, match="HTTP 302") as err:
        download(True, lambda *_: None, [], 302)
    assert "private" not in str(err.value)
    with pytest.raises(ApiError, match="不完整"):
        download(True, lambda d, f: f.update(fileSize=len(CONTENT) + 1), [])


def test_complete_file_that_is_not_pdf_needs_manual_check():
    with pytest.raises(ApiError, match="不是有效 PDF") as error:
        download(True, lambda *_: None, [], content=b"<html>not a pdf</html>")
    assert error.value.status == 422
