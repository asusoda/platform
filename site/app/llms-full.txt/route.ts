// /llms-full.txt: all docs pages in one text, for agents.
import { docsLlms } from '@/lib/source';

export const revalidate = false;

export async function GET() {
  return new Response(await docsLlms.full());
}
