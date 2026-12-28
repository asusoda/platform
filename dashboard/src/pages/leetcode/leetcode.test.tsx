// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import type { Delivery } from '../../lib/types';
import { DailyPosts } from './daily-posts';

afterEach(cleanup);

const post = (overrides: Partial<Delivery>): Delivery => ({
  id: 1,
  destination_id: null,
  source: 'leetcode',
  ref: 'org:1',
  title: 'Daily LeetCode: Two Sum',
  status: 'sent',
  error: null,
  message_url: 'https://discord.com/channels/1/2/3',
  created_at: '2026-11-29T16:00:00',
  ...overrides,
});

describe('daily posts', () => {
  it('shows each question with a link to its message, and the error of a failed post', () => {
    render(
      <DailyPosts
        posts={[post({ id: 2 }), post({ id: 1, title: 'Daily LeetCode: Merge Intervals', status: 'failed', error: 'DiscordUnavailable: 503', message_url: null })]}
      />,
    );
    expect(screen.getByRole('link', { name: 'Two Sum' }).getAttribute('href')).toBe('https://discord.com/channels/1/2/3');
    expect(screen.getByText('Merge Intervals')).toBeTruthy();
    expect(screen.getByText('DiscordUnavailable: 503')).toBeTruthy();
    expect(screen.getByText('Posted')).toBeTruthy();
    expect(screen.getByText('Failed')).toBeTruthy();
  });

  it('says when there are no posts yet', () => {
    render(<DailyPosts posts={[]} />);
    expect(screen.getByText('No daily posts yet')).toBeTruthy();
  });
});
