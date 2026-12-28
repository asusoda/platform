// The stack trace of an error. The officer can hide the frames of libraries.
import { useState } from 'react';
import { cx } from './ui';

export function ErrorStack({ text }: { text: string }) {
  const [hidesLibraries, setHidesLibraries] = useState(false);
  const lines = parseStack(text);
  const frames = lines.filter((line) => line.isFrame);
  return (
    <div>
      {frames.length ? (
        <div className="mb-1.5 flex items-center justify-between text-muted">
          <span>
            {frames.length} {frames.length === 1 ? 'frame' : 'frames'}, {frames.filter((frame) => !frame.isLibrary).length} in Platform
          </span>
          <button type="button" onClick={() => setHidesLibraries((current) => !current)} className="cursor-pointer text-fg underline-offset-2 hover:underline">
            {hidesLibraries ? 'Show all frames' : 'Show Platform frames only'}
          </button>
        </div>
      ) : null}
      <pre className="max-h-96 overflow-auto rounded-md border border-line bg-panel p-3 font-mono text-[12px] leading-relaxed whitespace-pre-wrap break-words">
        {lines.map((line, index) =>
          hidesLibraries && line.isLibrary ? null : (
            <div key={index} className={cx(line.isFrame && !line.isLibrary && 'font-medium text-fg', line.isLibrary && 'text-muted')}>
              {line.text || ' '}
            </div>
          ),
        )}
      </pre>
    </div>
  );
}

// 40 lines of traceback and maybe 3 of them are our code. thats the part you want to see, so dim the rest.
// A line of a Python traceback that names a file. Platform frames are outside site-packages and the standard library.
const FRAME = /^\s*File "([^"]+)", line (\d+), in (.+)$/;

function isLibrary(file: string): boolean {
  return /site-packages|dist-packages|\/\.venv\/|\/lib\/python\d/.test(file);
}

type StackLine = { text: string; isFrame: boolean; isLibrary: boolean };

// Each line of a stack trace. The line of code under a frame belongs to that frame.
function parseStack(stack: string): StackLine[] {
  const lines = stack.split('\n');
  return lines.map((text, index) => {
    const own = FRAME.exec(text);
    const frame = own ?? (index > 0 ? FRAME.exec(lines[index - 1]) : null);
    return { text, isFrame: Boolean(own), isLibrary: frame ? isLibrary(frame[1]) : false };
  });
}
