import { lazy, Suspense } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { FavoritesProvider } from "./context/FavoritesContext";
import { GroupProvider } from "./context/GroupContext";
import { AdminDraftPage } from "./pages/admin/AdminDraftPage";
import { AdminEventPage } from "./pages/admin/AdminEventPage";
import { AdminPage } from "./pages/admin/AdminPage";
import { CalendarPage } from "./pages/CalendarPage";
import { CatalogPage } from "./pages/CatalogPage";
import { EventPage } from "./pages/EventPage";
import { FavoritesPage } from "./pages/FavoritesPage";
import { OrganizationsPage } from "./pages/OrganizationsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { DownloadPage } from "./pages/DownloadPage";

const BuildingsPage = lazy(() => import("./pages/BuildingsPage"));

function NotFoundPage() {
  return (
    <div className="page-state">
      <h1>Страница не найдена</h1>
      <p>Такого адреса нет. Возможно, ссылка устарела.</p>
      <Link className="btn btn-primary" to="/calendar">
        Открыть календарь
      </Link>
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <GroupProvider>
        <FavoritesProvider>
          <Routes>
            <Route path="/" element={<AppShell />}>
              <Route index element={<Navigate to="/calendar" replace />} />
              <Route path="calendar" element={<CalendarPage />} />
              <Route path="catalog" element={<CatalogPage />} />
              <Route path="organizations" element={<OrganizationsPage />} />
              <Route path="buildings" element={<Suspense fallback={<div className="page-state" role="status">Загружаем карту…</div>}><BuildingsPage /></Suspense>} />
              <Route path="events/:id" element={<EventPage />} />
              <Route path="favorites" element={<FavoritesPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route path="download" element={<DownloadPage />} />
              <Route path="admin" element={<AdminPage />} />
              <Route path="admin/drafts/:id" element={<AdminDraftPage />} />
              <Route path="admin/events/:id" element={<AdminEventPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </FavoritesProvider>
      </GroupProvider>
    </BrowserRouter>
  );
}
