import json
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from .database import business_database_url

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ECOMMERCE_SUBDIR = Path("开票资料")
# 电商回写整票可接受的票面尾差（含税，元）
DEFAULT_WRITEBACK_TAIL_LIMIT = Decimal("1.00")


def _archive_subdir(key, raw):
    """仅接受相对目录，两种系统使用同一套分隔符和 SMB 文件名约束。"""
    if not raw:
        return Path()
    parts = raw.replace("\\", "/").split("/")
    if any(
        not part
        or part != part.strip()
        or part.endswith(".")
        or re.search(r'[<>:"|?*\x00-\x1f]', part)
        or re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9¹²³]", part.split(".")[0].rstrip(), re.I)
        for part in parts
    ):
        raise ValueError(f"{key} 必须为共享盘内的相对目录，例如 采购部/退税合同，不能含盘符、空段或 .、..")
    return Path(*parts)


@dataclass
class Settings:
    account: str = ""
    client_id: str = field(default="", repr=False)
    certificate_id: str = field(default="", repr=False)
    private_key: Path | None = field(default=None, repr=False)
    algorithm: str = "PS256"
    scope: list[str] = field(default_factory=lambda: ["rest_webservices"])
    record_types: list[str] = field(default_factory=list)
    write_fields: dict[str, list[str]] = field(default_factory=dict)
    write_enabled: bool = False
    pl_lookup: dict = field(default_factory=dict)
    sync_date_format: str = "YYYY-MM-DD"
    sync_read_workers: int = 2
    pl_restlet_script: str = ""
    pl_restlet_deploy: str = ""
    finance_source_script: str = ""
    finance_source_deploy: str = ""
    vendor_bill_query_script: str = ""
    vendor_bill_query_deploy: str = ""
    writeback_query_enabled: bool = False
    # 比对通过后自动下载柠檬云发票并写共享盘；关闭时只登记排队，开启后继续处理。
    invoice_auto_archive_enabled: bool = False
    writeback_queue_enabled: bool = True
    # 默认只允许人工点击写入；开启后后台才会自动写入已就绪任务。
    writeback_auto_execute: bool = False
    # 电商发票数量足额、票面略多时，整票可计入回写金额的尾差上限；0 为不接受。
    writeback_tail_limit_cny: Decimal = DEFAULT_WRITEBACK_TAIL_LIMIT
    vendor_bill_writeback_script: str = ""
    vendor_bill_writeback_deploy: str = ""
    # 允许写入 NS 的供应商内部 ID；空为全部不允许，"*" 为全部允许。
    writeback_vendor_allowlist: tuple[str, ...] = ()
    subpo_contract_script: str = ""
    subpo_contract_deploy: str = ""
    declaration_doc_script: str = ""
    declaration_doc_deploy: str = ""
    subpo_connection_file: Path | None = field(default=None, repr=False)
    subpo_archive_root: Path | None = None
    ecommerce_archive_root: Path | None = None
    subpo_archive_subdir: Path = Path()
    ecommerce_archive_subdir: Path = DEFAULT_ECOMMERCE_SUBDIR
    archive_require_cifs: bool = False
    signed_upload_root: Path = ROOT / "data" / "signed-contract-uploads"
    customs_import_root: Path = ROOT / "data" / "customs-imports"
    origin: str = "http://localhost:3000"
    admin_user: str = "admin"
    admin_password: str = field(default="", repr=False)
    # 应急管理员账号密码登录；日常使用飞书登录（docs/feishu-identity-plan.md）
    admin_password_login: bool = True
    feishu_app_id: str = ""
    feishu_app_secret: str = field(default="", repr=False)
    # 填写后飞书登录只接受该企业的账号
    feishu_tenant_key: str = ""
    service_key: str = field(default="", repr=False)
    business_database_url: str = field(default="", repr=False)
    review_unit_price_tolerance_cny: Decimal = Decimal("0.10")
    # 结汇：集团香港公司（境外收货人）名单，分号分隔；为空时用 settlement 模块内置名单
    settlement_hk_consignees: tuple[str, ...] = ()
    # 结汇：单笔手续费预警上限（与批次币种同单位），超过时提示复核
    settlement_fee_alert: Decimal = Decimal("50")
    # 结汇资料（提单、生成的销售合同、印章图片）存放目录
    settlement_document_root: Path = ROOT / "data" / "settlement-documents"
    # 销售合同签订日期 = 最早出口日期往前推的天数
    settlement_contract_lead_days: int = 28
    # 销售合同 PDF 嵌入的中文字体（TTF 路径）；为空时使用 PDF 内置 STSong-Light
    settlement_pdf_font: Path | None = None
    # 提单扫描件识别用的 tesseract 命令；为空或未安装时扫描件由人工填写
    settlement_ocr_command: str = "tesseract"
    # 提单识别方式：rules 只用本地规则；openai_compatible 在规则缺字段时再调用识别模型补空
    settlement_bill_recognizer: str = "rules"
    settlement_bill_model_base_url: str = ""
    settlement_bill_model_api_key: str = field(default="", repr=False)
    settlement_bill_model_name: str = ""
    settlement_bill_model_timeout: int = 30
    wecom_corp_id: str = field(default="", repr=False)
    wecom_secret: str = field(default="", repr=False)
    wecom_connection_file: Path | None = field(default=None, repr=False)
    wecom_send_enabled: bool = False
    wecom_group_daily_limit: int = 1
    host: str = "127.0.0.1"
    port: int = 3000
    tls_cert: str = ""
    tls_key: str = field(default="", repr=False)
    web_root: Path = ROOT / "frontend" / "dist"
    lemon_app_id: str = ""
    lemon_app_secret: str = field(default="", repr=False)
    lemon_host: str = "https://open2.ningmengyun.com"
    lemon_redirect_uri: str = ""
    logistics_base_url: str = ""
    logistics_api_token: str = field(default="", repr=False)

    @property
    def feishu_redirect_uri(self):
        """须与飞书开放平台“重定向 URL”中登记的地址完全一致。"""
        return f"{self.origin}/api/session/feishu/callback"

    @property
    def token_url(self):
        return f"https://{self.account}.suitetalk.api.netsuite.com/services/rest/auth/oauth2/v1/token"

    @property
    def record_url(self):
        return f"https://{self.account}.suitetalk.api.netsuite.com/services/rest/record/v1"

    def missing(self):
        return [
            name
            for name, value in {
                "NETSUITE_ACCOUNT_ID": self.account,
                "NETSUITE_CLIENT_ID": self.client_id,
                "NETSUITE_CERTIFICATE_ID": self.certificate_id,
                "NETSUITE_PRIVATE_KEY_PATH": self.private_key and self.private_key.is_file(),
                "NETSUITE_RECORD_TYPES": self.record_types,
            }.items()
            if not value
        ]


def load_settings(source=None):
    env = (
        source
        if source is not None
        else {
            **dotenv_values(ROOT / ".env", interpolate=False),
            **os.environ,
        }
    )

    def get(key, default=""):
        return env.get(key) or default

    review_tolerance = get("REVIEW_UNIT_PRICE_TOLERANCE_CNY", "0.10").strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", review_tolerance):
        raise ValueError("REVIEW_UNIT_PRICE_TOLERANCE_CNY 须为非负人民币金额，最多两位小数")
    tail_limit = get("WRITEBACK_TAIL_LIMIT_CNY", str(DEFAULT_WRITEBACK_TAIL_LIMIT)).strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", tail_limit):
        raise ValueError("WRITEBACK_TAIL_LIMIT_CNY 须为非负人民币金额，最多两位小数")
    fee_alert = get("SETTLEMENT_FEE_ALERT", "50").strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", fee_alert):
        raise ValueError("SETTLEMENT_FEE_ALERT 须为非负金额，最多两位小数")
    lead_days = get("SETTLEMENT_CONTRACT_LEAD_DAYS", "28").strip()
    if not re.fullmatch(r"[0-9]{1,3}", lead_days):
        raise ValueError("SETTLEMENT_CONTRACT_LEAD_DAYS 须为 0–999 的整数")

    bill_recognizer = get("SETTLEMENT_BILL_RECOGNIZER", "rules").strip().lower()
    if bill_recognizer not in {"rules", "openai_compatible"}:
        raise ValueError("SETTLEMENT_BILL_RECOGNIZER 须为 rules 或 openai_compatible")
    bill_model_url = get("SETTLEMENT_BILL_MODEL_BASE_URL").strip().rstrip("/")
    bill_model_key = get("SETTLEMENT_BILL_MODEL_API_KEY").strip()
    bill_model_name = get("SETTLEMENT_BILL_MODEL_NAME").strip()
    bill_model_timeout = get("SETTLEMENT_BILL_MODEL_TIMEOUT", "30").strip()
    if not bill_model_timeout.isdigit() or not 5 <= int(bill_model_timeout) <= 120:
        raise ValueError("SETTLEMENT_BILL_MODEL_TIMEOUT 须为 5 至 120 的整数（秒）")
    if bill_recognizer != "rules":
        if not (bill_model_url and bill_model_key and bill_model_name):
            raise ValueError(
                "启用提单识别模型须同时填写 SETTLEMENT_BILL_MODEL_BASE_URL、"
                "SETTLEMENT_BILL_MODEL_API_KEY 和 SETTLEMENT_BILL_MODEL_NAME"
            )
        if not re.fullmatch(r"[!-~]+", bill_model_key):
            raise ValueError(
                "SETTLEMENT_BILL_MODEL_API_KEY 须填写真实的 ASCII 密钥，不能包含中文、空白或控制字符；"
                "暂不使用模型时请将 SETTLEMENT_BILL_RECOGNIZER 设为 rules"
            )
        model_url = urlsplit(bill_model_url)
        # 提单内容和密钥会发往该地址，只允许 HTTPS；本机部署的模型服务可用 HTTP
        if (
            model_url.scheme not in ("http", "https")
            or not model_url.hostname
            or model_url.username
            or model_url.password
            or model_url.query
            or model_url.fragment
            or (model_url.scheme != "https" and model_url.hostname not in ("localhost", "127.0.0.1", "::1"))
        ):
            raise ValueError("SETTLEMENT_BILL_MODEL_BASE_URL 须为 HTTPS 地址（本机模型服务可用 HTTP）")

    sync_date_format = get("NETSUITE_SYNC_DATE_FORMAT", "YYYY-MM-DD")
    if sync_date_format not in {"YYYY-MM-DD", "M/D/YYYY", "D/M/YYYY"}:
        raise ValueError("NETSUITE_SYNC_DATE_FORMAT 须为 YYYY-MM-DD、M/D/YYYY 或 D/M/YYYY")

    workers = get("NETSUITE_SYNC_READ_WORKERS", "2")
    if workers not in {"1", "2", "3", "4"}:
        raise ValueError("NETSUITE_SYNC_READ_WORKERS 须为 1 至 4 的整数")

    account = get("NETSUITE_ACCOUNT_ID").strip().lower().replace("_", "-")
    if account and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", account):
        raise ValueError("NETSUITE_ACCOUNT_ID 格式错误")
    if len(account) > 100:
        raise ValueError("NETSUITE_ACCOUNT_ID 过长")
    origin = get("APP_ORIGIN", "http://localhost:3000")
    url = urlsplit(origin)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username
        or url.password
        or url.path
        or url.query
        or url.fragment
    ):
        raise ValueError("APP_ORIGIN 必须是完整 origin，不含路径")
    if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("非本机入口必须使用 HTTPS")
    private_key = Path(get("NETSUITE_PRIVATE_KEY_PATH")) if get("NETSUITE_PRIVATE_KEY_PATH") else None
    if private_key:
        private_key = (ROOT / private_key).resolve()
        if private_key.is_relative_to(ROOT / "frontend"):
            raise ValueError("NS 私钥不能放在前端或公开目录")
    try:
        fields = json.loads(get("NETSUITE_WRITE_FIELDS", "{}"))
    except ValueError:
        raise ValueError("NETSUITE_WRITE_FIELDS 必须是 JSON 对象") from None
    if not isinstance(fields, dict) or any(
        not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,99}", key)
        or not isinstance(values, list)
        or any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,99}", v) for v in values)
        for key, values in fields.items()
    ):
        raise ValueError("NS 写入字段配置无效")
    business_url = business_database_url(env)
    types = [v.strip() for v in get("NETSUITE_RECORD_TYPES").split(",") if v.strip()]
    if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,99}", v) for v in types):
        raise ValueError("NETSUITE_RECORD_TYPES 格式错误")
    enabled = get("NETSUITE_WRITE_ENABLED", "false")
    try:
        pl_lookup = json.loads(get("NETSUITE_PL_LOOKUP", "{}"))
        if not isinstance(pl_lookup, dict):
            raise ValueError()
    except ValueError:
        raise ValueError("NETSUITE_PL_LOOKUP 必须是 JSON 对象") from None
    if enabled not in ("true", "false"):
        raise ValueError("NETSUITE_WRITE_ENABLED 必须为 true 或 false")
    if get("ADMIN_USERNAME", "admin").casefold().startswith(("fs:", "local:")):
        raise ValueError("ADMIN_USERNAME 不能使用系统身份前缀")
    if len(get("ADMIN_USERNAME", "admin")) > 190:
        raise ValueError("ADMIN_USERNAME 过长")
    pl_script = get("NETSUITE_PL_RESTLET_SCRIPT").strip()
    pl_deploy = get("NETSUITE_PL_RESTLET_DEPLOY").strip()
    finance_script = get("NETSUITE_FINANCE_SOURCE_SCRIPT").strip()
    finance_deploy = get("NETSUITE_FINANCE_SOURCE_DEPLOY").strip()
    bill_script = get("NETSUITE_VENDOR_BILL_QUERY_SCRIPT").strip()
    bill_deploy = get("NETSUITE_VENDOR_BILL_QUERY_DEPLOY").strip()
    contract_script = get("NETSUITE_SUBPO_CONTRACT_SCRIPT").strip()
    contract_deploy = get("NETSUITE_SUBPO_CONTRACT_DEPLOY").strip()
    declaration_script = get("NETSUITE_DECLARATION_DOC_SCRIPT").strip()
    declaration_deploy = get("NETSUITE_DECLARATION_DOC_DEPLOY").strip()
    require_cifs = get("ARCHIVE_REQUIRE_CIFS", "false")
    if require_cifs not in ("true", "false"):
        raise ValueError("ARCHIVE_REQUIRE_CIFS 必须为 true 或 false")
    ecommerce_root = Path(get("ECOMMERCE_ARCHIVE_ROOT")) if get("ECOMMERCE_ARCHIVE_ROOT") else None
    if ecommerce_root and not ecommerce_root.is_absolute():
        raise ValueError("ECOMMERCE_ARCHIVE_ROOT 必须为绝对路径或 UNC 共享路径")
    archive_root = Path(get("NETSUITE_SUBPO_ARCHIVE_ROOT")) if get("NETSUITE_SUBPO_ARCHIVE_ROOT") else None
    if archive_root and not archive_root.is_absolute():
        raise ValueError("NETSUITE_SUBPO_ARCHIVE_ROOT 必须为绝对路径或 UNC 共享路径")
    for value, prefix in (
        (pl_script, "customscript"),
        (pl_deploy, "customdeploy"),
        (finance_script, "customscript"),
        (finance_deploy, "customdeploy"),
        (bill_script, "customscript"),
        (bill_deploy, "customdeploy"),
        (contract_script, "customscript"),
        (contract_deploy, "customdeploy"),
        (declaration_script, "customscript"),
        (declaration_deploy, "customdeploy"),
    ):
        if value and not re.fullmatch(rf"(?:[0-9]{{1,20}}|{prefix}_[a-zA-Z0-9_]{{1,100}})", value):
            raise ValueError("RESTlet 脚本或部署编号无效")
    if bool(finance_script) != bool(finance_deploy):
        raise ValueError("原始报关行接口的脚本和部署编号须同时填写")
    if bool(bill_script) != bool(bill_deploy):
        raise ValueError("供应商账单查询接口的脚本和部署编号须同时填写")
    if bool(contract_script) != bool(contract_deploy):
        raise ValueError("子采购合同接口的脚本和部署编号须同时填写")
    if bool(declaration_script) != bool(declaration_deploy):
        raise ValueError("报关资料接口的脚本和部署编号须同时填写")
    password_login = get("ADMIN_PASSWORD_LOGIN_ENABLED", "true").lower()
    if password_login not in {"true", "false"}:
        raise ValueError("ADMIN_PASSWORD_LOGIN_ENABLED 须为 true 或 false")
    feishu_app_id = get("FEISHU_APP_ID").strip()
    if feishu_app_id and not re.fullmatch(r"cli_[A-Za-z0-9]{1,64}", feishu_app_id):
        raise ValueError("FEISHU_APP_ID 格式错误，应以 cli_ 开头")
    if bool(feishu_app_id) != bool(get("FEISHU_APP_SECRET")):
        raise ValueError("FEISHU_APP_ID 与 FEISHU_APP_SECRET 须同时填写")
    wecom_send = get("WECOM_SEND_ENABLED", "false").lower()
    wecom_limit = get("WECOM_GROUP_DAILY_LIMIT", "1")
    if wecom_send not in {"true", "false"}:
        raise ValueError("WECOM_SEND_ENABLED 须为 true 或 false")
    if not wecom_limit.isdigit() or not 1 <= int(wecom_limit) <= 31:
        raise ValueError("WECOM_GROUP_DAILY_LIMIT 须为 1 至 31 的整数")
    prepare_enabled = get("WRITEBACK_QUERY_ENABLED", "false").lower()
    if prepare_enabled not in {"true", "false"}:
        raise ValueError("WRITEBACK_QUERY_ENABLED 须为 true 或 false")
    auto_archive = get("INVOICE_AUTO_ARCHIVE_ENABLED", "false").strip().lower()
    if auto_archive not in {"true", "false"}:
        raise ValueError("INVOICE_AUTO_ARCHIVE_ENABLED 须为 true 或 false")
    queue_enabled = get("WRITEBACK_QUEUE_ENABLED", "true").lower()
    if queue_enabled not in {"true", "false"}:
        raise ValueError("WRITEBACK_QUEUE_ENABLED 须为 true 或 false")
    auto_execute = get("WRITEBACK_AUTO_EXECUTE", "false").lower()
    if auto_execute not in {"true", "false"}:
        raise ValueError("WRITEBACK_AUTO_EXECUTE 须为 true 或 false")
    writeback_script = get("NETSUITE_VENDOR_BILL_WRITEBACK_SCRIPT").strip()
    writeback_deploy = get("NETSUITE_VENDOR_BILL_WRITEBACK_DEPLOY").strip()
    if bool(writeback_script) != bool(writeback_deploy):
        raise ValueError("发票登记写入接口的脚本和部署编号须同时填写")
    allowlist = tuple(v.strip() for v in get("WRITEBACK_VENDOR_ALLOWLIST").split(",") if v.strip())
    if allowlist != ("*",) and any(not re.fullmatch(r"[1-9][0-9]{0,19}", v) for v in allowlist):
        raise ValueError("WRITEBACK_VENDOR_ALLOWLIST 须为逗号分隔的 NS 供应商内部 ID，或单独的 *")
    return Settings(
        logistics_base_url=get("LOGISTICS_BASE_URL").strip().rstrip("/"),
        logistics_api_token=get("LOGISTICS_CUSTOMS_API_TOKEN").strip(),
        account=account,
        client_id=get("NETSUITE_CLIENT_ID"),
        certificate_id=get("NETSUITE_CERTIFICATE_ID"),
        private_key=private_key,
        algorithm=get("NETSUITE_JWT_ALGORITHM", "PS256"),
        scope=re.split(r"[ ,]+", get("NETSUITE_SCOPE", "rest_webservices")),
        record_types=types,
        write_fields=fields,
        write_enabled=enabled == "true",
        pl_lookup=pl_lookup,
        sync_date_format=sync_date_format,
        sync_read_workers=int(workers),
        pl_restlet_script=pl_script,
        pl_restlet_deploy=pl_deploy,
        finance_source_script=finance_script,
        finance_source_deploy=finance_deploy,
        vendor_bill_query_script=bill_script,
        vendor_bill_query_deploy=bill_deploy,
        writeback_query_enabled=prepare_enabled == "true",
        invoice_auto_archive_enabled=auto_archive == "true",
        writeback_queue_enabled=queue_enabled == "true",
        writeback_auto_execute=auto_execute == "true",
        vendor_bill_writeback_script=writeback_script,
        vendor_bill_writeback_deploy=writeback_deploy,
        writeback_vendor_allowlist=allowlist,
        subpo_contract_script=contract_script,
        subpo_contract_deploy=contract_deploy,
        declaration_doc_script=declaration_script,
        declaration_doc_deploy=declaration_deploy,
        subpo_archive_root=archive_root,
        ecommerce_archive_root=ecommerce_root,
        subpo_archive_subdir=_archive_subdir(
            "NETSUITE_SUBPO_ARCHIVE_SUBDIR", get("NETSUITE_SUBPO_ARCHIVE_SUBDIR")
        ),
        ecommerce_archive_subdir=_archive_subdir(
            "ECOMMERCE_ARCHIVE_SUBDIR", env.get("ECOMMERCE_ARCHIVE_SUBDIR", str(DEFAULT_ECOMMERCE_SUBDIR))
        ),
        archive_require_cifs=require_cifs == "true",
        signed_upload_root=(
            ROOT / get("SIGNED_CONTRACT_UPLOAD_ROOT", "data/signed-contract-uploads")
        ).resolve(),
        customs_import_root=(ROOT / get("CUSTOMS_IMPORT_ROOT", "data/customs-imports")).resolve(),
        subpo_connection_file=(ROOT / get("NETSUITE_SUBPO_CONNECTION_FILE")).resolve()
        if get("NETSUITE_SUBPO_CONNECTION_FILE")
        else None,
        origin=origin,
        admin_user=get("ADMIN_USERNAME", "admin"),
        admin_password=get("ADMIN_PASSWORD"),
        admin_password_login=password_login == "true",
        feishu_app_id=feishu_app_id,
        feishu_app_secret=get("FEISHU_APP_SECRET"),
        feishu_tenant_key=get("FEISHU_TENANT_KEY").strip(),
        service_key=get("SERVICE_API_KEY"),
        business_database_url=business_url,
        review_unit_price_tolerance_cny=Decimal(review_tolerance),
        writeback_tail_limit_cny=Decimal(tail_limit),
        settlement_hk_consignees=tuple(
            name.strip() for name in get("SETTLEMENT_HK_CONSIGNEES").split(";") if name.strip()
        ),
        settlement_fee_alert=Decimal(fee_alert),
        settlement_document_root=ROOT / get("SETTLEMENT_DOCUMENT_ROOT", "data/settlement-documents"),
        settlement_contract_lead_days=int(lead_days),
        settlement_pdf_font=(ROOT / get("SETTLEMENT_PDF_FONT")) if get("SETTLEMENT_PDF_FONT") else None,
        settlement_ocr_command=get("SETTLEMENT_OCR_COMMAND", "tesseract").strip(),
        settlement_bill_recognizer=bill_recognizer,
        settlement_bill_model_base_url=bill_model_url,
        settlement_bill_model_api_key=bill_model_key,
        settlement_bill_model_name=bill_model_name,
        settlement_bill_model_timeout=int(bill_model_timeout),
        wecom_corp_id=get("WECOM_CORP_ID"),
        wecom_send_enabled=wecom_send == "true",
        wecom_group_daily_limit=int(wecom_limit),
        wecom_secret=get("WECOM_SECRET"),
        wecom_connection_file=(ROOT / get("WECOM_CONNECTION_FILE")).resolve()
        if get("WECOM_CONNECTION_FILE")
        else None,
        host=get("HOST", "127.0.0.1"),
        port=int(get("PORT", "3000")),
        tls_cert=get("TLS_CERT_PATH"),
        tls_key=get("TLS_KEY_PATH"),
        lemon_app_id=get("LEMON_OPEN2_APP_KEY").strip(),
        lemon_app_secret=get("LEMON_OPEN2_APP_SECRET"),
        lemon_host=get("LEMON_OPEN2_HOST", "https://open2.ningmengyun.com").rstrip("/"),
        lemon_redirect_uri=get("LEMON_OPEN2_REDIRECT_URI").strip(),
    )
