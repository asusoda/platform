// Every submodule with the orgs that subscribe, its shared pages and passages, and the pages that fail to crawl.
import { useQuery } from '@tanstack/react-query';
import { Package } from 'lucide-react';
import { useState } from 'react';
import { Badge, Button, Card, Dialog, EmptyState, ListBody, Mono, PageHeader, Table, Td, Th, Tr } from '../../components/ui';
import { api } from '../../lib/api';
import type { SubmoduleOverview } from '../../lib/types';

export function SubmodulesPage() {
  const [opened, setOpened] = useState<SubmoduleOverview | null>(null);
  const list = useSubmodules();
  const submodules = list.data ?? [];
  return (
    <>
      <PageHeader />
      <Card>
        <ListBody
          error={list.error}
          loading={list.isLoading}
          rows={3}
          isEmpty={!submodules.length}
          empty={<EmptyState icon={Package} title="No sub-modules" />}
        >
          <Table>
            <thead>
              <tr>
                <Th>Sub-module</Th>
                <Th className="hidden sm:table-cell">Status</Th>
                <Th className="hidden text-right md:table-cell">Orgs</Th>
                <Th className="hidden text-right md:table-cell">Pages</Th>
                <Th className="hidden text-right lg:table-cell">Passages</Th>
                <Th className="text-right">Failing</Th>
              </tr>
            </thead>
            <tbody>
              {submodules.map((submodule) => (
                <SubmoduleRow key={submodule.key} submodule={submodule} onOpen={() => setOpened(submodule)} />
              ))}
            </tbody>
          </Table>
        </ListBody>
      </Card>
      <Dialog open={opened !== null} onClose={() => setOpened(null)} title="Failing pages" description={opened?.title} wide>
        {opened ? <FailingPages submodule={opened} /> : null}
      </Dialog>
    </>
  );
}

function SubmoduleRow({ submodule, onOpen }: { submodule: SubmoduleOverview; onOpen: () => void }) {
  return (
    <Tr>
      <Td className="w-full max-w-0">
        <div className="truncate font-medium">{submodule.title}</div>
        <Mono className="block truncate">
          {submodule.key}
          {submodule.origin === 'code' ? '' : `, ${submodule.origin}`}
        </Mono>
      </Td>
      <Td className="hidden sm:table-cell">
        <Badge tone={submodule.status === 'shared' ? 'ok' : 'muted'}>{submodule.status}</Badge>
      </Td>
      <Td className="hidden text-right text-muted tabular-nums md:table-cell">{submodule.subscribers}</Td>
      <Td className="hidden text-right text-muted tabular-nums md:table-cell">{submodule.sources}</Td>
      <Td className="hidden text-right text-muted tabular-nums lg:table-cell">{submodule.passages.toLocaleString()}</Td>
      <Td className="text-right">
        {submodule.failing.length ? (
          <Button variant="ghost" className="h-7 px-2" onClick={onOpen} aria-label={`Failing pages of ${submodule.title}`}>
            <Badge tone="bad">{submodule.failing.length}</Badge>
          </Button>
        ) : (
          <span className="text-muted tabular-nums">0</span>
        )}
      </Td>
    </Tr>
  );
}

function FailingPages({ submodule }: { submodule: SubmoduleOverview }) {
  return (
    <ul className="max-h-[60vh] space-y-3 overflow-y-auto text-sm">
      {submodule.failing.map((page) => (
        <li key={page.key} className="min-w-0">
          <Mono className="block truncate text-fg">{page.key}</Mono>
          <p className="mt-0.5 text-xs break-words text-muted">{page.error}</p>
        </li>
      ))}
    </ul>
  );
}

function useSubmodules() {
  return useQuery({
    queryKey: ['superadmin-submodules'],
    queryFn: () => api<{ submodules: SubmoduleOverview[] }>('/api/superadmin/submodules').then((body) => body.submodules),
  });
}
