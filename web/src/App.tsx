import { lazy, Suspense, useContext, type ReactNode } from "react";
import { Navigate, Route, Routes, useSearchParams } from "react-router-dom";

import { CatalogEnabled } from "./lib/deployment";
import { useI18n } from "./lib/language";
import { Layout } from "./components/Layout";
import { LocalOnly } from "./components/LocalOnly";
import { AiPage } from "./pages/AiPage";
import { BridgesPage } from "./pages/BridgesPage";
import { DeveloperDetailPage } from "./pages/DeveloperDetailPage";
import { DevelopersPage } from "./pages/DevelopersPage";
import { EcosystemPage } from "./pages/EcosystemPage";
import { ExplorePage } from "./pages/ExplorePage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RepositoriesPage } from "./pages/RepositoriesPage";
import { RepositoryDetailPage } from "./pages/RepositoryDetailPage";
import { TopicDetailPage } from "./pages/TopicDetailPage";
import { TopicsPage } from "./pages/TopicsPage";
import { WorkspaceLayout } from "./pages/WorkspaceLayout";
import { WorkspacePage } from "./pages/WorkspacePage";

const Wrapped = lazy(() => import("./wrapped/Wrapped"));

const Catalog = lazy(() => import("./pages/Catalog"));

function Archive({ children }: { children: ReactNode }) {
  const { ru } = useI18n();
  const enabled = useContext(CatalogEnabled);
  return <>
    {enabled && <p className="muted">{ru ? "Архив Radar · срез GitHub R09 за 13 декабря 2026 г. UTC" : "Radar archive · GitHub R09 snapshot, 13 December 2026 UTC"}</p>}
    {children}
  </>;
}

function Edition({ page, children }: { page: "home" | "map" | "projects" | "pairs" | "report"; children?: ReactNode }) {
  const available = useContext(CatalogEnabled);
  const [params] = useSearchParams();
  const legacyFilters = ["filter", "view", "sort", "order", "trend", "minStars", "maxStars", "archived", "fork"];
  const legacy = params.has("legacy") || params.has("focusType") ||
    (page === "pairs" && (params.has("a") || params.has("b"))) ||
    (page === "projects" && legacyFilters.some(key => params.has(key)));
  if (!available || (children && legacy)) {
    return children ? <Archive>{children}</Archive> : <NotFoundPage />;
  }
  return <Suspense fallback={<p aria-busy="true">Radar…</p>}><Catalog page={page} /></Suspense>;
}

export function App() {
  return (
    <Routes>
      {["2026", "wrapped/2026/*"].map(path => (
        <Route key={path} path={path} element={<Suspense fallback={<p>Radar Wrapped 2026…</p>}><Wrapped /></Suspense>} />
      ))}
      <Route element={<Layout />}>
        <Route index element={<Edition page="home"><ExplorePage /></Edition>} />
        <Route path="repositories" element={<Edition page="projects"><RepositoriesPage /></Edition>} />
        <Route path="repositories/:owner/:name" element={<Archive><RepositoryDetailPage /></Archive>} />
        <Route path="topics" element={<Archive><TopicsPage /></Archive>} />
        <Route path="topics/:name" element={<Archive><TopicDetailPage /></Archive>} />
        <Route path="developers" element={<Archive><DevelopersPage /></Archive>} />
        <Route path="developers/:login" element={<Archive><DeveloperDetailPage /></Archive>} />
        <Route path="ecosystem" element={<Edition page="map"><EcosystemPage /></Edition>} />
        <Route path="bridges" element={<Edition page="pairs"><BridgesPage /></Edition>} />
        <Route path="bridges/cross-topic" element={<Edition page="pairs"><BridgesPage /></Edition>} />
        <Route path="statistics/2026" element={<Edition page="report" />} />
        <Route path="ai" element={<LocalOnly><AiPage /></LocalOnly>} />
        <Route path="workspace" element={<LocalOnly><WorkspaceLayout /></LocalOnly>}>
          <Route index element={<Navigate to="developers" replace />} />
          <Route path="developers" element={<WorkspacePage key="developers" kind="developers" />} />
          <Route path="repositories" element={<WorkspacePage key="repositories" kind="repositories" />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
