"use client";

import { useRef, useState } from "react";

// Scene boundaries of the launch video (seconds).
const CHAPTERS = [
  { at: 0, label: "PRGuard AI" },
  { at: 4, label: "The product" },
  { at: 10, label: "Behind the request" },
  { at: 18, label: "The report" },
  { at: 25, label: "Try it" },
];

const stamp = (s: number) => `0:${String(s).padStart(2, "0")}`;

export default function StoryVideo() {
  const video = useRef<HTMLVideoElement>(null);
  const [current, setCurrent] = useState(0);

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
          aria-label="PRGuard AI launch video, 30 seconds"
        >
          <source src="/media/prguard-launch.mp4" type="video/mp4" />
          Your browser can&rsquo;t play this video. <a href="/media/prguard-launch.mp4">Download it</a> instead.
        </video>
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
