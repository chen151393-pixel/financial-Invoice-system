import { Badge, Button, DataTable, type Column } from "../../../shared/components/ui";
import type { SupplierProfile, SupplierProcurement } from "../types/supplier-group";
import type { OwnerItem } from "../types/supplier-owner";
import { formatTime } from "./format";

interface ProcurementRow {
  key: string;
  profile: SupplierProfile;
  purchase: SupplierProcurement | null;
  owner?: OwnerItem;
}

export function SupplierProfilesTable({
  items,
  disabled,
  selectedId,
  selectedCompanyId,
  onEdit,
  onEditMaster,
  onAddCompany,
  selected = [],
  onSelect,
}: {
  items: SupplierProfile[];
  disabled: boolean;
  selectedId?: string;
  selectedCompanyId?: number;
  onEdit: (item: SupplierProfile, companyId?: number) => void;
  onEditMaster?: (item: SupplierProfile) => void;
  onAddCompany?: (item: SupplierProfile) => void;
  selected?: string[];
  onSelect?: (ids: string[]) => void;
}) {
  const rows = items.flatMap<ProcurementRow>((profile) => {
    // 旧响应只返回供应商默认群时明确标记继承，不冒充已独立配置。
    const purchases = profile.procurements?.length
      ? profile.procurements
      : (profile.owners || []).map((owner) => ({
          companyId: owner.companyId,
          companyName: owner.companyName,
          binding: profile.binding || null,
          notify: profile.notify,
          inherited: true,
        }));
    return purchases.length
      ? purchases.map((purchase) => ({
          key: `${profile.supplierId}:${purchase.companyId}`,
          profile,
          purchase,
          owner: profile.owners?.find((owner) => owner.companyId === purchase.companyId),
        }))
      : [{ key: `${profile.supplierId}:none`, profile, purchase: null }];
  });
  const selectable = rows.filter((row) => row.owner);
  const allSelected = selectable.length > 0 && selectable.every((row) => selected.includes(row.key));
  const columns: Column<ProcurementRow>[] = [
    {
      key: "selection",
      width: "44px",
      header: (
        <input
          type="checkbox"
          aria-label="选择本页全部采购抬头关系"
          checked={allSelected}
          ref={(element) => {
            if (element)
              element.indeterminate = !allSelected && selectable.some((row) => selected.includes(row.key));
          }}
          disabled={disabled || !onSelect || !selectable.length}
          onChange={(event) => onSelect?.(event.target.checked ? selectable.map((row) => row.key) : [])}
        />
      ),
      render: (row) => (
        <input
          type="checkbox"
          aria-label={`选择供应商 ${row.profile.supplierName} · ${row.purchase?.companyName || "尚无抬头"}`}
          checked={selected.includes(row.key)}
          disabled={disabled || !onSelect || !row.owner}
          onChange={(event) =>
            onSelect?.(
              event.target.checked ? [...selected, row.key] : selected.filter((key) => key !== row.key),
            )
          }
        />
      ),
    },
    {
      key: "businessLine",
      header: "业务归属",
      width: "88px",
      render: ({ profile }) => (
        <Badge tone="neutral" dot={false}>
          {profile.businessLine === "trade"
            ? "外贸"
            : profile.businessLine === "ecommerce"
              ? "电商"
              : "未标注"}
        </Badge>
      ),
    },
    {
      key: "supplier",
      header: "供应商",
      render: ({ profile }) => (
        <>
          <strong>{profile.supplierName}</strong>
          <span className="it-secondary">
            {profile.businessLine === "ecommerce"
              ? "电商 · 独立建档"
              : `${profile.account} · NS ${profile.nsInternalId}`}
          </span>
        </>
      ),
    },
    {
      key: "company",
      header: "采购抬头",
      render: ({ purchase }) => purchase?.companyName || "尚未关联采购抬头",
    },
    {
      key: "notify",
      header: "是否通知开票",
      render: ({ purchase, profile }) => {
        const notify = purchase?.notify || profile.notify;
        return (
          <Badge tone={notify.enabled ? "success" : "neutral"}>
            {notify.enabled ? "通知开票" : "已关闭通知"}
          </Badge>
        );
      },
    },
    {
      key: "group",
      header: "企微开票群",
      render: ({ purchase, profile }) => {
        const binding = purchase ? purchase.binding : profile.binding;
        return (
          <>
            {binding?.groupName || "尚未绑定开票群"}
            <span className="it-secondary">
              {binding
                ? `${purchase?.inherited ? "供应商默认 · 待按抬头确认" : binding.enabled ? "启用" : "停用"} · 群主：${binding.employee}`
                : purchase
                  ? "当前抬头未绑定"
                  : "请先关联采购抬头"}
            </span>
          </>
        );
      },
    },
    {
      key: "owner",
      header: "负责人",
      render: ({ owner }) => (
        <>
          {owner?.current && <div>{owner.current.memberName}</div>}
          <Badge tone={owner?.status === "assigned" ? "success" : "warning"}>
            {owner?.status === "assigned" ? "已分配" : owner?.status === "scheduled" ? "待生效" : "未分配"}
          </Badge>
          {owner?.scheduled.map((plan) => (
            <span key={plan.id} className="it-secondary">
              {plan.effectiveDate} 起：{plan.memberName}
            </span>
          ))}
        </>
      ),
    },
    {
      key: "time",
      header: "群配置更新时间",
      render: ({ purchase, profile }) => {
        const binding = purchase ? purchase.binding : profile.binding;
        return binding ? formatTime(binding.updatedAt) : "—";
      },
    },
    {
      key: "actions",
      header: "操作",
      render: ({ profile, purchase }) => (
        <div className="sg-row">
          <Button size="sm" disabled={disabled} onClick={() => onEdit(profile, purchase?.companyId)}>
            {selectedId === profile.supplierId && selectedCompanyId === purchase?.companyId
              ? "当前维护"
              : "维护配置"}
          </Button>
          {purchase && onAddCompany && (
            <Button size="sm" disabled={disabled} onClick={() => onAddCompany(profile)}>
              新增抬头
            </Button>
          )}
          {profile.businessLine === "ecommerce" && onEditMaster && (
            <Button size="sm" disabled={disabled} onClick={() => onEditMaster(profile)}>
              修改名称
            </Button>
          )}
        </div>
      ),
    },
  ];
  return (
    <DataTable
      label="供应商统一维护清单"
      rows={rows}
      columns={columns}
      rowKey={(row) => row.key}
      minWidth={1300}
      rowTone={(row) =>
        row.profile.supplierId === selectedId && row.purchase?.companyId === selectedCompanyId
          ? "accent"
          : undefined
      }
    />
  );
}
