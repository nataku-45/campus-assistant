import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useGroups } from "../context/GroupContext";
import { ChevronDownIcon, SearchIcon } from "./icons";

/**
 * Селектор учебной группы: поиск по коду, сохранение выбора в localStorage
 * (`ca.group` = group.id). Управляется с клавиатуры.
 */
export function GroupSelect({ inline = false }: { inline?: boolean }) {
  const { groups, group, setGroupId, loading, error } = useGroups();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const rootRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const inputId = useId();

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return groups;
    return groups.filter((item) => item.code.toLowerCase().includes(needle));
  }, [groups, query]);

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    const onPointerDown = (event: MouseEvent) => {
      if (rootRef.current && event.target instanceof Node && !rootRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [open]);

  const choose = (groupId: string | null) => {
    setGroupId(groupId);
    setOpen(false);
    setQuery("");
    triggerRef.current?.focus();
  };

  return (
    <div className={`group-select${inline ? " group-select-inline" : ""}`} ref={rootRef} onKeyDown={(event) => {
      if (open && event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setOpen(false);
        triggerRef.current?.focus();
      }
    }}>
      <button
        ref={triggerRef}
        type="button"
        className={inline ? "btn btn-primary" : "group-select-trigger"}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={inline ? "Добавить учебную группу"
          : group ? `Учебная группа ${group.code}. Изменить группу` : "Выбрать учебную группу"}
        onClick={() => setOpen((value) => !value)}
      >
        {inline ? "Выбрать группу" : <span style={{ minWidth: 0, textAlign: "left" }}>
          <span className="group-select-caption">Группа</span>
          <span className={`group-select-value${group ? "" : " is-empty"}`}>
            {loading ? "Загрузка…" : (group?.code ?? "не выбрана")}
          </span>
        </span>}
        <span className="group-select-chevron">
          <ChevronDownIcon size={16} />
        </span>
      </button>

      {open ? (
        <div className="group-popover">
          <label className="visually-hidden" htmlFor={inputId}>
            Поиск группы по коду
          </label>
          <div style={{ position: "relative" }}>
            <SearchIcon
              size={15}
              style={{ position: "absolute", left: 10, top: 11, color: "var(--text-dim)" }}
            />
            <input
              id={inputId}
              ref={inputRef}
              className="input"
              style={{ paddingLeft: 32 }}
              placeholder="Поиск по коду, например 261"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  if (filtered[0]) choose(filtered[0].id);
                }
              }}
            />
          </div>

          <div className="group-list" role="listbox" aria-label="Учебные группы">
            {filtered.map((item) => (
              <button
                key={item.id}
                type="button"
                role="option"
                aria-selected={item.id === group?.id}
                className="group-option"
                onClick={() => choose(item.id)}
              >
                <span>{item.code}</span>
                {item.id === group?.id ? <span aria-hidden="true">✓</span> : null}
              </button>
            ))}
            {filtered.length === 0 ? (
              <p className="group-empty">
                {error ? "Не удалось загрузить список групп" : "Группа не найдена"}
              </p>
            ) : null}
            <button
              type="button"
              className="group-option group-option-clear"
              onClick={() => choose(null)}
            >
              Без группы
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
