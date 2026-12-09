import { useSearchParams } from "react-router";

export type SupplierBusinessLine = "all" | "trade" | "ecommerce";

export function useSupplierBusinessLine() {
  const [params] = useSearchParams();
  const businessLine: SupplierBusinessLine =
    params.get("businessLine") === "ecommerce"
      ? "ecommerce"
      : params.get("businessLine") === "trade"
        ? "trade"
        : "all";
  return businessLine;
}
