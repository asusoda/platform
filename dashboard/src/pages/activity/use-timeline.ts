// What the timeline reads: five requests, put together into one list of rows.
import { useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { fromAudit, fromCi, fromDeliveries, fromKnowledgeRuns, fromNotifications, mergeTimeline } from '../../lib/activity';
import { useCurrentOrg } from '../../lib/org';
import { useCi, useNotifications } from '../../lib/queries';
import { useRecentMessages } from '../alerts/use-alerts';
import { knowledgeRunsQuery } from '../knowledge/shared';
import { recentAuditQuery } from './audit-log';

export function useTimeline() {
  const { org, prefix } = useCurrentOrg();
  const notifications = useNotifications(prefix);
  const ci = useCi(prefix);
  const audit = useQuery(recentAuditQuery(org?.id));
  const runs = useQuery(knowledgeRunsQuery(prefix));
  const messages = useRecentMessages(prefix);
  const rows = useMemo(
    () =>
      mergeTimeline(
        fromNotifications(notifications.data?.notifications ?? []),
        fromAudit(audit.data?.entries ?? []),
        fromKnowledgeRuns(runs.data?.runs ?? []),
        fromDeliveries(messages.data?.deliveries ?? []),
        fromCi(ci.data?.repos ?? []),
      ),
    [notifications.data, audit.data, runs.data, messages.data, ci.data],
  );
  const problems = (notifications.data?.notifications ?? []).filter((item) => item.kind === 'problem' && !item.resolved_at);
  return {
    rows,
    // The problems that are open now.
    problems,
    isLoading: notifications.isLoading || audit.isLoading,
    // A source that fails, such as knowledge runs with the module off, leaves its rows out. Only the main sources warn.
    error: notifications.error ?? audit.error,
  };
}
