/** 列表省略范围，详情只提交锚点和打开合并详情时看到的原任务编号。 */
export interface TaskUploadScope {
  taskId: string;
  memberIds?: string[];
  completed?: boolean;
}
