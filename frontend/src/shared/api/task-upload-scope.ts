/** 列表省略范围，详情只提交锚点和打开合并详情时看到的原任务编号。 */
export interface TaskUploadScope {
  taskId: string;
  memberIds?: string[];
  completed?: boolean;
}

/** 合并详情以当前成员为锚点：地址中的任务可能已被新审核版本替代，不能再作为上传依据。 */
export function taskUploadScope(id: string, memberIds: string[] = [], completed = false): TaskUploadScope {
  return memberIds.length ? { taskId: memberIds[0], memberIds, completed } : { taskId: id };
}
