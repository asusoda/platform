// The org's description, and the officer role that only the superadmin can change.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { Link } from 'react-router';
import { Button, Card, CardHeader, Code, Field, FormActions, ListBody, quietLink, Textarea } from '../../components/ui';
import { send } from '../../lib/api';
import { useOrganization, useSuperadmin } from '../../lib/queries';
import type { OrganizationDetail } from '../../lib/types';

const MAX_DESCRIPTION = 500;

export function GeneralSection({ orgId }: { orgId: number }) {
  const { data: org, error } = useOrganization(orgId);
  return (
    <Card>
      <CardHeader title="General" />
      <ListBody error={org ? null : error} loading={!org} rows={3}>
        {org ? <GeneralForm key={org.id} org={org} /> : null}
      </ListBody>
    </Card>
  );
}

function GeneralForm({ org }: { org: OrganizationDetail }) {
  const saved = org.description ?? '';
  const [description, setDescription] = useState(saved);
  const save = useSaveDescription(org, setDescription);
  const isChanged = description !== saved;
  const isValid = description.length <= MAX_DESCRIPTION;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(description.trim());
  };
  return (
    <form className="space-y-5 p-4" onSubmit={submit}>
      <Field label="Description" hint={`Shown where the org is listed. ${description.length}/${MAX_DESCRIPTION}`}>
        <Textarea
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          maxLength={MAX_DESCRIPTION}
          className="min-h-20"
          placeholder="What the org does"
        />
      </Field>
      <OfficerRole org={org} />
      <FormActions error={save.error}>
        <Button variant="primary" disabled={!isChanged || !isValid || save.isPending}>
          Save general
        </Button>
        {save.isSuccess && !isChanged ? <span className="text-xs text-muted">Saved</span> : null}
      </FormActions>
    </form>
  );
}

function OfficerRole({ org }: { org: OrganizationDetail }) {
  const superadmin = useSuperadmin();
  return (
    <div className="rounded-lg border border-line bg-panel-2/40 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="text-sm font-medium">Officer role</div>
          <div className="mt-0.5 text-xs text-muted">
            Members with this Discord role can use this dashboard. Only the superadmin can change it.
          </div>
        </div>
        <div className="flex items-center gap-3">
          {org.officer_role_id ? <Code>{org.officer_role_id}</Code> : <span className="text-xs text-muted">Not set</span>}
          {superadmin.data ? (
            <Link to={`/${org.prefix}/admin`} className={quietLink}>
              Change
            </Link>
          ) : null}
        </div>
      </div>
    </div>
  );
}

// onSaved gets the text as the API saved it, with no space around it.
function useSaveDescription(org: OrganizationDetail, onSaved: (description: string) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (description: string) => send(`/api/organizations/${org.id}/settings`, 'PUT', { description }),
    onSuccess: (_, description) => {
      onSaved(description);
      client.invalidateQueries({ queryKey: ['organization', org.id] });
      client.invalidateQueries({ queryKey: ['organizations'] });
      client.invalidateQueries({ queryKey: ['overview', org.prefix] });
    },
  });
}
