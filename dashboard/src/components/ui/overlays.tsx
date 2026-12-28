// Dialogs and form footers.
import { X } from 'lucide-react';
import { type ReactNode, useEffect, useRef, useState } from 'react';
import { Button } from './controls';
import { cx } from './cx';
import { ErrorNote } from './feedback';

// How long the close animation of a dialog lasts, in index.css.
const DIALOG_OUT_MS = 170;

// A modal panel on the native dialog element. Escape and a click on the backdrop close it.
// While it closes, it keeps the last open content, so the panel does not go empty during the animation.
// side shows it as a full-height panel on the right, as Drawer does.
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  wide = false,
  side = false,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  wide?: boolean;
  side?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const last = useRef({ title, description, children });
  const [isClosing, setIsClosing] = useState(false);
  const [wasOpen, setWasOpen] = useState(open);
  // Counts the times the dialog opened. As a key it gives each opening a new form.
  const [opening, setOpening] = useState(0);
  if (open) last.current = { title, description, children };
  // why not in the effect below? an effect runs after the content is gone already. then the form is built again only
  // for the fade out, and you see it empty for a moment.
  if (open !== wasOpen) {
    setWasOpen(open);
    setIsClosing(!open);
    if (open) setOpening(opening + 1);
  }
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open) {
      if (!dialog.open) dialog.showModal();
      return;
    }
    if (dialog.open) dialog.close();
    const timer = window.setTimeout(() => setIsClosing(false), DIALOG_OUT_MS);
    return () => window.clearTimeout(timer);
  }, [open]);
  const shown = open ? { title, description, children } : last.current;
  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={() => {
        if (open) onClose();
      }}
      onClick={(event) => {
        if (event.target === ref.current) onClose();
      }}
      className={cx(
        'ui-dialog border border-line bg-panel p-0 text-fg shadow-2xl shadow-black/20',
        side
          ? 'ui-drawer my-0 mr-0 ml-auto h-dvh max-h-dvh w-full max-w-xl border-y-0 border-r-0'
          : cx('m-auto w-[calc(100%-2rem)] rounded-xl', wide ? 'max-w-3xl' : 'max-w-lg'),
      )}
    >
      {open || isClosing ? (
        <div className={cx('overflow-y-auto overscroll-contain', side ? 'h-full' : 'max-h-[85vh]')}>
          <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-line bg-panel px-5 py-4">
            <div className="min-w-0">
              <h2 className="text-base font-semibold tracking-tight">{shown.title}</h2>
              {shown.description ? <p className="mt-1 text-sm text-pretty text-muted">{shown.description}</p> : null}
            </div>
            <Button variant="ghost" size="icon" aria-label="Close" className="-mt-1 -mr-2" onClick={onClose}>
              <X className="size-4" />
            </Button>
          </div>
          <div key={opening} className="p-5">
            {shown.children}
          </div>
        </div>
      ) : null}
    </dialog>
  );
}

// A panel that slides in from the right, for the details of one row. The same behavior as Dialog.
export function Drawer(props: Omit<Parameters<typeof Dialog>[0], 'side' | 'wide'>) {
  return <Dialog {...props} side />;
}

// Form footer: the actions on the left, an error after them.
export function FormActions({ children, error }: { children: ReactNode; error?: unknown }) {
  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
      {children}
      {error ? <ErrorNote error={error} /> : null}
    </div>
  );
}
