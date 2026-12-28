// The org's last daily posts from the deliveries log: the day, the question, and a link to the message.
import { CodeXml } from 'lucide-react';
import { Card, CardHeader, Dot, EmptyState, Table, Td, Th, Tr } from '../../components/ui';
import type { Delivery } from '../../lib/types';

const TITLE_PREFIX = 'Daily LeetCode: ';

export function DailyPosts({ posts }: { posts: Delivery[] }) {
  return (
    <Card>
      <CardHeader title="Daily posts" />
      {posts.length ? (
        <Table>
          <thead>
            <tr>
              <Th className="w-28">Date</Th>
              <Th>Question</Th>
              <Th className="w-20 text-right">Status</Th>
            </tr>
          </thead>
          <tbody>
            {posts.map((post) => (
              <PostRow key={post.id} post={post} />
            ))}
          </tbody>
        </Table>
      ) : (
        <EmptyState icon={CodeXml} title="No daily posts yet" />
      )}
    </Card>
  );
}

function PostRow({ post }: { post: Delivery }) {
  const question = post.title.startsWith(TITLE_PREFIX) ? post.title.slice(TITLE_PREFIX.length) : post.title;
  const isPosted = post.status === 'sent';
  return (
    <Tr>
      <Td className="text-muted tabular-nums whitespace-nowrap">{shortDay(post.created_at)}</Td>
      <Td className="max-w-0">
        {post.message_url ? (
          <a href={post.message_url} target="_blank" rel="noreferrer" className="block truncate underline-offset-2 hover:underline">
            {question}
          </a>
        ) : (
          <span className="block truncate">{question}</span>
        )}
        {post.error ? (
          <div className="mt-1 truncate text-xs text-bad" title={post.error}>
            {post.error}
          </div>
        ) : null}
      </Td>
      <Td className="text-right whitespace-nowrap">
        <span className="inline-flex items-center gap-1.5 text-xs text-muted">
          <Dot tone={isPosted ? 'ok' : 'bad'} />
          {isPosted ? 'Posted' : 'Failed'}
        </span>
      </Td>
    </Tr>
  );
}

// The day of an API time, such as Oct 8.
function shortDay(iso: string | null): string {
  if (!iso) return '-';
  return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}
