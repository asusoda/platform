// The member page of Godfather: the member's pods, next sessions and recent connections, after Discord sign-in.
import { useParams, useSearchParams } from 'react-router';
import { AuthFrame } from '../../components/auth-frame';
import { Card, ErrorAbove, ErrorNote, SkeletonRows } from '../../components/ui';
import { ApiError } from '../../lib/api';
import { memberLoginUrl } from '../member-store/shared';
import { ConnectCard, ConnectionsCard, PodsCard, SessionsCard } from './cards';
import { useMemberGodfather } from './use-member-godfather';

export function MemberGodfatherPage() {
  const prefix = useParams().prefix ?? '';
  const signInError = useSearchParams()[0].get('error');
  const orgName = useMemberGodfather(prefix).data?.organization.name;
  return (
    <AuthFrame width="max-w-3xl">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight">My pods</h1>
          <p className="mt-1 text-sm text-pretty text-muted">{orgName ? `${orgName} ` : ''}Godfather pods you can connect to.</p>
        </div>
      </div>
      <ErrorAbove error={signInError} />
      <PageBody prefix={prefix} />
    </AuthFrame>
  );
}

function PageBody({ prefix }: { prefix: string }) {
  const { data, error, isLoading } = useMemberGodfather(prefix);
  if (isLoading) {
    return (
      <Card>
        <SkeletonRows rows={3} />
      </Card>
    );
  }
  if (error instanceof ApiError && error.status === 401) return <SignInCard prefix={prefix} />;
  if (error || !data) return <ErrorNote error={error} />;
  return (
    <div className="space-y-6">
      <PodsCard pods={data.pods} />
      <SessionsCard sessions={data.sessions} />
      <ConnectionsCard connections={data.connections} />
      <ConnectCard prefix={prefix} install={data.cli.install} />
    </div>
  );
}

function SignInCard({ prefix }: { prefix: string }) {
  return (
    <Card className="p-6">
      <p className="text-sm text-pretty text-muted">Sign in with the Discord account that is in the org's server.</p>
      <a
        href={memberLoginUrl(prefix, 'godfather')}
        className="mt-4 inline-flex h-9 items-center rounded-lg bg-fg px-3 text-sm font-medium text-bg hover:opacity-90"
      >
        Sign in with Discord
      </a>
    </Card>
  );
}
