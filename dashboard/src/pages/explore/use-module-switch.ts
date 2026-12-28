// Turns a module or a sub-module on or off for the org, and refreshes the lists that show it.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { send } from '../../lib/api';
import { sharedContentKey } from './use-shared';

// key names a module, such as points, or a sub-module, such as points.store.
export type ModuleSwitch = { key: string; isOn: boolean };

export function useModuleSwitch(orgId: number | undefined, prefix: string, onDone?: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ key, isOn }: ModuleSwitch) => send(`/api/organizations/${orgId}/modules`, 'PUT', { modules: { [key]: isOn } }),
    onSuccess: () => {
      onDone?.();
      client.invalidateQueries({ queryKey: ['catalog', prefix] });
      client.invalidateQueries({ queryKey: ['modules', orgId] });
      client.invalidateQueries({ queryKey: ['overview'] });
      // A shared sub-module's switch is its subscription, which knowledge and feed presets read
      client.invalidateQueries({ queryKey: sharedContentKey(prefix) });
      client.invalidateQueries({ queryKey: ['knowledge', prefix] });
      client.invalidateQueries({ queryKey: ['feeds', prefix] });
    },
  });
}
