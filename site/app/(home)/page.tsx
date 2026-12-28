// The landing page. Each block is one file in components/home.
import { Access } from '@/components/home/access';
import { CallToAction } from '@/components/home/call-to-action';
import { DashboardScreenshots } from '@/components/home/dashboard-screenshots';
import { Features } from '@/components/home/features';
import { Footer } from '@/components/home/footer';
import { Hero } from '@/components/home/hero';
import { Performance } from '@/components/home/performance';

export default function HomePage() {
  return (
    <main className="flex flex-1 flex-col">
      <Hero />
      <Features />
      <DashboardScreenshots />
      <Access />
      <Performance />
      <CallToAction />
      <Footer />
    </main>
  );
}
