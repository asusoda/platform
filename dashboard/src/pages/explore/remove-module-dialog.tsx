// Asks before a module is removed. The module's data stays.
import { BusyIcon, Button, Dialog, FormActions } from '../../components/ui';
import type { CatalogModule } from '../../lib/types';

// module is null while the dialog is closed.
type DialogProps = { module: CatalogModule | null; isBusy: boolean; onClose: () => void; onRemove: (module: CatalogModule) => void };

export function RemoveModuleDialog({ module, isBusy, onClose, onRemove }: DialogProps) {
  return (
    <Dialog
      open={module !== null}
      onClose={onClose}
      title={`Remove ${module?.title ?? ''}?`}
      description="Its data stays and comes back when you add it again."
    >
      <FormActions>
        <Button variant="danger" disabled={isBusy} onClick={() => module && onRemove(module)}>
          <BusyIcon isBusy={isBusy} /> Remove
        </Button>
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </FormActions>
    </Dialog>
  );
}
