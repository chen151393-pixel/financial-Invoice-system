import { useLocation, useNavigate } from "react-router";
import { BusinessLineFilter, PageHeaderControls } from "../../../shared/components/ui";
import { useSupplierBusinessLine } from "../hooks/useSupplierBusinessLine";

export function SupplierScope({ disabled = false }: { disabled?: boolean }) {
  const navigate = useNavigate();
  const location = useLocation();
  const businessLine = useSupplierBusinessLine();
  return (
    <PageHeaderControls>
      <BusinessLineFilter
        value={businessLine}
        disabled={disabled}
        onChange={(value) =>
          void navigate(`${location.pathname}?${new URLSearchParams({ businessLine: value })}`)
        }
      />
    </PageHeaderControls>
  );
}
