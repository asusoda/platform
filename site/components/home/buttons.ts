// The classes of the two buttons of the landing page. They are links, so they are classes and not a button component.
const BUTTON =
  'inline-flex h-10 items-center justify-center gap-2 rounded-lg px-5 text-sm font-medium duration-150 ease-out active:scale-[0.98]';

export const primaryButton = `${BUTTON} bg-fd-foreground text-fd-background transition-[opacity,transform] hover:opacity-85`;
export const secondaryButton = `${BUTTON} border bg-fd-background transition-[background-color,transform] hover:bg-fd-accent`;
