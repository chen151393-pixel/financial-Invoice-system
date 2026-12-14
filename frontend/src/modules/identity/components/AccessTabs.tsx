import { useNavigate } from "react-router";
import { paths } from "../../../app/paths";
import { Tabs } from "../../../shared/components/ui";

const destinations = { people: paths.access, roles: paths.rolePages, stamps: paths.contractStamps };

export function AccessTabs({ value }: { value: keyof typeof destinations }) {
  const navigate = useNavigate();
  return (
    <Tabs
      label="管理视图"
      items={[
        { key: "people", label: "人员授权" },
        { key: "roles", label: "角色管理" },
        { key: "stamps", label: "采购合同印章" },
      ]}
      value={value}
      onChange={(key) => void navigate(destinations[key])}
    />
  );
}
