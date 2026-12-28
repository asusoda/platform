// The Job alerts and Hackathons pages. Both show the feeds of one kind.
import { BellRing, Plus } from 'lucide-react';
import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { Button, Card, CardHeader, Dialog, EmptyState, ErrorAbove, ListBody, PageHeader } from '../../components/ui';
import { useCurrentOrg } from '../../lib/org';
import { FeedRow } from './feed-row';
import { FeedHistory } from './history';
import { NewFeed } from './new-feed';
import { type FeedKind, useFeedActions, useFeeds } from './use-feeds';

export const JobWebhookPage = () => <FeedsPage kind="github_jobs" />;
export const HackathonWebhookPage = () => <FeedsPage kind="hackathons" />;

// The feeds of one webhook module, which runs one kind of feed.
function FeedsPage({ kind }: { kind: FeedKind }) {
  const { prefix } = useCurrentOrg();
  const allFeeds = useFeeds(prefix);
  const actions = useFeedActions(prefix);
  const newFeed = useNewFeedDialog();
  const [openHistory, setOpenHistory] = useState<string | null>(null);
  const feeds = allFeeds.data?.filter((feed) => feed.kind === kind);
  const newButton = (
    <Button variant="primary" onClick={newFeed.open}>
      <Plus className="size-4" /> New feed
    </Button>
  );
  return (
    <>
      <PageHeader action={newButton} />
      <Dialog
        open={newFeed.isOpen}
        onClose={newFeed.close}
        title="New feed"
        description="The first run posts nothing; later runs post new listings."
        wide
      >
        {newFeed.isOpen ? <NewFeed prefix={prefix} kind={kind} initial={newFeed.initial} onDone={newFeed.close} /> : null}
      </Dialog>
      <ErrorAbove error={actions.error ?? allFeeds.error} />
      <Card>
        <CardHeader title="Feeds" hint={feeds ? `${feeds.length} feeds` : undefined} />
        <ListBody
          loading={allFeeds.isLoading}
          isEmpty={!feeds?.length}
          empty={<EmptyState icon={BellRing} title="No feeds yet" action={newFeed.isOpen ? null : newButton} />}
        >
          {feeds?.map((feed) => (
            <FeedRow key={feed.key} feed={feed} actions={actions} onHistory={() => setOpenHistory(feed.key)} />
          ))}
        </ListBody>
      </Card>
      <FeedHistory prefix={prefix} feedKey={openHistory} onClose={() => setOpenHistory(null)} />
    </>
  );
}

// Whether the New feed dialog is open. The Add button of a submodule on Explore opens it with ?new=submodule/key, and
// closing the dialog removes that from the address.
function useNewFeedDialog() {
  const [params, setParams] = useSearchParams();
  const initial = params.get('new');
  const [isOpen, setIsOpen] = useState(Boolean(initial));
  const close = () => {
    setIsOpen(false);
    if (initial) setParams({}, { replace: true });
  };
  return { isOpen, initial, open: () => setIsOpen(true), close };
}
