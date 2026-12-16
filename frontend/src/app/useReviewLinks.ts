import { useSession } from "../modules/identity/session-context";
import { ecommerceDeclarationPath, customsDeclarationPath, financeDeclarationPath, taskPath } from "./paths";

export function useReviewLinks() {
  const { user } = useSession();
  const pages = user?.pages;
  return {
    canImportCustoms: Boolean(user?.canImportCustoms),
    ecommerceFinance: pages?.includes("ecommerce-finance") ? ecommerceDeclarationPath : undefined,
    finance: pages?.includes("finance") ? financeDeclarationPath : undefined,
    customs: pages?.includes("customs-match") ? customsDeclarationPath : undefined,
    task: pages?.includes("invoice-followup") ? taskPath : undefined,
  };
}
