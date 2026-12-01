const base = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round", viewBox: "0 0 24 24" };

export const ChatIcon = (p) => (
  <svg {...base} {...p}><path d="M21 12a8 8 0 0 1-11.8 7L4 20l1.1-4.6A8 8 0 1 1 21 12z" /></svg>
);
export const LibraryIcon = (p) => (
  <svg {...base} {...p}><path d="M4 4h5v16H4zM10 4h4v16h-4zM15.5 5l4-1 3 15-4 1z" /></svg>
);
export const ChartIcon = (p) => (
  <svg {...base} {...p}><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></svg>
);
export const PulseIcon = (p) => (
  <svg {...base} {...p}><path d="M3 12h4l3-8 4 16 3-8h4" /></svg>
);
export const SendIcon = (p) => (
  <svg {...base} {...p}><path d="M5 12h14M13 6l6 6-6 6" /></svg>
);
export const CloseIcon = (p) => (
  <svg {...base} {...p}><path d="M6 6l12 12M18 6L6 18" /></svg>
);
export const GaugeIcon = (p) => (
  <svg {...base} {...p}><path d="M4 18a8 8 0 1 1 16 0M12 18l4-6M8 18h0M16 18h0" /></svg>
);
export const PromptIcon = (p) => (
  <svg {...base} {...p}><path d="M4 5h16v11H8l-4 4zM8 9h8M8 12h5" /></svg>
);
export const UploadIcon = (p) => (
  <svg {...base} {...p}><path d="M12 16V4M7 9l5-5 5 5M4 20h16" /></svg>
);
