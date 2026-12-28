// The scopes the officer chose for a new token.
import { useState } from 'react';
import type { TokenIntegration } from '../../../lib/types';

export function useScopeChoice(integrations: TokenIntegration[]) {
  const [chosen, setChosen] = useState<string[]>([]);
  const locked = lockedScopes(integrations);
  const withoutLocked = (scopes: string[]) => scopes.filter((scope) => !locked.has(scope));

  // Checks or clears several scopes together. Scopes that cannot be chosen stay out.
  const choose = (scopes: string[], isOn: boolean) =>
    setChosen(isOn ? [...new Set([...chosen, ...withoutLocked(scopes)])] : chosen.filter((scope) => !scopes.includes(scope)));

  return {
    chosen,
    has: (scope: string) => chosen.includes(scope),
    hasAny: (scopes: string[]) => scopes.some((scope) => chosen.includes(scope)),
    // we dont save which preset you clicked. we compare what is chosen now with each preset. so if you click one and
    // then uncheck a box, the button is not pressed anymore, without any extra code.
    isExactly: (scopes: string[]) => scopes.length === chosen.length && scopes.every((scope) => chosen.includes(scope)),
    choose,
    replace: setChosen,
    withoutLocked,
  };
}

export type ScopeChoice = ReturnType<typeof useScopeChoice>;

// The scopes of an integration that is not connected cannot be chosen.
function lockedScopes(integrations: TokenIntegration[]): Set<string> {
  return new Set(integrations.filter((integration) => !integration.connected).flatMap((integration) => integration.scopes));
}
