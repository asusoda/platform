// The form that makes a token for a service: a name, the scopes and the limits. Then it shows the token once.
import { type FormEvent, useState } from 'react';
import { CopyField } from '../../../components/copy-field';
import { Button, Field, FormActions, Input } from '../../../components/ui';
import { type TokenList, useCreateToken } from '../use-tokens';
import { buildLimits, IntegrationScopes, type LimitTexts } from './integration-scopes';
import { PlatformScopes } from './platform-scopes';
import { useScopeChoice } from './use-scope-choice';

export function NewToken({ orgId, list, onDone }: { orgId: number; list: TokenList; onDone: () => void }) {
  const [name, setName] = useState('');
  const choice = useScopeChoice(list.integrations);
  const [limitTexts, setLimitTexts] = useState<LimitTexts>({});
  const create = useCreateToken(orgId);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate({ name, scopes: choice.chosen, limits: buildLimits(list.integrations, choice, limitTexts) });
  };

  if (create.data) return <CreatedToken token={create.data.token} onDone={onDone} />;
  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field label="Name" hint="The service that uses it, such as sparky-engine or a CI job.">
        <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="sparky-engine" required />
      </Field>
      <PlatformScopes list={list} choice={choice} />
      <h3 className="text-sm font-medium">Integration tools</h3>
      {list.integrations.map((integration) => (
        <IntegrationScopes
          key={integration.key}
          integration={integration}
          descriptions={list.scopes}
          choice={choice}
          limitTexts={limitTexts}
          setLimitTexts={setLimitTexts}
        />
      ))}
      <FormActions error={create.error}>
        <Button variant="primary" disabled={create.isPending || !choice.chosen.length}>
          Create token
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </FormActions>
    </form>
  );
}

function CreatedToken({ token, onDone }: { token: string; onDone: () => void }) {
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">Copy the token now. It is not shown again.</p>
      <CopyField value={token} label="New token" copyLabel="Copy token" />
      <Button onClick={onDone}>Done</Button>
    </div>
  );
}
