import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type CSSProperties,
  type RefObject,
} from "react";
import { Button } from "../Button";
import { Icon } from "./Icon";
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
  emptyMessage = "没有符合条件的选项",
  onRetry,
  labelHidden = false,
  overlay = false,
  showToggle = false,
  preserveValueOnSearch = false,
  form,
  controlRef,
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
  emptyMessage?: string;
  onRetry?: () => void;
  labelHidden?: boolean;
  overlay?: boolean;
  showToggle?: boolean;
  preserveValueOnSearch?: boolean;
  form?: string;
  controlRef?: RefObject<HTMLInputElement | null>;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [active, setActive] = useState(-1);
  const activeRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState<CSSProperties>({});
  useEffect(() => {
    const menu = dropdownRef.current;
    if (!overlay || !open || disabled || !menu) return;
    function place() {
      const rect = inputRef.current?.getBoundingClientRect();
      if (!rect) return;
      const below = window.innerHeight - rect.bottom - 12;
      const available = below >= 140 ? below : rect.top - 12;
      const maxHeight = Math.min(240, Math.max(80, available));
      setPosition({
        left: Math.max(8, Math.min(rect.left, window.innerWidth - rect.width - 8)),
        top: below >= 140 ? rect.bottom + 4 : Math.max(8, rect.top - maxHeight - 4),
        width: Math.min(rect.width, window.innerWidth - 16),
        maxHeight,
      });
    }
    // 原生顶层浮层让表格中的候选不被横向滚动容器裁切；保持在当前模态窗口内。
    menu.showPopover();
    place();
    const sizeObserver = new ResizeObserver(place);
    if (inputRef.current) sizeObserver.observe(inputRef.current);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      sizeObserver.disconnect();
      if (menu.isConnected && menu.matches(":popover-open")) menu.hidePopover();
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [overlay, open, disabled]);
  useEffect(() => {
    if (open) activeRef.current?.scrollIntoView({ block: "nearest" });
  }, [open, active]);
  function openOptions() {
    setOpen(true);
    setSearch("");
    setActive(-1);
    onSearch("");
  }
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
      if (!open) {
        openOptions();
        return;
      }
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
      <label htmlFor={id} className={labelHidden ? "ui-sr-only" : undefined}>
        {label}
      </label>
      <div className="ui-search-select__control">
        <div className="ui-search-select__input" data-toggle={showToggle || undefined}>
          <input
            id={id}
            form={form}
            ref={(element) => {
              inputRef.current = element;
              if (controlRef) controlRef.current = element;
            }}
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
              if (!open) openOptions();
            }}
            onClick={() => {
              if (showToggle && !open) openOptions();
            }}
            onChange={(event) => {
              setOpen(true);
              setSearch(event.target.value);
              setActive(-1);
              if (!preserveValueOnSearch) onChange(null);
              onSearch(event.target.value);
            }}
            onKeyDown={keyDown}
          />
          {showToggle && (
            <Button
              size="sm"
              variant="ghost"
              className="ui-search-select__toggle"
              disabled={disabled}
              aria-label={`${open ? "收起" : "展开"}${label}选项`}
              aria-expanded={open}
              aria-controls={open ? `${id}-options` : undefined}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                if (open) {
                  setOpen(false);
                } else {
                  openOptions();
                  inputRef.current?.focus();
                }
              }}
            >
              <Icon name="chevronRight" />
            </Button>
          )}
        </div>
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
        <div
          ref={dropdownRef}
          className="ui-search-select__dropdown"
          popover={overlay ? "manual" : undefined}
          data-overlay={overlay || undefined}
          style={overlay ? position : undefined}
        >
          <div id={`${id}-status`} className="ui-search-select__status" role="status">
            {loading ? "正在读取选项…" : error || (!options.length ? emptyMessage : "请选择一项")}
            {error && onRetry && (
              <Button
                size="sm"
                onClick={() => {
                  inputRef.current?.focus();
                  onRetry();
                }}
              >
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
