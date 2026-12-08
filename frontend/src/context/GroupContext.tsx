import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { ApiError } from "../api/client";
import type { Group } from "../api/types";
import { useAsync } from "../hooks/useAsync";
import { readStoredGroupId, storeGroupId } from "../lib/storage";

interface GroupContextValue {
  groups: Group[];
  group: Group | null;
  groupId: string | null;
  setGroupId: (groupId: string | null) => void;
  loading: boolean;
  error: ApiError | null;
  reload: () => void;
}

const GroupContext = createContext<GroupContextValue | null>(null);

export function GroupProvider({ children }: { children: ReactNode }) {
  const [storedId, setStoredId] = useState<string | null>(() => readStoredGroupId());
  const { data, error, loading, reload } = useAsync(() => api.groups(), []);
  const [groups, setGroups] = useState<Group[]>([]);

  useEffect(() => {
    if (data) setGroups(data);
  }, [data]);

  const group = useMemo(
    () => groups.find((item) => item.id === storedId) ?? null,
    [groups, storedId],
  );

  const setGroupId = useCallback((nextId: string | null) => {
    setStoredId(nextId);
    storeGroupId(nextId);
  }, []);

  // Ссылка вида /calendar?group=261-338 (или ?group=group_261_338) открывает
  // расписание нужной группы и запоминает выбор — удобно делиться ссылкой.
  // Применяется один раз, чтобы не перебивать последующий выбор пользователя.
  const appliedUrlRef = useRef(false);
  useEffect(() => {
    if (appliedUrlRef.current || groups.length === 0) return;
    appliedUrlRef.current = true;
    const requested = new URLSearchParams(window.location.search).get("group");
    if (!requested) return;
    const found = groups.find((item) => item.id === requested || item.code === requested);
    if (found) {
      setStoredId(found.id);
      storeGroupId(found.id);
    }
  }, [groups]);

  const value = useMemo<GroupContextValue>(
    () => ({
      groups,
      group,
      groupId: group?.id ?? null,
      setGroupId,
      loading,
      error,
      reload,
    }),
    [groups, group, setGroupId, loading, error, reload],
  );

  return <GroupContext.Provider value={value}>{children}</GroupContext.Provider>;
}

export function useGroups(): GroupContextValue {
  const context = useContext(GroupContext);
  if (!context) throw new Error("useGroups должен использоваться внутри GroupProvider");
  return context;
}
