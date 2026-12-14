import { http } from "../../../shared/api/http";
import { readImportFile } from "../../../shared/api/import-file";

const endpoint = "/source/contract-stamps";

export interface ContractStamp {
  title: string;
  revision: number;
  updated_at: string;
}

export const listContractStamps = (signal: AbortSignal) =>
  http<{ items: ContractStamp[] }>(endpoint, "GET", undefined, signal);

export function contractStampImage(stamp: ContractStamp) {
  const query = new URLSearchParams({ title: stamp.title, v: String(stamp.revision) });
  return `/api${endpoint}/image?${query}`;
}

export async function saveContractStamp(title: string, revision: number, file: File) {
  const { content } = await readImportFile(file);
  return http<ContractStamp>(endpoint, "POST", { title, revision, content });
}
