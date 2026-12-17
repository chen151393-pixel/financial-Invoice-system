import { Navigate, useSearchParams } from "react-router";
import { paths } from "./paths";

export function SupplierOwnersRedirect() {
  const [params] = useSearchParams();
  const next = new URLSearchParams({
    businessLine: params.get("businessLine") === "ecommerce" ? "ecommerce" : "trade",
  });
  for (const key of ["supplierName", "page", "pageSize"]) {
    const value = params.get(key);
    if (value) next.set(key, value);
  }
  const status = params.get("status");
  if (status === "assigned" || status === "unassigned") next.set("status", status);
  return <Navigate replace to={`${paths.supplierGroups}?${next}`} />;
}
