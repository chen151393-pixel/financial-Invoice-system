import { useRef, useState } from "react";
import { Link } from "react-router";
import { paths } from "../../../app/paths";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  DataTable,
  EmptyState,
  ErrorState,
  Field,
  FilterBar,
  Pagination,
  Skeleton,
} from "../../../shared/components/ui";
import { useAccessUsers } from "../hooks/useAccessUsers";
import type { AccessDepartment, AccessUser, RoleItem } from "../types";
import { LocalAccountDialog } from "./LocalAccountDialog";
import { RoleDialog } from "./RoleDialog";
import { MemberAccessEditor } from "./MemberAccessEditor";
import { MemberDeletionDialog } from "./MemberDeletionDialog";

/** 已导入成员的角色和启用管理；列表筛选、登录资格均由后端返回。 */
export function UserCard({
  departments,
  roles,
  onSaved,
  selectedDepartment,
  embedded = false,
  directoryGroup,
  title,
  canCreate,
  canManageLocal,
}: {
  departments: AccessDepartment[];
  roles: RoleItem[];
  onSaved: () => Promise<void>;
  selectedDepartment?: AccessDepartment;
  embedded?: boolean;
  directoryGroup?: string;
  title?: string;
  canCreate?: boolean;
  canManageLocal?: boolean;
}) {
  const list = useAccessUsers(
    onSaved,
    embedded ? (selectedDepartment?.id ?? null) : selectedDepartment?.id,
    directoryGroup,
  );
  const [editing, setEditing] = useState<AccessUser | null>(null);
  const [editingDepartment, setEditingDepartment] = useState<AccessDepartment | null>(null);
  const [editorBusy, setEditorBusy] = useState(false);
  const [removing, setRemoving] = useState<AccessUser | null>(null);
  const [account, setAccount] = useState<AccessUser | "create" | null>(null);
  const [removed, setRemoved] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const labels = new Map(roles.map((role) => [role.code, role.label]));
  const current = departments.find((d) => String(d.id) === list.department);
  return (
    <div className="identity-member-workspace" data-editing={editing !== null || undefined}>
      <Card>
        <CardHeader
          title={title ?? (selectedDepartment ? `${selectedDepartment.name} · 已导入员工` : "全部已导入员工")}
          description={
            directoryGroup === "local"
              ? "账号仅使用个人角色，飞书同步不会更改本地账号。"
              : "选择成员，维护负责业务、业务访问范围、角色及登录状态。"
          }
          actions={
            canCreate ? (
              <Button variant="primary" disabled={editorBusy} onClick={() => setAccount("create")}>
                新建账号
              </Button>
            ) : (
              current && <Button onClick={() => setEditingDepartment(current)}>设置部门默认角色</Button>
            )
          }
        />
        <FilterBar
          embedded
          onSubmit={(form) => {
            const data = new FormData(form);
            list.filter(String(data.get("query") ?? ""), String(data.get("department") ?? ""));
          }}
          actions={
            <Button type="submit" disabled={list.loading}>
              查询
            </Button>
          }
        >
          <Field label="姓名或用户名" grow>
            <input
              ref={search}
              key={list.query}
              name="query"
              defaultValue={list.query}
              placeholder="搜索姓名或登录用户名"
            />
          </Field>
          {!selectedDepartment && !embedded && (
            <Field label="部门">
              <select name="department" defaultValue={list.department}>
                <option value="">全部部门</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.path}
                  </option>
                ))}
              </select>
            </Field>
          )}
        </FilterBar>
        {removed && <Alert tone="success">已从本地成员列表删除“{removed}”。</Alert>}
        <CardContent flush>
          {list.loading ? (
            <Skeleton rows={5} label="正在读取成员权限" />
          ) : list.error ? (
            <ErrorState
              title="成员读取失败"
              message={list.error}
              action={<Button onClick={() => void list.reload()}>重新读取</Button>}
            />
          ) : !list.data?.items.length ? (
            <EmptyState
              title="当前条件下没有成员"
              description={
                canCreate ? "可新建账号或调整查询条件。" : "请调整查询条件，或确认已同步飞书成员。"
              }
            />
          ) : (
            <DataTable
              label="平台成员权限"
              rowKey={(row) => String(row.id)}
              rows={list.data.items}
              minWidth={800}
              rowTone={(row) => (row.id === editing?.id ? "accent" : undefined)}
              columns={[
                {
                  key: "name",
                  header: "成员",
                  render: (row) => (
                    <div className="identity-member-name">
                      <span className="identity-member-avatar" aria-hidden="true">
                        {row.name.slice(0, 1)}
                      </span>
                      <span>
                        <strong>{row.name}</strong>
                        {row.localUsername && (
                          <small className="identity-local-username">{row.localUsername}</small>
                        )}
                      </span>
                    </div>
                  ),
                },
                {
                  key: "departments",
                  header: "部门",
                  render: (row) => (row.localUsername ? "—" : row.departments.join("；") || "—"),
                },
                { key: "duty", header: "岗位类型", render: (row) => row.dutyLabel || "未匹配" },
                {
                  key: "business",
                  header: "负责业务",
                  render: (row) =>
                    row.localUsername
                      ? "不参与分工"
                      : row.businessLines?.length
                        ? row.businessLines.map((line) => (line === "ecommerce" ? "电商" : "外贸")).join("、")
                        : "待设置",
                },
                {
                  key: "accessLines",
                  header: "业务访问范围",
                  render: (row) =>
                    row.roles.includes("admin")
                      ? "双端（管理员）"
                      : row.accessLines?.map((line) => (line === "ecommerce" ? "电商" : "外贸")).join("、") ||
                        "未授权",
                },
                {
                  key: "roles",
                  header: "生效角色",
                  render: (row) => row.roles.map((code) => labels.get(code) ?? code).join("、") || "未分配",
                },
                {
                  key: "status",
                  header: "平台状态",
                  width: "142px",
                  render: (row) => (
                    <Badge tone={row.active ? "success" : "neutral"}>
                      {row.active
                        ? row.temporaryUntil
                          ? "待更换旧凭证"
                          : "已启用 · 可登录"
                        : (row.inactiveReason ?? "不可登录")}
                    </Badge>
                  ),
                },
                {
                  key: "action",
                  header: "操作",
                  width: canManageLocal ? "244px" : "164px",
                  render: (row) => (
                    <div className="identity-directory-actions">
                      <Button
                        size="sm"
                        id={`identity-member-${row.id}`}
                        disabled={editorBusy || Boolean(row.localUsername && !canManageLocal)}
                        aria-label={`设置 ${row.name} 的角色与启用状态`}
                        onClick={() => setEditing(row)}
                      >
                        设置权限
                      </Button>
                      {row.resetRevision != null && (
                        <Button
                          size="sm"
                          disabled={editorBusy}
                          onClick={() => setAccount(row)}
                          aria-label={`重置 ${row.name} 的密码`}
                        >
                          重置密码
                        </Button>
                      )}
                      {row.deletion && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={editorBusy || !row.deletion.allowed}
                          aria-label={`删除成员 ${row.name}`}
                          onClick={() => {
                            setRemoved("");
                            setRemoving(row);
                          }}
                        >
                          删除
                        </Button>
                      )}
                      {row.deletion?.reason && (
                        <span className="identity-access-muted">{row.deletion.reason}</span>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          )}
          {list.data && list.data.total > 50 && (
            <Pagination
              label="平台成员分页"
              {...list.data}
              pageSizes={[50]}
              disabled={list.loading}
              onPageChange={(page) => list.filter(list.query, list.department, page)}
              onPageSizeChange={() => {}}
            />
          )}
        </CardContent>
        <CardContent>
          <p className="identity-access-muted">
            页面权限由角色统一配置，可在“角色管理”中调整。 <Link to={paths.rolePages}>前往角色管理</Link>
          </p>
        </CardContent>
      </Card>
      {account && (
        <LocalAccountDialog
          roles={roles}
          user={account === "create" ? undefined : account}
          onClose={(username) => {
            setAccount(null);
            if (username) {
              setEditing(null);
              setRemoved("");
              list.filter(username, "");
              void onSaved();
            }
          }}
        />
      )}
      {editing && (
        <MemberAccessEditor
          key={editing.id}
          id={editing.id}
          localUsername={editing.localUsername}
          roles={roles}
          onSaved={async () => {
            await list.reload();
            await onSaved();
          }}
          onBusy={setEditorBusy}
          onClose={() => {
            setEditing(null);
            document.getElementById(`identity-member-${editing.id}`)?.focus();
          }}
        />
      )}
      {removing && (
        <MemberDeletionDialog
          user={removing}
          onClose={(refresh) => {
            setRemoving(null);
            if (refresh) {
              void list.reload();
              requestAnimationFrame(() => search.current?.focus());
            }
          }}
          onConfirm={async (requestId) => {
            await list.remove(removing.id, requestId);
            if (editing?.id === removing.id) setEditing(null);
            setRemoved(removing.name);
            setRemoving(null);
            requestAnimationFrame(() => search.current?.focus());
          }}
        />
      )}
      {editingDepartment && (
        <RoleDialog
          title={`部门默认角色：${editingDepartment.name}`}
          description="本部门及下级部门成员继承；只按个人角色的成员不受影响。分配默认角色不会自动启用新成员。"
          roles={roles}
          initial={editingDepartment.roles}
          onSave={(codes) => list.saveDepartment(editingDepartment.id, codes)}
          onClose={() => setEditingDepartment(null)}
        />
      )}
    </div>
  );
}
