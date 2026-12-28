// The org's logo, website and accent color, with a preview of the sidebar box and a button.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import type { FormEvent } from 'react';
import { OrgMark } from '../../components/org-mark';
import { Button, Card, CardHeader, cx, ErrorNote, Field, Input, ListBody } from '../../components/ui';
import { send } from '../../lib/api';
import { isHexColor, isHttpsUrl, readableForeground } from '../../lib/branding';
import { type Form, useDraft } from '../../lib/draft';
import { useBranding } from '../../lib/queries';
import type { Branding } from '../../lib/types';

type BrandingDraft = { logo: string; website: string; accent: string };

// The color picker needs a color, also while the field is empty or wrong.
const PICKER_DEFAULT = '#808080';

export function BrandingSection({ name, prefix }: { name: string; prefix: string }) {
  const { data: saved, error } = useBranding(prefix);
  return (
    <Card>
      <CardHeader title="Branding" />
      <ListBody error={saved ? null : error} loading={!saved} rows={3}>
        {saved ? <BrandingForm key={JSON.stringify(saved)} prefix={prefix} name={name} saved={saved} /> : null}
      </ListBody>
    </Card>
  );
}

function BrandingForm({ prefix, name, saved }: { prefix: string; name: string; saved: Branding }) {
  const initial = toDraft(saved);
  const form = useDraft<BrandingDraft>(initial);
  const { draft, setTrimmed } = form;
  const save = useSaveBranding(prefix);
  const isLogoValid = !draft.logo || isHttpsUrl(draft.logo);
  const isWebsiteValid = !draft.website || isHttpsUrl(draft.website);
  const isAccentValid = !draft.accent || isHexColor(draft.accent);
  const isValid = isLogoValid && isWebsiteValid && isAccentValid;
  const isChanged = draft.logo !== initial.logo || draft.website !== initial.website || draft.accent !== initial.accent;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(draft);
  };
  return (
    <form className="grid gap-6 p-4 md:grid-cols-[minmax(0,1fr)_260px]" onSubmit={submit}>
      <div className="space-y-5">
        <Field
          label="Logo URL"
          hint={isLogoValid ? 'An https image URL. Square images fit best. Leave empty for the initial.' : 'Must be an https URL.'}
        >
          <Input value={draft.logo} onChange={setTrimmed('logo')} placeholder="https://example.org/logo.png" aria-invalid={!isLogoValid} />
        </Field>
        <Field
          label="Website"
          hint={isWebsiteValid ? "The org's main website, an https URL. The sidebar links to it." : 'Must be an https URL.'}
        >
          <Input value={draft.website} onChange={setTrimmed('website')} placeholder="https://example.org" aria-invalid={!isWebsiteValid} />
        </Field>
        <AccentField form={form} isValid={isAccentValid} />
        <div className="flex items-center gap-3 border-t border-line pt-4">
          <Button variant="primary" disabled={!isChanged || !isValid || save.isPending}>
            Save branding
          </Button>
          {save.isSuccess && !isChanged ? <span className="text-xs text-muted">Saved</span> : null}
        </div>
        {save.error ? <ErrorNote error={save.error} /> : null}
      </div>
      <Preview name={name} prefix={prefix} logo={isLogoValid ? draft.logo : null} accent={isAccentValid ? draft.accent : ''} />
    </form>
  );
}

function AccentField({ form, isValid }: { form: Form<BrandingDraft>; isValid: boolean }) {
  const { draft, setDraft, set, setTrimmed } = form;
  const hint = isValid
    ? 'Used for primary buttons and the initial when there is no logo. Leave empty for the neutral default.'
    : 'Must be a hex color like #1f6feb.';
  return (
    <Field label="Accent color" hint={hint}>
      <div className="flex gap-2">
        <input
          type="color"
          aria-label="Pick accent color"
          value={draft.accent && isValid ? draft.accent : PICKER_DEFAULT}
          onChange={set('accent')}
          className="h-9 w-12 shrink-0 cursor-pointer rounded-md border border-line bg-panel p-1 shadow-xs"
        />
        <Input value={draft.accent} onChange={setTrimmed('accent')} placeholder="#1f6feb" className="font-mono" aria-invalid={!isValid} />
        {draft.accent ? (
          <Button type="button" variant="ghost" onClick={() => setDraft({ ...draft, accent: '' })}>
            Default
          </Button>
        ) : null}
      </div>
    </Field>
  );
}

// accent is empty for the neutral default.
function Preview({ name, prefix, logo, accent }: { name: string; prefix: string; logo: string | null; accent: string }) {
  return (
    <div className="space-y-3 rounded-lg border border-dashed border-line-strong bg-bg p-3">
      <div className="font-mono text-[11px] tracking-wider text-muted uppercase">Preview</div>
      <div className="flex items-center gap-2.5 rounded-lg border border-line bg-panel p-2 shadow-xs">
        <OrgMark key={logo} name={name} logoUrl={logo} className="size-8" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium">{name}</span>
          <span className="block truncate font-mono text-xs text-muted">{prefix}</span>
        </span>
      </div>
      <span
        className={cx('inline-flex h-8 items-center rounded-md px-3 text-sm font-medium shadow-xs', !accent && 'bg-fg text-bg')}
        style={accent ? { background: accent, color: readableForeground(accent) } : undefined}
      >
        Primary action
      </span>
    </div>
  );
}

const toDraft = (saved: Branding): BrandingDraft => ({
  logo: saved.logo_url ?? '',
  website: saved.website_url ?? '',
  accent: saved.accent_color ?? '',
});

function useSaveBranding(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (draft: BrandingDraft) =>
      send<Branding>(`/api/dashboard/${prefix}/branding`, 'PUT', {
        logo_url: draft.logo,
        accent_color: draft.accent,
        website_url: draft.website,
      }),
    onSuccess: (branding) => {
      client.setQueryData(['branding', prefix], branding);
      client.invalidateQueries({ queryKey: ['overview', prefix] });
    },
  });
}
