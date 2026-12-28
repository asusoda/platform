// The routes. The org pages and redirects come from pages/registry.tsx, the superadmin pages from pages/admin/registry.tsx.
import type { ReactNode } from 'react';
import { Navigate, Route, Routes } from 'react-router';
import { Shell } from './components/shell/org-shell';
import { tokens } from './lib/auth';
import { ADMIN_PAGES } from './pages/admin/registry';
import { AdminShell } from './pages/admin/shell';
import { AuthCallbackPage } from './pages/auth-callback';
import { LoginPage } from './pages/login';
import { MemberGodfatherPage } from './pages/member-godfather';
import { MemberStorePage } from './pages/member-store';
import { MemberLoginPage } from './pages/member-store/login';
import { OrganizationsPage } from './pages/orgs';
import { PAGES, pageElement, REDIRECTS } from './pages/registry';

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/auth" element={<AuthCallbackPage />} />
      <Route path="/store/:prefix" element={<MemberStorePage />} />
      <Route path="/store/:prefix/login" element={<MemberLoginPage />} />
      <Route path="/godfather/:prefix" element={<MemberGodfatherPage />} />
      <Route path="/" element={<SignedIn><OrganizationsPage /></SignedIn>} />
      <Route path="/admin" element={<SignedIn><AdminShell /></SignedIn>}>
        {ADMIN_PAGES.map(({ path, page: Page }) =>
          path ? <Route key={path} path={path} element={<Page />} /> : <Route key="index" index element={<Page />} />,
        )}
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Route>
      <Route path="/:org" element={<SignedIn><Shell /></SignedIn>}>
        {PAGES.map((page) =>
          page.path ? (
            <Route key={page.path} path={page.path} element={pageElement(page)} />
          ) : (
            <Route key="index" index element={pageElement(page)} />
          ),
        )}
        {REDIRECTS.map((redirect) => (
          <Route key={redirect.path} path={redirect.path} element={<Navigate to={redirect.to} replace />} />
        ))}
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function SignedIn({ children }: { children: ReactNode }) {
  return tokens.access() ? children : <Navigate to="/login" replace />;
}
