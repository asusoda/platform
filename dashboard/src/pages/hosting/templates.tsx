// Pick a template, fill in its inputs, create the app.
import { ArrowLeft, LayoutTemplate } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { BusyIcon, Button, Card, EmptyState, ErrorNote, Field, FormActions, Input, SkeletonRows } from '../../components/ui';
import type { AppTemplate, AppTemplateInput } from '../../lib/types';
import { firstConfigured, ProviderField, useProviders } from './providers';
import { NAME_PATTERN } from './shared';
import { useCreateFromTemplate, useTemplates } from './use-apps';

// Gets the name of the new app and the tag that the template suggests.
type OnCreated = (name: string, tag: string | null) => void;

export function TemplatePicker({ prefix, onCreated }: { prefix: string; onCreated: OnCreated }) {
  const templates = useTemplates(prefix);
  const [pickedName, setPickedName] = useState<string | null>(null);
  const picked = templates.data?.find((template) => template.name === pickedName);
  if (picked) return <TemplateForm prefix={prefix} template={picked} onBack={() => setPickedName(null)} onCreated={onCreated} />;
  if (templates.isLoading) return <SkeletonRows rows={2} />;
  if (templates.error) return <ErrorNote error={templates.error} />;
  if (!templates.data?.length) return <EmptyState icon={LayoutTemplate} title="No templates" />;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {templates.data.map((template) => (
        <Card key={template.name} className="p-0">
          <button
            type="button"
            className="block h-full w-full cursor-pointer rounded-[inherit] p-4 text-left transition-colors hover:bg-panel-2/60 focus-visible:outline-2 focus-visible:outline-ring"
            onClick={() => setPickedName(template.name)}
          >
            <span className="block font-medium">{template.title}</span>
            <span className="mt-1 block text-sm text-muted">{template.summary}</span>
          </button>
        </Card>
      ))}
    </div>
  );
}

function TemplateForm({
  prefix,
  template,
  onBack,
  onCreated,
}: {
  prefix: string;
  template: AppTemplate;
  onBack: () => void;
  onCreated: OnCreated;
}) {
  const providers = useProviders(prefix).data;
  const [chosenProvider, setChosenProvider] = useState<string | null>(null);
  const provider = chosenProvider ?? firstConfigured(providers);
  const [name, setName] = useState(template.name);
  // What the officer typed for each input, by the input's key
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const create = useCreateFromTemplate(prefix, template.name, (app) => onCreated(app.name, app.suggested_tag));

  const isNameValid = NAME_PATTERN.test(name);
  const isAnswered = (input: AppTemplateInput) => !input.required || Boolean(answers[input.key]?.trim());
  const canCreate = isNameValid && template.inputs.every(isAnswered);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (canCreate) create.mutate({ name, provider, ...splitAnswers(template.inputs, answers) });
  };
  return (
    <form className="space-y-5" onSubmit={submit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Name" hint={!name || isNameValid ? undefined : 'Lowercase letters, digits and dashes.'}>
          <Input
            value={name}
            onChange={(event) => setName(event.target.value.trim())}
            aria-invalid={Boolean(name) && !isNameValid}
            required
            autoFocus
          />
        </Field>
        <ProviderField prefix={prefix} providers={providers} value={provider} onChange={setChosenProvider} hint="" />
        {template.inputs.map((input) => (
          <AnswerField
            key={input.key}
            input={input}
            value={answers[input.key] ?? ''}
            onChange={(value) => setAnswers((current) => ({ ...current, [input.key]: value }))}
          />
        ))}
      </div>
      <FormActions error={create.error}>
        <Button variant="primary" disabled={!canCreate || create.isPending}>
          <BusyIcon isBusy={create.isPending} />
          Create app
        </Button>
        <Button type="button" variant="ghost" onClick={onBack}>
          <ArrowLeft className="size-4" /> Back
        </Button>
      </FormActions>
    </form>
  );
}

function AnswerField({ input, value, onChange }: { input: AppTemplateInput; value: string; onChange: (value: string) => void }) {
  const isSecret = input.kind === 'secret';
  return (
    <Field label={input.required ? input.label : `${input.label} (optional)`}>
      <Input
        type={isSecret ? 'password' : 'text'}
        autoComplete="off"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={isSecret ? undefined : 'font-mono'}
        required={input.required}
      />
    </Field>
  );
}

// Secret answers go to the org's vault, the others go into the manifest. Empty answers are left out.
function splitAnswers(inputs: AppTemplateInput[], answers: Record<string, string>) {
  const values: Record<string, string> = {};
  const secrets: Record<string, string> = {};
  for (const input of inputs) {
    const answer = answers[input.key]?.trim();
    if (!answer) continue;
    if (input.kind === 'secret') secrets[input.key] = answer;
    else values[input.key] = answer;
  }
  return { values, secrets };
}
