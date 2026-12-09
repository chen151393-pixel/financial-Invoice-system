import { Navigate, useSearchParams } from "react-router";
import { paths } from "./paths";

export function SupplierOwnersRedirect() {
  const [params] = useSearchParams();
  const next = new URLSearchParams({
    businessLine: params.get("businessLine") === "ecommerce" ? "ecommerce" : "trade",
  });
  const fields: Record<string, string> = {
    supplierName: "supplierName",
    page: "page",
    pageSize: "pageSize",
  };
  for (const [key, target] of Object.entries(fields)) {
    const value = params.get(key);
    if (value) next.set(target, value);
  }
  const status = params.get("status");
  if (status === "assigned" || status === "unassigned") next.set("status", status);
  return <Navigate replace to={`${paths.supplierGroups}?${next}`} />;
}
