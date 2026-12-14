import { useEffect, useState } from "react";
import { searchOwnerMembers } from "../api/supplier-owner";
import type { SearchSelectOption } from "../../../shared/components/ui";

export function useSupplierMembers(enabled: boolean, businessLine: string) {
  const [query, setQuery] = useState("");
  const [revision, setRevision] = useState(0);
  const key = JSON.stringify([businessLine, query, revision]);
  const [state, setState] = useState<{ options: SearchSelectOption[]; key: string; error: string }>({
    options: [],
    key: "",
    error: "",
  });
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      void searchOwnerMembers(query, controller.signal, businessLine)
        .then((result) => {
          if (!controller.signal.aborted)
            setState({
              options: result.items.map((item) => ({ value: String(item.id), label: item.name })),
              key,
              error: "",
            });
        })
        .catch((error: unknown) => {
          if (!controller.signal.aborted)
            setState({
              options: [],
              key,
              error: error instanceof Error ? error.message : "采购人员读取失败，请重试",
            });
        });
    }, 250);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [query, revision, enabled, key, businessLine]);
  return {
    hasQuery: query.trim().length > 0,
    options: state.key === key ? state.options : [],
    loading: enabled && state.key !== key,
    error: state.key === key ? state.error : "",
    onSearch: (value: string) => {
      if (value !== query) {
        setState({ options: [], key: "", error: "" });
        setQuery(value);
      }
    },
    onRetry: () => {
      setState({ options: [], key: "", error: "" });
      setRevision((value) => value + 1);
    },
  };
}
