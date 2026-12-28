// The buttons for the selected rows of a list that has open and resolved rows: resolve or reopen, and delete.
import { CheckCheck, RotateCcw, Trash2 } from 'lucide-react';
import { Button, useConfirm } from '../../components/ui';

export function ResolveButton({ isOpen, disabled, onChange }: { isOpen: boolean; disabled: boolean; onChange: (action: 'resolve' | 'reopen') => void }) {
  const Icon = isOpen ? CheckCheck : RotateCcw;
  return (
    <Button variant="ghost" disabled={disabled} onClick={() => onChange(isOpen ? 'resolve' : 'reopen')}>
      <Icon className="size-4" /> {isOpen ? 'Resolve' : 'Reopen'}
    </Button>
  );
}

type DeleteProps = { question: string; onDelete: () => void; disabled: boolean; title?: string; label?: string };

export function DeleteSelectedButton({ question, onDelete, disabled, title, label = 'Delete' }: DeleteProps) {
  const confirm = useConfirm();
  const askAndDelete = async () => {
    if (await confirm(question, 'Delete')) onDelete();
  };
  return (
    <Button variant="ghost" className="hover:text-bad" disabled={disabled} title={title} onClick={askAndDelete}>
      <Trash2 className="size-4" /> {label}
    </Button>
  );
}
