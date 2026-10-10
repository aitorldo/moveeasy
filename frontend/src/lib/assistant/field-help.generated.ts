// GENERADO por scripts/gen-field-help.mjs desde data/field_help.json. No editar a mano:
// ejecuta `make catalog-types`.

export const FIELD_HELP_VERSION = "1.3.0";

/** Plantilla de ruta -> identificadores de campo con ayuda (contenido en el servidor). */
export const FIELD_HELP_IDS: Readonly<Record<string, readonly string[]>> = {
  "/": [],
  "/login": [
    "login_email",
    "login_password"
  ],
  "/register": [
    "register_email",
    "register_password"
  ],
  "/account": [
    "delete_account_password"
  ],
  "/analyze": [
    "analyze_room_type",
    "analyze_photo",
    "analyze_room_name"
  ],
  "/packing": [
    "packing_content_level",
    "packing_room_name",
    "packing_room_type",
    "packing_item",
    "packing_item_quantity",
    "packing_item_volume"
  ],
  "/moves": [
    "move_name",
    "move_date"
  ],
  "/moves/[id]": [
    "move_name",
    "room_name",
    "room_type"
  ],
  "/moves/[id]/rooms/[roomId]": [
    "room_name",
    "room_photo",
    "item_kind",
    "item_name",
    "item_category",
    "item_volume",
    "item_width",
    "item_depth",
    "item_height",
    "item_quantity",
    "item_fragile",
    "item_boxable",
    "item_notes",
    "import_mode"
  ],
  "/moves/[id]/packing": [
    "plan_content_level",
    "plan_filter_room",
    "plan_filter_size",
    "plan_only_fragile"
  ],
  "/moves/[id]/budget": [
    "budget_origin_municipality",
    "budget_destination_municipality",
    "budget_origin_floor",
    "budget_destination_floor",
    "budget_origin_elevator",
    "budget_destination_elevator",
    "budget_disassembly",
    "budget_diy_helpers",
    "budget_diy_helpers_paid",
    "budget_distance_override"
  ],
  "/moves/[id]/planner": [
    "planner_move_date",
    "planner_moving_mode",
    "planner_housing_origin",
    "planner_elevator_origin",
    "planner_elevator_destination",
    "planner_change_municipality",
    "planner_has_pets",
    "planner_has_school_children",
    "planner_needs_storage",
    "planner_custom_title",
    "planner_custom_due_date",
    "planner_custom_note",
    "planner_item_note",
    "planner_item_due_date"
  ]
};
