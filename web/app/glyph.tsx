const PATHS = {
  home: "M4 11l8-7 8 7v9h-5v-6H9v6H4z",
  activity: "M4 7h16M4 12h16M4 17h10",
  inbox: "M4 5h16v14H4zM4 14h5l1 2h4l1-2h5",
  send: "M4 12h15M13 6l6 6-6 6",
  back: "M14 6l-6 6 6 6",
  close: "M6 6l12 12M18 6L6 18",
  ok: "M5 12.5l4.5 4.5L19 7.5",
  flag: "M6 21V4h12l-3 4.5L18 13H6",
  stop: "M7 7l10 10M17 7L7 17",
  open: "M8 10l4 4 4-4",
};

export default function Glyph({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg viewBox="0 0 24 24" width="1.25em" height="1.25em" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
