import { http } from "../../../shared/api/http";
import type { TaskUploadScope } from "../../../shared/api/task-upload-scope";
import type { UploadBatch } from "../types/signed-upload";
import type { SignedContract } from "../types/task";

export function revokeSignedContract(contract: SignedContract, requestId: string) {
  const path = `/tasks/${encodeURIComponent(contract.taskId)}/signed-contracts/${encodeURIComponent(contract.orderId)}/revoke`;
  return http<{ contractId: string; message: string }>(path, "POST", {
    contractId: contract.contractId,
    requestId,
  });
}

const root = "/tasks/signed-contracts/upload-jobs";
const batch = (id: string) => `${root}/${encodeURIComponent(id)}`;
export const getSignedUpload = (id: string) => http<UploadBatch>(batch(id));
export const createSignedUpload = (
  requestId: string,
  files: { filename: string; size: number }[],
  taskScope?: TaskUploadScope,
) => http<UploadBatch>(root, "POST", { requestId, files, taskScope });
export const uploadSignedChunk = (id: string, fileId: string, offset: number, content: string) =>
  http<UploadBatch>(`${batch(id)}/files/${encodeURIComponent(fileId)}/chunks`, "POST", { offset, content });
export const retrySignedUpload = (id: string, fileId: string, orderNo: string) =>
  http<UploadBatch>(`${batch(id)}/files/${encodeURIComponent(fileId)}/retry`, "POST", { orderNo });
