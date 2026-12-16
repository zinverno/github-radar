import { createContext } from "react";

export const DeploymentContext = createContext<"local" | "public" | null>(null);

export const CatalogEnabled = createContext(false);
export const CatalogOnly = createContext(false);
