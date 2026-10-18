/** Renders del pack visual (14b) que ilustran una habitación. */
export type RoomRender = "room-living" | "bedroom" | "kitchen-tools" | "office" | "dining" | "box-stack";

const RENDER_BY_TYPE: Readonly<Record<string, RoomRender>> = {
  salon: "room-living",
  dormitorio: "bedroom",
  cocina: "kitchen-tools",
  despacho: "office",
  comedor: "dining",
};

/** Render de un tipo de habitación; cualquier otro tipo (o uno desconocido) usa `box-stack` (spec 14h §3.5). */
export function roomRenderFor(roomType: string): RoomRender {
  return Object.hasOwn(RENDER_BY_TYPE, roomType) ? (RENDER_BY_TYPE[roomType] as RoomRender) : "box-stack";
}

/** Clase de `globals.css` con el render como fondo (los tests prohíben `<img>` en estas pantallas). */
export const ROOM_ART_CLASS: Readonly<Record<RoomRender, string>> = {
  "room-living": "room-art-living",
  bedroom: "room-art-bedroom",
  "kitchen-tools": "room-art-kitchen",
  office: "room-art-office",
  dining: "room-art-dining",
  "box-stack": "room-art-boxes",
};

export function roomArtClass(roomType: string): string {
  return ROOM_ART_CLASS[roomRenderFor(roomType)];
}

