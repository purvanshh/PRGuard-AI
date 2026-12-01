"use client";

import { useEffect } from "react";

// The design kit's scripts change the DOM (classes, attributes, injected controls). Loading them
// after React has hydrated keeps the server HTML and the first client render identical.
const SCRIPTS = [
  "/assets/system.js",
  "/assets/motion/motion.js",
  "/assets/layout/layout.js",
  "/assets/diagrams/mount.js",
];

export default function KitScripts() {
  useEffect(() => {
    for (const src of SCRIPTS) {
      if (document.querySelector(`script[data-kit="${src}"]`)) continue;
      const el = document.createElement("script");
      el.type = "module";
      el.src = src;
      el.dataset.kit = src;
      document.body.appendChild(el);
    }
  }, []);
  return null;
}
