import { useEffect, useState } from "react";
import { queryCustomsTitles } from "./customs-api";
import type { SearchSelectOption } from "../../shared/components/ui";

export function useCustomsTitles() {
  const [search, setSearch] = useState("");
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ options: SearchSelectOption[]; loading: boolean; error: string }>({
    options: [],
    loading: true,
    error: "",
  });
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      void queryCustomsTitles(search, controller.signal)
        .then((result) => {
          if (!controller.signal.aborted)
            setState({
              options: result.items.map((item) => ({ value: item.id, label: `${item.name}（${item.id}）` })),
              loading: false,
              error: "",
            });
        })
        .catch((error: unknown) => {
          if (!controller.signal.aborted)
            setState({
              options: [],
              loading: false,
              error: error instanceof Error ? error.message : "抬头读取失败，请重试",
            });
        });
    }, 250);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [search, revision]);
  return {
    ...state,
    onSearch: (value: string) => {
      if (value !== search) {
        setState({ options: [], loading: true, error: "" });
        setSearch(value);
      }
    },
    onRetry: () => {
      setState({ options: [], loading: true, error: "" });
      setRevision((value) => value + 1);
    },
  };
}
