"""飞书成员与独立密码账号，共用授权和审计。"""

from sqlalchemy import JSON, Boolean, Column, Index, Integer, String, Table, UniqueConstraint, text

from backend.core.schema import ID, TIMESTAMP, schema_metadata, table_options, timestamps

users = Table(
    "identity_users",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="人员本地主键"),
    Column(
        "user_id",
        String(64),
        nullable=False,
        comment="飞书企业内用户 ID（user_id）；操作者记为 user:fs:<user_id>",
    ),
    Column("local_username", String(48), comment="本地登录名，飞书成员为空"),
    Column("password_digest", String(255), comment="本地账号密码慢哈希，含算法、参数与随机盐"),
    Column(
        "credential_revision", Integer, nullable=False, server_default=text("0"), comment="本地会话凭证版本"
    ),
    Column("temporary_until", TIMESTAMP, comment="临时密码到期时间，UTC，设置个人密码后清空"),
    Column("open_id", String(64), comment="飞书应用内用户 ID（open_id）"),
    Column("union_id", String(64), comment="飞书开发者维度用户 ID（union_id）"),
    Column("name", String(200), nullable=False, comment="姓名，以飞书为准"),
    Column("avatar_url", String(1024), comment="头像地址（72×72）"),
    Column(
        "active",
        Boolean,
        nullable=False,
        server_default=text("1"),
        comment="是否可登录：在职、未冻结且在同步范围内；否时其会话立即失效",
    ),
    Column("inactive_reason", String(200), comment="不可登录的原因，例如已离职、已移出同步范围"),
    Column(
        "access_lines",
        JSON,
        nullable=False,
        server_default=text("('[]')"),
        comment="业务访问授权，与岗位分工独立",
    ),
    Column("access_revision", Integer, nullable=False, server_default=text("0"), comment="业务访问授权版本"),
    Column(
        "business_lines",
        JSON,
        nullable=False,
        server_default=text("('[]')"),
        comment="负责业务，trade 外贸、ecommerce 电商；岗位由飞书部门识别",
    ),
    Column(
        "purchase_business_lines",
        JSON,
        nullable=False,
        server_default=text("('[]')"),
        comment="采购负责业务，trade 外贸、ecommerce 电商；未配置不进入业务候选",
    ),
    Column(
        "finance_business_lines",
        JSON,
        nullable=False,
        server_default=text("('[]')"),
        comment="财务负责业务，trade 外贸、ecommerce 电商；与采购分工独立",
    ),
    Column(
        "business_revision",
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="人员业务分工版本，独立于登录权限与通讯录同步",
    ),
    Column(
        "enabled",
        Boolean,
        nullable=False,
        server_default=text("0"),
        comment="管理员是否启用；新导入默认待授权，同步不覆盖",
    ),
    Column(
        "custom_roles",
        Boolean,
        nullable=False,
        server_default=text("0"),
        comment="是否只按个人角色授权；否时为部门默认角色与个人角色的并集",
    ),
    Column("synced_at", TIMESTAMP, nullable=False, comment="最近一次从飞书读到该人员的时间，UTC"),
    Column("last_login_at", TIMESTAMP, comment="最近一次飞书登录时间，UTC"),
    *timestamps(),
    UniqueConstraint("user_id", name="uq_identity_user_id"),
    Index("uq_identity_local_username", "local_username", unique=True),
    comment="飞书人员副本：同步范围内的成员，登录时按此校验在职与角色",
    **table_options,
)

user_departments = Table(
    "identity_user_departments",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="人员部门关系主键"),
    Column("user_id", ID, nullable=False, comment="人员，指向 identity_users.id"),
    Column("department_id", ID, nullable=False, comment="部门，指向 identity_departments.id"),
    *timestamps(),
    UniqueConstraint("user_id", "department_id", name="uq_identity_user_department"),
    comment="人员所属部门，以飞书为准；每次同步整体替换",
    **table_options,
)

user_roles = Table(
    "identity_user_roles",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="个人角色主键"),
    Column("user_id", ID, nullable=False, comment="人员，指向 identity_users.id"),
    Column("role", String(40), nullable=False, comment="角色代码，见 identity/policy/role_policy.py"),
    Column("granted_by", String(200), nullable=False, comment="授予该角色的认证操作者"),
    *timestamps(),
    UniqueConstraint("user_id", "role", name="uq_identity_user_role"),
    comment="管理员给个人追加的角色；人员 custom_roles 为是时只按这些角色授权",
    **table_options,
)
