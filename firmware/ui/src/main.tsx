import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { DEFAULT_BOARD_ADDRESS, cameraFrameUrl, setLed, streamFrames } from './camera.ts';
import './styles.css';

const ADDRESS_KEY = 'coffee-pot-camera-address';

type CameraStatus = 'idle' | 'connecting' | 'live' | 'stopped' | 'error';
type Connection = { url: string };

function savedAddress(): string {
  try {
    return localStorage.getItem(ADDRESS_KEY) || DEFAULT_BOARD_ADDRESS;
  } catch {
    return DEFAULT_BOARD_ADDRESS;
  }
}

function LedSwitch({ address }: { address: string }) {
  // The firmware turns the LED on at boot. These commands provide no state readback.
  const [on, setOn] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  async function toggle(next: boolean) {
    setPending(true);
    setError('');
    setOn(next);
    try {
      await setLed(address, next);
    } catch (cause) {
      if (cause instanceof TypeError || (cause instanceof DOMException && cause.name === 'TimeoutError')) {
        // The board may have applied the command before the response was lost.
        setError('The board did not confirm the LED change.');
      } else {
        setOn(!next);
        setError(cause instanceof Error ? cause.message : 'Could not change the LED.');
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <label className="led-switch">
        LED
        <input type="checkbox" role="switch" checked={on} disabled={pending || !address.trim()}
          onChange={(event) => toggle(event.target.checked)} />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  );
}

function App() {
  const [address, setAddress] = useState(savedAddress);
  const [connection, setConnection] = useState<Connection | null>(null);
  const [status, setStatus] = useState<CameraStatus>('idle');
  const [error, setError] = useState('');
  const [frames, setFrames] = useState(0);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!connection) return;
    const controller = new AbortController();
    const canvas = canvasRef.current;
    const context = canvas?.getContext('2d');
    setFrames(0);
    setStatus('connecting');
    setError('');

    if (!canvas || !context) {
      setError('This browser cannot display the camera image.');
      setStatus('error');
      return;
    }

    streamFrames(connection.url, controller.signal, (frame) => {
      if (canvas.width !== frame.width || canvas.height !== frame.height) {
        canvas.width = frame.width;
        canvas.height = frame.height;
      }
      context.drawImage(frame, 0, 0);
      setFrames((count) => count + 1);
      setStatus('live');
    }).catch((cause: unknown) => {
      if (controller.signal.aborted) return;
      setError(cause instanceof TypeError
        ? 'Cannot reach the camera. Check the board address and network connection.'
        : cause instanceof Error ? cause.message : 'Could not load the camera image.');
      setStatus('error');
    });

    return () => controller.abort();
  }, [connection]);

  function connect(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    try {
      const url = cameraFrameUrl(address);
      setConnection({ url });
      try {
        localStorage.setItem(ADDRESS_KEY, address.trim());
      } catch {
        // Storage may be disabled; the camera can still run without it.
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Enter a valid board address.');
    }
  }

  function stop() {
    setConnection(null);
    setStatus('stopped');
    setError('');
  }

  const running = status === 'connecting' || status === 'live';
  const statusLabel = {
    idle: 'Not connected', connecting: 'Connecting…', live: 'Live',
    stopped: 'Stopped', error: 'Disconnected',
  }[status];

  return (
    <main className="app">
      <aside className="settings" aria-label="Camera controls">
        <header>
          <p className="eyebrow">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M5 3v2m5-2v2m5-2v2M3 9h14v5a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6V9Zm14 1h2a3 3 0 0 1 0 6h-2" />
            </svg>
            Coffee Pot
          </p>
          <h1>Camera view</h1>
        </header>
        <form className="connection-panel" onSubmit={connect}>
          <label htmlFor="board-address">ESP32 address</label>
          <input id="board-address" name="board-address" type="text"
            value={address} onChange={(event) => setAddress(event.target.value)}
            placeholder={DEFAULT_BOARD_ADDRESS} autoComplete="off" autoCapitalize="none"
            spellCheck={false} required aria-describedby={error ? 'camera-error' : undefined} />
          <div className="connection-controls">
            <button type="submit">{running ? 'Reconnect' : 'Start camera'}</button>
            <button className="secondary" type="button" onClick={stop} disabled={!running}>Stop</button>
          </div>
          {error && <p id="camera-error" className="error" role="alert">{error}</p>}
          <LedSwitch key={address.trim()} address={address} />
        </form>
        <footer>ESP32-S3 <span aria-hidden="true">·</span> OV7670</footer>
      </aside>
      <section className="viewer" aria-label="Camera preview">
        <div className="viewer-header">
          <div className={`status-badge ${status}`} role="status">
            <span className="status-dot" />{statusLabel}
          </div>
          <span className="frame-count">{frames.toLocaleString()} frames</span>
        </div>
        <div className="image-area">
          <canvas ref={canvasRef} hidden={frames === 0} role="img" aria-label="Live ESP32 camera image" />
          {frames === 0 && (
            <div className="empty-state">
              <svg width="48" height="48" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                <path d="M16 12L19 7H29L32 12H39A4 4 0 0143 16V36A4 4 0 0139 40H9A4 4 0 015 36V16A4 4 0 019 12H16Z" stroke="currentColor" strokeWidth="2" />
                <circle cx="24" cy="26" r="8" stroke="currentColor" strokeWidth="2" />
              </svg>
              <h2>{status === 'connecting' ? 'Waiting for the camera' : 'Your camera will appear here'}</h2>
              <p>{status === 'connecting' ? 'Loading the first frame…' : 'Select Start camera to connect to your board.'}</p>
            </div>
          )}
        </div>
      </section>
    </main>
  );
}

const root = document.getElementById('root');
if (!root) throw new Error('The application root element is missing.');
createRoot(root).render(<App />);
