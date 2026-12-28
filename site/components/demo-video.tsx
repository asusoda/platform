'use client';

// The product demo video of the hero. It plays muted in a loop. With reduced motion it shows the poster and a play
// button, and plays only when the reader selects it. A button on the frame pauses and plays it.
import { Pause, Play } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

const VIDEO_PATH = '/demo/platform-demo';

export function DemoVideo({ className = '' }: { className?: string }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isMotionReduced, setIsMotionReduced] = useState(false);

  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)');
    setIsMotionReduced(query.matches);
    if (!query.matches) videoRef.current?.play().catch(() => setIsPlaying(false));
  }, []);

  const togglePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) video.play().catch(() => setIsPlaying(false));
    else video.pause();
  };

  const isPosterShown = isMotionReduced && !isPlaying;
  return (
    <div className={`group relative rounded-xl border bg-fd-card p-1.5 shadow-sm ${className}`}>
      <div className="relative overflow-hidden rounded-lg border">
        <video
          ref={videoRef}
          className="block aspect-[16/10] h-auto w-full bg-fd-muted"
          width={1600}
          height={1000}
          muted
          loop
          playsInline
          preload="metadata"
          poster="/demo/poster.webp"
          aria-label="Demo of the officer dashboard: sign in, turn on features, award points, upload documents, deploy an app and create a token"
          onPlay={() => setIsPlaying(true)}
          onPause={() => setIsPlaying(false)}
        >
          <source src={`${VIDEO_PATH}.webm`} type="video/webm" />
          <source src={`${VIDEO_PATH}.mp4`} type="video/mp4" />
        </video>
        {isPosterShown ? (
          <button
            type="button"
            onClick={togglePlay}
            className="absolute inset-0 flex items-center justify-center bg-black/10 transition-colors duration-150 ease-out hover:bg-black/20"
          >
            <span className="inline-flex h-11 items-center gap-2 rounded-full bg-fd-foreground px-5 text-sm font-medium text-fd-background shadow-lg">
              <Play className="size-4" />
              Watch the demo
            </span>
          </button>
        ) : (
          <button
            type="button"
            onClick={togglePlay}
            aria-label={isPlaying ? 'Pause the demo' : 'Play the demo'}
            className="absolute right-3 bottom-3 flex size-9 items-center justify-center rounded-full bg-black/60 text-white opacity-0 backdrop-blur transition-opacity duration-150 ease-out group-hover:opacity-100 focus-visible:opacity-100"
          >
            {isPlaying ? <Pause className="size-4" /> : <Play className="size-4" />}
          </button>
        )}
      </div>
    </div>
  );
}
