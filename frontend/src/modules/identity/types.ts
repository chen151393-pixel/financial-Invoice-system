// 与后端 identity 模块 VO 一致；角色与权限由后端判定，前端只展示。
import type { BusinessLine, UserBusinessDetail } from "./business-types";

export interface RoleItem {
  code: string;
  label: string;
}

export interface SessionUser {
  /** local 本地账号；feishu 飞书账号；admin 应急管理员；service 服务身份 */
  kind: "feishu" | "local" | "admin" | "service";
  name: string;
  roles: RoleItem[];
  canManageAccess: boolean;
  accessLines: BusinessLine[];
  activeLine?: BusinessLine;
  pagesByLine: Partial<Record<BusinessLine, string[]>>;
  canUseInvoicePool: boolean;
  /** 开票跟进列表批量上传与任务详情上传发票原件 */
  canUploadTaskInvoices: boolean;
  canImportCustoms: boolean;
  pages: string[];
}

export interface PageItem {
  code: string;
  label: string;
  group: string;
  description: string;
  assignable: boolean;
}
export interface RolePages extends RoleItem {
  pages: string[];
  revision: number;
  editable: boolean;
}
export interface RolePageOverview {
  pages: PageItem[];
  roles: RolePages[];
}
export interface UserAccessPreview {
  version: string;
  inheritedRoles: string[];
  roles: string[];
  pages: PageItem[];
  canEnable: boolean;
  reason: string | null;
}
export interface UserAccessDetail {
  id: number;
  name: string;
  departments: string[];
  personalRoles: string[];
  customRoles: boolean;
  enabled: boolean;
  preview: UserAccessPreview;
  accessLines: BusinessLine[];
  accessRevision: number;
  canEditAccessLines: boolean;
  business: UserBusinessDetail;
}

export interface SessionInfo {
  authenticated: boolean;
  user?: SessionUser | null;
}

export interface LoginOptions {
  local?: boolean;
  feishu: boolean;
  password: boolean;
}

export interface FeishuOutcome {
  status: "none" | "pending" | "checking" | "success" | "failed";
  reason: string | null;
}

export interface AccessDepartment {
  id: number;
  openDepartmentId: string;
  name: string;
  path: string;
  /** 被直接选为同步范围 */
  inScope: boolean;
  /** 自身或上级部门被选中，成员在同步范围内 */
  covered: boolean;
  roles: string[];
}

export interface AccessUser {
  localUsername?: string | null;
  resetRevision?: number | null;
  temporaryUntil?: string | null;
  id: number;
  name: string;
  departments: string[];
  active: boolean;
  enabled: boolean;
  directoryActive: boolean;
  inactiveReason: string | null;
  deletion?:
    | { allowed: true; reason: null; requestId: string }
    | { allowed: false; reason: string; requestId: null }
    | null;
  customRoles: boolean;
  personalRoles: string[];
  roles: string[];
  lastLoginAt: string | null;
  dutyType?: "purchase" | "finance" | null;
  dutyLabel?: string;
  accessLines?: BusinessLine[];
  businessLines?: string[];
}

export interface SyncRun {
  id: number;
  trigger: "manual" | "schedule";
  status: "running" | "succeeded" | "failed";
  departments: number;
  usersAdded: number;
  usersUpdated: number;
  usersDeactivated: number;
  error: string | null;
  startedAt: string;
  finishedAt: string | null;
}

export interface AccessOverview {
  canCreateAccount?: boolean;
  feishuConfigured: boolean;
  roles: RoleItem[];
  departments: AccessDepartment[];
  /** 新后端返回有已导入员工的部门；旧版本缺失时兼容展示 departments。 */
  importedDepartments?: AccessDepartment[];
  /** 后端提供人员页的采购、财务、智能化部分组；不影响真实组织或权限。 */
  directoryGroups?: DirectoryGroup[];
  users: AccessUser[];
  lastSync: SyncRun | null;
}

export interface DirectoryGroup {
  key: string;
  label: string;
  departmentIds: number[];
}

export interface DirectorySelection {
  departmentIds: string[];
  userIds: string[];
}
export interface PreviewDepartment {
  id: string;
  name: string;
  path: string;
  depth: number;
  memberCount: number;
}
export interface DirectoryPreview {
  id: string;
  expiresAt: string;
  departments: PreviewDepartment[];
  selection: DirectorySelection;
}
export interface PreviewMember {
  id: string;
  name: string;
  departments: string[];
  selected: boolean;
  selectable: boolean;
  reason: string | null;
  imported: boolean;
  coveredByDepartment: boolean;
}
export interface DirectoryMembers {
  items: PreviewMember[];
  total: number;
  page: number;
  pageSize: number;
  selectedCount: number;
  coveredDepartmentIds: string[];
}
export interface DirectoryPlan {
  selection: DirectorySelection;
  selectedCount: number;
  addedCount: number;
  retainedCount: number;
  removedNames: string[];
  restoredNames?: string[];
  departmentNames: string[];
  userNames: string[];
  unavailableCount: number;
}
export interface UserList {
  items: AccessUser[];
  total: number;
  page: number;
  pageCount: number;
  pageSize: number;
}
