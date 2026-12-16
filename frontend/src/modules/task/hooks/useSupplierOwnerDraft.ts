import { useState } from "react";
import type { ConfigurationDetail, ConfigurationOwner } from "../types/supplier-configuration";
import type { OwnerItem } from "../types/supplier-owner";

function configured(owner: OwnerItem) {
  return !!owner.current || owner.scheduled.some((row) => row.enabled !== false);
}

export function useSupplierOwnerDraft(detail: ConfigurationDetail) {
  const [title, setTitle] = useState(() => {
    const defaultOwner = detail.owners.find((row) => !row.purchaseTitle);
    return defaultOwner?.current
      ? ""
      : (detail.owners.find((row) => row.purchaseTitle && configured(row))?.purchaseTitle ?? "");
  });
  const [members, setMembers] = useState<Record<string, string>>({});
  const [scopes, setScopes] = useState<Record<string, boolean>>({});
  const [effectiveDate, setDate] = useState(detail.options.today);
  const [reason, setReason] = useState("");

  const owner = detail.owners.find((row) => (row.purchaseTitle ?? "") === title);
  const memberId = members[title] ?? owner?.current?.memberId ?? "";
  const memberName =
    owner?.current?.memberId === memberId
      ? owner.current.memberName
      : detail.options.members.find((member) => String(member.id) === memberId)?.name;
  const visible = detail.owners.filter(
    (row) => !row.purchaseTitle || (scopes[row.purchaseTitle] ?? configured(row)),
  );
  const availableTitles = detail.owners.flatMap((row) =>
    row.purchaseTitle && !visible.includes(row) ? [row.purchaseTitle] : [],
  );
  const removedTitles = detail.owners.flatMap((row) =>
    row.purchaseTitle && scopes[row.purchaseTitle] === false && configured(row) ? [row.purchaseTitle] : [],
  );
  const missingMember = visible.some(
    (row) =>
      row.purchaseTitle &&
      scopes[row.purchaseTitle] === true &&
      !configured(row) &&
      !members[row.purchaseTitle],
  );

  function setMember(value: string) {
    setMembers((current) => ({ ...current, [title]: value }));
  }

  function changeTitle(nextTitle: string, replace: boolean) {
    setScopes((current) => ({ ...current, ...(replace ? { [title]: false } : {}), [nextTitle]: true }));
    if (replace) setMembers((current) => ({ ...current, [nextTitle]: memberId }));
    setTitle(nextTitle);
  }

  function removeTitle() {
    setScopes((current) => ({ ...current, [title]: false }));
    setTitle("");
  }

  function changes(): ConfigurationOwner[] {
    return detail.owners.flatMap<ConfigurationOwner>((row) => {
      const scope = row.purchaseTitle ?? "";
      const value = members[scope];
      const change = {
        purchaseTitle: row.purchaseTitle ?? null,
        revision: row.revision,
        effectiveDate,
        reason,
      };
      if (scopes[scope] === false) return configured(row) ? [{ ...change, memberId: null }] : [];
      return value && value !== row.current?.memberId ? [{ ...change, memberId: Number(value) }] : [];
    });
  }

  return {
    title,
    setTitle,
    memberId,
    memberName,
    setMember,
    owner,
    visible,
    availableTitles,
    removedTitles,
    missingMember,
    changeTitle,
    removeTitle,
    effectiveDate,
    setDate,
    reason,
    setReason,
    changes,
  };
}
