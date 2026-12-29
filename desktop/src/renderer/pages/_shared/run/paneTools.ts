import { createContext } from "react";

/**
 * Where the Scene tab's content puts its own controls: an element in the row of the Terminal · Scene
 * tabs ({@link RunPaneTabs}), so they take no row of their own above the scene. `null` until that
 * row is mounted; `undefined` outside a tab host, where the content keeps them itself.
 */
export const PaneToolsContext = createContext<HTMLElement | null | undefined>(undefined);
