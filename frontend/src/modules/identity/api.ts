import { http } from "../../shared/api/http";
import type { AccessOverview, FeishuOutcome, LoginOptions, SessionInfo, SyncRun } from "./types";
import type { RolePageOverview, RolePages, UserAccessDetail, UserAccessPreview } from "./types";
import type {
  DirectoryMembers,
  DirectoryPlan,
  DirectoryPreview,
  DirectorySelection,
  UserList,
} from "./types";

export const getSession = () => http<SessionInfo>("/session");
export const getLoginOptions = () => http<LoginOptions>("/session/options");
export const login = (username: string, password: string, newPassword?: string, confirmation?: string) =>
  http<{ authenticated: boolean }>("/session", "POST", { username, password, newPassword, confirmation });
export const logout = () => http<{ authenticated: boolean }>("/session", "DELETE");

// 飞书登录：后端登记一次性 state 并返回授权地址，浏览器整页跳转到飞书
export const startFeishuLogin = (returnTo: string) =>
  http<{ url: string }>("/session/feishu/start", "POST", { returnTo });
export const getFeishuOutcome = () => http<FeishuOutcome>("/session/feishu/outcome");

// 人员与权限（由后端按角色的页面授权校验）
export const getAccess = () => http<AccessOverview>("/identity/access");
export const getRolePages = () => http<RolePageOverview>("/identity/role-pages");
export const saveRolePages = (role: string, pages: string[], revision: number) =>
  http<RolePages>(`/identity/role-pages/${encodeURIComponent(role)}`, "PUT", { pages, revision });
export const getUserAccess = async (id: number) => {
  const detail = await http<UserAccessDetail>(`/identity/users/${id}/access`);
  if (!detail.business) throw new Error("成员配置接口尚未更新，请重启后端后重新读取");
  return detail;
};
export const previewUserAccess = (
  id: number,
  roles: string[],
  customRoles: boolean,
  accessLines?: string[],
) =>
  http<UserAccessPreview>(`/identity/users/${id}/access-preview`, "POST", {
    roles,
    customRoles,
    accessLines,
  });
export const saveDepartmentRoles = (departmentId: number, roles: string[]) =>
  http<{ saved: boolean }>(`/identity/departments/${departmentId}/roles`, "PUT", { roles });
export const deleteUser = async (id: number, requestId: string) => {
  const result = await http<{ deleted: boolean }>(`/identity/users/${id}/delete`, "POST", { requestId });
  if (result.deleted !== true) throw new Error("未收到删除确认，请刷新成员列表核实");
};

export const previewDirectory = () => http<DirectoryPreview>("/identity/directory/previews", "POST", {});
export const queryDirectoryMembers = (
  id: string,
  selection: DirectorySelection,
  departmentId: string,
  query: string,
  page: number,
) =>
  http<DirectoryMembers>(`/identity/directory/previews/${id}/members`, "POST", {
    ...selection,
    departmentId,
    query,
    page,
  });
export const planDirectory = (id: string, selection: DirectorySelection) =>
  http<DirectoryPlan>(`/identity/directory/previews/${id}/plan`, "POST", selection);
export const confirmDirectory = (id: string, selection: DirectorySelection) =>
  http<{ run: SyncRun; userIds: number[] }>(`/identity/directory/previews/${id}/sync`, "POST", selection);
export const queryAccessUsers = (
  query: string,
  departmentId: string,
  page: number,
  directoryGroup?: string,
) =>
  http<UserList>(
    `/identity/users?${new URLSearchParams({ query, page: String(page), ...(departmentId ? { department_id: departmentId } : {}), ...(directoryGroup ? { directory_group: directoryGroup } : {}) })}`,
  );
export const saveUserAccess = (
  id: number,
  roles: string[],
  customRoles: boolean,
  enabled: boolean,
  version?: string,
  business?: { businessLines: ("trade" | "ecommerce")[]; revision: number },
  accessLines?: string[],
  accessRevision?: number,
) =>
  http<{ saved: boolean }>(`/identity/users/${id}/access`, "PUT", {
    roles,
    customRoles,
    enabled,
    ...(version ? { version } : {}),
    ...(business ? { business } : {}),
    accessLines,
    accessRevision,
  });

interface LocalAccountSaved {
  id: number;
  username: string;
}

interface LocalAccountPassword {
  password: string;
  confirmation: string;
}

export const createLocalAccount = (
  body: LocalAccountPassword & {
    name: string;
    username: string;
    role: string;
    accessLines: string[];
  },
) => http<LocalAccountSaved>("/identity/local-accounts", "POST", body);
export const resetLocalPassword = (id: number, body: LocalAccountPassword & { revision: number }) =>
  http<LocalAccountSaved>(`/identity/local-accounts/${id}/reset-password`, "POST", body);
