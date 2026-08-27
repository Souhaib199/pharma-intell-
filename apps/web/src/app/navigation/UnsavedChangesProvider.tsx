import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useBlocker } from "react-router-dom";

type UnsavedContextValue = {
  register: (id: string, dirty: boolean) => void;
  unregister: (id: string) => void;
  confirmDiscard: () => boolean;
  dirty: boolean;
};
const UnsavedContext = createContext<UnsavedContextValue | null>(null);

export function UnsavedChangesProvider({ children }: { children: ReactNode }) {
  const dirtyForms = useRef(new Set<string>());
  const [dirty, setDirty] = useState(false);
  const register = useCallback((id: string, isDirty: boolean) => {
    if (isDirty) dirtyForms.current.add(id); else dirtyForms.current.delete(id);
    setDirty(dirtyForms.current.size > 0);
  }, []);
  const unregister = useCallback((id: string) => {
    dirtyForms.current.delete(id);
    setDirty(dirtyForms.current.size > 0);
  }, []);
  const confirmDiscard = useCallback(() => !dirty || window.confirm("You have unsaved changes. Discard them?"), [dirty]);
  useEffect(() => {
    if (!dirty) return;
    const beforeUnload = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", beforeUnload);
    return () => window.removeEventListener("beforeunload", beforeUnload);
  }, [dirty]);

  const value = useMemo(() => ({ register, unregister, confirmDiscard, dirty }), [confirmDiscard, dirty, register, unregister]);
  return <UnsavedContext.Provider value={value}>{children}</UnsavedContext.Provider>;
}

export function NavigationBlocker() {
  const context = useContext(UnsavedContext);
  const blocker = useBlocker(context?.dirty ?? false);
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    if (window.confirm("You have unsaved changes. Leave this page?")) blocker.proceed();
    else blocker.reset();
  }, [blocker]);
  return null;
}

export function useDirtyForm(isDirty: boolean) {
  const context = useContext(UnsavedContext);
  const id = useRef(`dirty-form-${Math.random().toString(36).slice(2)}`).current;
  useEffect(() => {
    context?.register(id, isDirty);
    return () => context?.unregister(id);
  }, [context, id, isDirty]);
  return { confirmDiscard: context?.confirmDiscard ?? (() => true), markClean: () => context?.register(id, false) };
}
