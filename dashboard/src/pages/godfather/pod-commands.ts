// What an officer can do to a pod from its row. A command that costs members something asks first.
import { useMutation } from '@tanstack/react-query';
import { useConfirm } from '../../components/ui';
import { send } from '../../lib/api';
import type { Pod } from '../../lib/types';
import { podPath, usePodAction, useRefreshGodfather } from './shared';

export function usePodCommands(prefix: string, pod: Pod) {
  const confirm = useConfirm();
  const action = usePodAction(prefix, pod.id);
  const admin = usePodAdmin(prefix, pod.id);
  const isRunning = pod.status === 'RUNNING';

  const togglePower = async () => {
    if (!isRunning) return action.mutate('start');
    const question = `Stop ${pod.name}? Members are disconnected and files outside the volume are lost.`;
    if (await confirm(question, 'Stop')) action.mutate('stop');
  };

  const restart = async () => {
    if (await confirm(`Restart ${pod.name}? Members are disconnected.`, 'Restart')) action.mutate('restart');
  };

  const recreate = async () => {
    const question =
      `Recreate ${pod.name} from the current image? The pod and its disk are deleted, so members lose every file on it. ` +
      'Sharing and sessions move to the new pod. Env values are not copied.';
    if (await confirm(question, 'Recreate')) action.mutate('recreate');
  };

  const toggleAdmin = async () => {
    const turnOn = !pod.admin_enabled;
    const question = turnOn
      ? `Turn on pod admin for ${pod.name}? Any officer can then get a one-hour root certificate with godfather connect --admin. Each one shows on Activity.`
      : `Turn off pod admin for ${pod.name}? Root certificates already issued expire within the hour.`;
    if (await confirm(question, turnOn ? 'Turn on' : 'Turn off')) admin.mutate(turnOn);
  };

  return {
    isRunning,
    isActing: action.isPending,
    isChangingAdmin: admin.isPending,
    error: action.error ?? admin.error,
    togglePower,
    restart,
    recreate,
    toggleAdmin,
  };
}

export type PodCommands = ReturnType<typeof usePodCommands>;

function usePodAdmin(prefix: string, podId: string) {
  const refresh = useRefreshGodfather(prefix);
  return useMutation({
    mutationFn: (enabled: boolean) => send(`${podPath(prefix, podId)}/admin`, 'PUT', { enabled }),
    onSuccess: refresh,
  });
}
