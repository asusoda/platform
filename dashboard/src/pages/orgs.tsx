// The orgs of the signed-in officer. An officer with one org goes straight to it; the superadmin also gets the
// Superadmin entry, so the list stays.
import { ArrowRight, Building2, LogOut } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link, Navigate } from 'react-router';
import { AuthFrame } from '../components/auth-frame';
import { OrgMark } from '../components/org-mark';
import { ADMIN_PATH, AdminMark } from '../components/shell/admin-mark';
import { Button, Card, EmptyState, ErrorNote, ListBody, Mono } from '../components/ui';
import { useOrganizations } from '../lib/org';
import { useSuperadmin } from '../lib/queries';
import { useSignOut } from '../lib/query-client';

export function OrganizationsPage() {
  const { data: orgs, isLoading, error } = useOrganizations();
  const superadmin = useSuperadmin();
  const signOut = useSignOut();
  const isOfficerOnly = !superadmin.isLoading && !superadmin.data;
  if (orgs?.length === 1 && isOfficerOnly) return <Navigate to={`/${orgs[0].prefix}`} replace />;
  return (
    <AuthFrame width="max-w-md">
      <h1 className="text-xl font-semibold tracking-tight">Choose an org</h1>
      <p className="mt-1.5 text-sm text-muted">The orgs where you have the officer role.</p>
      {error ? (
        <div className="mt-6">
          <ErrorNote error={error} />
        </div>
      ) : null}
      {superadmin.data ? (
        <Card className="mt-6 shadow-xs">
          <Choice
            to={ADMIN_PATH}
            mark={<AdminMark className="size-8" />}
            name="Superadmin"
            sub={<span className="block text-xs text-muted">Every org and the server</span>}
          />
        </Card>
      ) : null}
      <Card className={superadmin.data ? 'mt-3 shadow-xs' : 'mt-6 shadow-xs'}>
        <ListBody
          loading={isLoading || superadmin.isLoading}
          rows={3}
          isEmpty={!orgs?.length}
          empty={<EmptyState icon={Building2} title="No orgs yet" />}
        >
          {orgs?.map((org) => (
            <Choice
              key={org.id}
              to={`/${org.prefix}`}
              mark={<OrgMark name={org.name} className="size-8" />}
              name={org.name}
              sub={<Mono>{org.prefix}</Mono>}
            />
          ))}
        </ListBody>
      </Card>
      <div className="mt-4 flex justify-center">
        <Button variant="ghost" className="text-xs" onClick={signOut}>
          <LogOut className="size-3.5" /> Sign out
        </Button>
      </div>
    </AuthFrame>
  );
}

// One line of the list. The whole line is the link.
function Choice({ to, mark, name, sub }: { to: string; mark: ReactNode; name: string; sub: ReactNode }) {
  return (
    <Link
      to={to}
      className="group flex items-center gap-3 border-b border-line px-4 py-3 transition-colors duration-150 last:border-0 hover:bg-panel-2/60"
    >
      {mark}
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{name}</span>
        {sub}
      </span>
      <ArrowRight className="size-4 text-muted transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-fg" />
    </Link>
  );
}
