// The page that Discord sends the officer back to. It trades the sign-in code for tokens.
import { useEffect, useRef, useState } from 'react';
import { Navigate, useSearchParams } from 'react-router';
import { AuthFrame } from '../components/auth-frame';
import { Spinner } from '../components/ui';
import { exchangeLoginCode } from '../lib/api';

export function AuthCallbackPage() {
  const [params] = useSearchParams();
  const [isDone, setIsDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A code works once. In development React runs the effect two times, so the second run must not send it again.
  const isStarted = useRef(false);

  useEffect(() => {
    if (isStarted.current) return;
    isStarted.current = true;
    const code = params.get('code');
    const refusal = params.get('error');
    if (refusal || !code) {
      setError(refusal ?? 'Discord sent no sign-in code.');
      return;
    }
    exchangeLoginCode(code)
      .then(() => setIsDone(true))
      .catch((error: Error) => setError(error.message));
  }, [params]);

  if (isDone) return <Navigate to="/" replace />;
  if (error !== null) return <Navigate to={`/login?error=${encodeURIComponent(error)}`} replace />;
  return (
    <AuthFrame>
      <div role="status" className="flex flex-col items-center gap-3 text-center">
        <Spinner className="size-5" />
        <p className="text-sm text-muted">Platform signs you in.</p>
      </div>
    </AuthFrame>
  );
}
