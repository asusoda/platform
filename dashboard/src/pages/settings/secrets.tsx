// The org's secrets, such as webhook URLs. A saved value is never shown again, only when it was set.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { Link } from 'react-router';
import { Badge, Button, Card, CardError, CardHeader, ErrorNote, Input, SkeletonRows } from '../../components/ui';
import { api, send } from '../../lib/api';
import { timeAgo } from '../../lib/format';
import { useIntegrations } from '../../lib/queries';
import type { SecretState } from '../../lib/types';

type Secret = SecretState & { updated_at?: string | null };

export function SecretsSection({ orgId, prefix }: { orgId: number; prefix: string }) {
  const secrets = useSecrets(orgId);
  const integrations = useIntegrations(prefix);
  // A key that an integration has a field for is saved there, so it does not show here too.
  const integrationKeys = new Set(
    (integrations.data?.integrations ?? []).flatMap((integration) => integration.fields.map((field) => field.name)),
  );
  const rows = (secrets.data?.secrets ?? []).filter((secret) => !integrationKeys.has(secret.name));
  return (
    <Card>
      <CardHeader
        title="Secrets"
        hint={
          <>
            Webhook URLs and app values. Service keys are on{' '}
            <Link to={`/${prefix}/explore?tab=integrations`} className="underline underline-offset-2 hover:text-fg">
              Integrations
            </Link>
            .
          </>
        }
      />
      {secrets.data && !secrets.data.configured ? (
        <CardError error="SECRETS_KEY is not set on the server, so secrets cannot be saved." />
      ) : null}
      {secrets.error ? <CardError error={secrets.error} /> : null}
      {secrets.isLoading ? <SkeletonRows rows={3} /> : null}
      {rows.map((secret) => (
        <SecretRow key={secret.name} orgId={orgId} secret={secret} />
      ))}
    </Card>
  );
}

function SecretRow({ orgId, secret }: { orgId: number; secret: Secret }) {
  const [value, setValue] = useState('');
  const save = useSaveSecret(orgId, secret, () => setValue(''));
  const remove = useRemoveSecret(orgId, secret);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(value);
  };
  return (
    <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 last:border-0">
      <div className="min-w-0 flex-1 basis-56">
        <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
          {secret.name}
          <Badge tone={secret.set ? 'ok' : 'muted'}>{secret.set ? `set ${timeAgo(secret.updated_at)}` : 'not set'}</Badge>
        </div>
        <div className="mt-1 text-xs text-muted">{secret.description}</div>
      </div>
      <form className="flex w-full gap-2 sm:w-auto" onSubmit={submit}>
        <Input
          type="password"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="New value"
          className="min-w-0 sm:w-48"
          aria-label={`New value for ${secret.name}`}
        />
        <Button disabled={!value || save.isPending}>Save</Button>
        {secret.set ? (
          <Button type="button" variant="danger" onClick={() => remove.mutate()}>
            Remove
          </Button>
        ) : null}
      </form>
      {save.error ? (
        <div className="w-full">
          <ErrorNote error={save.error} />
        </div>
      ) : null}
    </div>
  );
}

const secretsPath = (orgId: number) => `/api/organizations/${orgId}/secrets`;
const secretsKey = (orgId: number) => ['secrets', orgId];

function useSecrets(orgId: number) {
  return useQuery({
    queryKey: secretsKey(orgId),
    queryFn: () => api<{ configured: boolean; secrets: Secret[] }>(secretsPath(orgId)),
  });
}

function useSaveSecret(orgId: number, secret: Secret, onSaved: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (value: string) => send(`${secretsPath(orgId)}/${secret.name}`, 'PUT', { value }),
    onSuccess: () => {
      onSaved();
      client.invalidateQueries({ queryKey: secretsKey(orgId) });
    },
  });
}

function useRemoveSecret(orgId: number, secret: Secret) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send(`${secretsPath(orgId)}/${secret.name}`, 'DELETE'),
    onSuccess: () => client.invalidateQueries({ queryKey: secretsKey(orgId) }),
  });
}
