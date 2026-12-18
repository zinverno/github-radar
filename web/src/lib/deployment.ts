import { createContext } from "react";

export const DeploymentContext = createContext<"local" | "public" | null>(null);

export const CatalogEnabled = createContext<boolean | null>(null);
export const CatalogOnly = createContext(false);
