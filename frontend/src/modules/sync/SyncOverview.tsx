import { SyncHealthGrid } from "./components/SyncHealthGrid";
import { SyncRecords } from "./components/SyncRecords";
import { SyncSourceCards } from "./components/SyncSourceCards";
import { useSyncRecords } from "./hooks/useSyncRecords";
import { useLogisticsQuery } from "./hooks/useLogisticsQuery";
import { logisticsConfiguration } from "./api/logistics-api";
import "./components/sync-background.css";
import "./components/sync-layout.css";

export function SyncOverview() {
  const records = useSyncRecords();
  const logistics = useLogisticsQuery("logistics-overview", logisticsConfiguration);
  return (
    <>
      <SyncSourceCards
        plan={records.plans?.lemon ?? null}
        nsPlan={records.plans?.ns ?? null}
        logistics={logistics.data}
      />
      <SyncHealthGrid />
      <SyncRecords state={records} />
    </>
  );
}
