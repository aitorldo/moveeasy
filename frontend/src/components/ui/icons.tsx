// Iconos de MoveEasy — SVG inline, trazo 2 px, heredan el color con currentColor.
// Decorativos por defecto (aria-hidden). Si un icono es el único contenido de un
// botón/enlace, el control debe llevar aria-label.
import type { SVGProps } from "react";

export type IconName =
  | "home"
  | "door"
  | "box"
  | "euro"
  | "checklist"
  | "user"
  | "chat"
  | "bot"
  | "chevron-down"
  | "chevron-right"
  | "chevron-left"
  | "arrow-right"
  | "truck"
  | "pin"
  | "calendar"
  | "camera"
  | "image"
  | "sparkles"
  | "plus"
  | "x"
  | "check"
  | "alert"
  | "info"
  | "help"
  | "trash"
  | "pencil"
  | "download"
  | "upload"
  | "qr"
  | "search"
  | "eye"
  | "eye-off"
  | "cube"
  | "fragile"
  | "sofa"
  | "tag"
  | "clock"
  | "logout"
  | "menu"
  | "dots"
  | "mail"
  | "lock"
  | "file"
  | "refresh"
  | "house-pin"
  | "elevator"
  | "users"
  | "lightbulb"
  | "thumb-up"
  | "thumb-down";

const PATHS: Record<IconName, React.ReactNode> = {
  "home": (<><path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/></>),
  "door": (<><rect x="5" y="3" width="14" height="18" rx="1"/><circle cx="15" cy="12" r="1"/></>),
  "box": (<><path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/></>),
  "euro": (<><path d="M18 6a7 7 0 100 12"/><path d="M4 10h9M4 14h9"/></>),
  "checklist": (<><path d="M4 6l2 2 3-3"/><path d="M4 14l2 2 3-3"/><path d="M13 7h7M13 15h7"/></>),
  "user": (<><circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/></>),
  "chat": (<><path d="M4 5h16v11H9l-5 4V5z"/></>),
  "bot": (<><rect x="5" y="8" width="14" height="11" rx="4"/><path d="M12 4v4"/><circle cx="12" cy="3.5" r="0.5"/><circle cx="9.5" cy="13.5" r="1"/><circle cx="14.5" cy="13.5" r="1"/><path d="M3 13v2M21 13v2"/></>),
  "chevron-down": (<><path d="M6 9l6 6 6-6"/></>),
  "chevron-right": (<><path d="M9 6l6 6-6 6"/></>),
  "chevron-left": (<><path d="M15 6l-6 6 6 6"/></>),
  "arrow-right": (<><path d="M5 12h14"/><path d="M13 6l6 6-6 6"/></>),
  "truck": (<><path d="M2 6h12v10H2zM14 9h4l4 4v3h-8"/><circle cx="7" cy="17" r="2"/><circle cx="18" cy="17" r="2"/></>),
  "pin": (<><path d="M12 21s7-6 7-11a7 7 0 10-14 0c0 5 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/></>),
  "calendar": (<><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></>),
  "camera": (<><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></>),
  "image": (<><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.5"/><path d="M21 16l-5-5-8 8"/></>),
  "sparkles": (<><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/></>),
  "plus": (<><path d="M12 5v14M5 12h14"/></>),
  "x": (<><path d="M6 6l12 12M18 6L6 18"/></>),
  "check": (<><path d="M5 12l5 5 9-10"/></>),
  "alert": (<><path d="M12 3l10 18H2z"/><path d="M12 10v5"/><path d="M12 18v.01"/></>),
  "info": (<><circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.5v.01"/></>),
  "help": (<><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 114 2c-1 .7-1.5 1.2-1.5 2.5"/><path d="M12 17.5v.01"/></>),
  "trash": (<><path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/></>),
  "pencil": (<><path d="M4 20l1-5L16 4l4 4L9 19z"/><path d="M14 6l4 4"/></>),
  "download": (<><path d="M12 4v11"/><path d="M7 11l5 5 5-5"/><path d="M5 20h14"/></>),
  "upload": (<><path d="M12 16V5"/><path d="M7 9l5-5 5 5"/><path d="M5 20h14"/></>),
  "qr": (<><rect x="4" y="4" width="6" height="6"/><rect x="14" y="4" width="6" height="6"/><rect x="4" y="14" width="6" height="6"/><path d="M14 14h3v3h-3zM20 14v6h-4M14 20h.01"/></>),
  "search": (<><circle cx="11" cy="11" r="6"/><path d="M16 16l5 5"/></>),
  "eye": (<><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></>),
  "eye-off": (<><path d="M3 3l18 18"/><path d="M10.6 6.1A9.7 9.7 0 0112 6c6 0 10 6 10 6a17 17 0 01-3.2 3.9"/><path d="M6.6 7.6C3.9 9.4 2 12 2 12s4 7 10 7c1.6 0 3-.4 4.3-1"/></>),
  "cube": (<><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12L4 7.5M12 12v9"/></>),
  "fragile": (<><path d="M8 3h8l-.5 6a3.5 3.5 0 01-7 0z"/><path d="M12 12.5V20"/><path d="M8 21h8"/></>),
  "sofa": (<><path d="M5 11V8a2 2 0 012-2h10a2 2 0 012 2v3"/><path d="M3 13a2 2 0 014 0v2h10v-2a2 2 0 014 0v5H3z"/><path d="M5 20v1M19 20v1"/></>),
  "tag": (<><path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.2"/></>),
  "clock": (<><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>),
  "logout": (<><path d="M10 4H5v16h5"/><path d="M15 8l4 4-4 4"/><path d="M9 12h10"/></>),
  "menu": (<><path d="M4 7h16M4 12h16M4 17h16"/></>),
  "dots": (<><circle cx="12" cy="5" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="12" cy="19" r="1"/></>),
  "mail": (<><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/></>),
  "lock": (<><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/></>),
  "file": (<><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/></>),
  "refresh": (<><path d="M20 11a8 8 0 00-14-4L4 9"/><path d="M4 4v5h5"/><path d="M4 13a8 8 0 0014 4l2-2"/><path d="M20 20v-5h-5"/></>),
  "house-pin": (<><path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M12 17s3-2.4 3-4.5a3 3 0 10-6 0c0 2.1 3 4.5 3 4.5z"/></>),
  "elevator": (<><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9.5 9L12 6.5 14.5 9M9.5 15L12 17.5 14.5 15"/></>),
  "users": (<><circle cx="9" cy="8" r="3"/><path d="M3 20c.6-4 3-6 6-6s5.4 2 6 6"/><path d="M17 8h4M19 6v4"/></>),
  "lightbulb": (<><path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 00-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0012 3z"/></>),
  "thumb-up": (<><path d="M7 11v9H4.5A1.5 1.5 0 013 18.5v-6A1.5 1.5 0 014.5 11H7z"/><path d="M7 11l3.6-7.2A2.4 2.4 0 0113 5.6V9h5.4a2 2 0 012 2.3l-1 6.6A2 2 0 0117.4 20H7"/></>),
  "thumb-down": (<g transform="rotate(180 12 12)"><path d="M7 11v9H4.5A1.5 1.5 0 013 18.5v-6A1.5 1.5 0 014.5 11H7z"/><path d="M7 11l3.6-7.2A2.4 2.4 0 0113 5.6V9h5.4a2 2 0 012 2.3l-1 6.6A2 2 0 0117.4 20H7"/></g>),
};

/** Todos los nombres disponibles (los tests comprueban que ninguno esté vacío). */
export const ICON_NAMES = Object.keys(PATHS) as IconName[];

export function Icon({ name, className = "h-6 w-6", ...rest }: { name: IconName } & Omit<SVGProps<SVGSVGElement>, "name">) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={className}
      {...rest}
    >
      {PATHS[name]}
    </svg>
  );
}
