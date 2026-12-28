// A read-only value with a button that copies it.
import { Check, Copy } from 'lucide-react';
import { useState } from 'react';
import { Button, Input } from './ui';

// canCopy is false when the text only describes the value, so there is nothing to copy.
export function CopyField({
  value,
  label,
  copyLabel,
  canCopy = true,
}: {
  value: string;
  label: string;
  copyLabel: string;
  canCopy?: boolean;
}) {
  const [isCopied, setIsCopied] = useState(false);
  const copy = () => {
    navigator.clipboard.writeText(value);
    setIsCopied(true);
  };
  return (
    <div className="flex items-center gap-2">
      <Input readOnly value={value} className="font-mono" aria-label={label} />
      {canCopy ? (
        <Button size="icon" aria-label={copyLabel} onClick={copy}>
          {isCopied ? <Check className="size-4" /> : <Copy className="size-4" />}
        </Button>
      ) : null}
    </div>
  );
}
