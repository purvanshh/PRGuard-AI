"use client";

import { useEffect, useRef, useState } from "react";

// Scene boundaries of the launch video (seconds).
const CHAPTERS = [
  { at: 0, label: "PRGuard AI" },
  { at: 4, label: "The product" },
  { at: 10, label: "Behind the request" },
  { at: 18, label: "The report" },
  { at: 25, label: "Try it" },
];

// How long the video has to sit in view before it starts on its own.
const AUTOPLAY_DELAY_MS = 1500;

const stamp = (s: number) => `0:${String(s).padStart(2, "0")}`;

export default function StoryVideo() {
  const video = useRef<HTMLVideoElement>(null);
  const [current, setCurrent] = useState(0);
  // True when the browser refused autoplay with sound and we fell back to muted playback.
  const [needsSound, setNeedsSound] = useState(false);

  // Start the video, with sound, 1.5 s after it scrolls into view. Runs once per page visit;
  // pauses when scrolled away. Browsers block sound before the visitor has interacted with the
  // page, so on refusal it plays muted and offers a "Turn on sound" button.
  useEffect(() => {
    const v = video.current;
    if (!v) return;
    let timer: number | undefined;
    let started = false;

    const start = async () => {
      started = true;
      v.muted = false;
      try {
        await v.play();
      } catch {
        v.muted = true;
        setNeedsSound(true);
        await v.play().catch(() => {});
      }
    };

    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          if (!started && timer === undefined) timer = window.setTimeout(start, AUTOPLAY_DELAY_MS);
        } else {
          window.clearTimeout(timer);
          timer = undefined;
          if (!v.paused) v.pause();
        }
      },
      { threshold: 0.5 },
    );
    io.observe(v);
    return () => {
      io.disconnect();
      window.clearTimeout(timer);
    };
  }, []);

  const unmute = () => {
    const v = video.current;
    if (!v) return;
    v.muted = false;
    setNeedsSound(false);
    void v.play().catch(() => {});
  };

  const seek = (at: number) => {
    const v = video.current;
    if (!v) return;
    v.currentTime = at;
    void v.play().catch(() => {});
  };

  const onTime = () => {
    const t = video.current?.currentTime ?? 0;
    let i = 0;
    while (i + 1 < CHAPTERS.length && t >= CHAPTERS[i + 1].at) i++;
    setCurrent(i);
  };

  return (
    <div className="story-player">
      <div className="story-frame">
        <video
          ref={video}
          controls
          playsInline
          preload="metadata"
          poster="/media/prguard-launch-poster.jpg"
          onTimeUpdate={onTime}
          onVolumeChange={() => {
            if (video.current && !video.current.muted) setNeedsSound(false);
          }}
          aria-label="PRGuard AI launch video, 30 seconds"
        >
          <source src="/media/prguard-launch.mp4" type="video/mp4" />
          Your browser can&rsquo;t play this video. <a href="/media/prguard-launch.mp4">Download it</a> instead.
        </video>
        {needsSound && (
          <button type="button" className="story-sound" onClick={unmute}>
            <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
              <path d="M2 6h3l4-3v10l-4-3H2z" fill="currentColor" />
              <path d="M11 5.5a3.5 3.5 0 0 1 0 5M12.5 3.5a6 6 0 0 1 0 9" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
            </svg>
            Turn on sound
          </button>
        )}
      </div>
      <ol className="story-chapters" aria-label="Chapters">
        {CHAPTERS.map((c, i) => (
          <li key={c.at}>
            <button type="button" className={i === current ? "is-on" : ""} aria-current={i === current} onClick={() => seek(c.at)}>
              <span className="story-chapters__t">{stamp(c.at)}</span>
              {c.label}
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
