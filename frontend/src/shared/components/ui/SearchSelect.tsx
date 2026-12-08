import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Button } from "../Button";
import "./search-select.css";

export type SearchSelectOption = { value: string; label: string };

/** 可搜索单选：候选由调用方查询，不在组件内过滤业务数据。 */
export function SearchSelect({
  label,
  value,
  options,
  onChange,
  onSearch,
  loading = false,
  error = "",
  disabled = false,
  placeholder = "输入名称搜索并选择",
  onRetry,
}: {
  label: string;
  value: SearchSelectOption | null;
  options: SearchSelectOption[];
  onChange: (option: SearchSelectOption | null) => void;
  onSearch: (search: string) => void;
  loading?: boolean;
  error?: string;
  disabled?: boolean;
  placeholder?: string;
  onRetry?: () => void;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [active, setActive] = useState(-1);
  const activeRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (open) activeRef.current?.scrollIntoView({ block: "nearest" });
  }, [open, active]);
  function choose(option: SearchSelectOption) {
    onChange(option);
    inputRef.current?.focus();
    setOpen(false);
  }
  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape" && open) {
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      setActive((current) =>
        Math.max(0, Math.min(options.length - 1, current + (event.key === "ArrowDown" ? 1 : -1))),
      );
    } else if (event.key === "Enter" && open) {
      event.preventDefault();
      if (!loading && !error && options[active]) choose(options[active]);
    } else if (event.key === "Tab") setOpen(false);
  }
  return (
    <div
      className="ui-search-select"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <label htmlFor={id}>{label}</label>
      <div className="ui-search-select__control">
        <input
          id={id}
          ref={inputRef}
          role="combobox"
          autoComplete="off"
          disabled={disabled}
          aria-expanded={open}
          aria-controls={`${id}-options`}
          aria-autocomplete="list"
          aria-describedby={open ? `${id}-status` : undefined}
          aria-activedescendant={open && options[active] ? `${id}-${active}` : undefined}
          placeholder={value?.label || placeholder}
          value={open ? search : value?.label || ""}
          onFocus={() => {
            setOpen(true);
            setSearch("");
            setActive(-1);
            onSearch("");
          }}
          onChange={(event) => {
            setOpen(true);
            setSearch(event.target.value);
            setActive(-1);
            onChange(null);
            onSearch(event.target.value);
          }}
          onKeyDown={keyDown}
        />
        {value && (
          <Button
            size="sm"
            variant="ghost"
            disabled={disabled}
            aria-label={`清除${label}`}
            onClick={() => {
              onChange(null);
              setSearch("");
              onSearch("");
            }}
          >
            清除
          </Button>
        )}
      </div>
      {open && !disabled && (
        <div className="ui-search-select__dropdown">
          <div id={`${id}-status`} className="ui-search-select__status" role="status">
            {loading ? "正在读取选项…" : error || (!options.length ? "没有符合条件的选项" : "请选择一项")}
            {error && onRetry && (
              <Button size="sm" onClick={onRetry}>
                重新加载
              </Button>
            )}
          </div>
          <div id={`${id}-options`} role="listbox" aria-label={label}>
            {!loading &&
              !error &&
              options.map((option, index) => (
                <button
                  type="button"
                  role="option"
                  id={`${id}-${index}`}
                  key={option.value}
                  ref={active === index ? activeRef : undefined}
                  tabIndex={-1}
                  aria-selected={value?.value === option.value}
                  className={active === index ? "is-active" : undefined}
                  onClick={() => choose(option)}
                >
                  {option.label}
                </button>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}
