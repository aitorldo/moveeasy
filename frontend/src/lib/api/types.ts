import type { components } from "./schema";

type S = components["schemas"];
export type RoomType = S["RoomType"];
export type ContentLevel = S["ContentLevel"];
export type UserProfile = S["UserResponse"];
export type RoomAnalysis = S["RoomAnalysisResponse"];
export type DetectedItem = S["DetectedItemResponse"];
export type Move = S["MoveResponse"];
export type MoveDetail = S["MoveDetailResponse"];
export type RoomCard = S["RoomCardResponse"];
export type Room = S["RoomResponse"];
export type CreateMoveBody = S["CreateMoveRequest"];
export type UpdateMoveBody = S["UpdateMoveRequest"];
export type CreateRoomBody = S["CreateRoomRequest"];
export type RoomDetail = S["RoomDetailResponse"];
export type ItemGroup = S["CategoryGroupResponse"];
export type Item = S["ItemResponse"];
export type ItemCategory = S["ItemCategory"];
export type AddItemBody = S["AddItemRequest"];
export type UpdateItemBody = S["UpdateItemRequest"];
export type UpdateRoomBody = S["UpdateRoomRequest"];
export type Catalog = S["CatalogResponse"];
export type CatalogEntry = S["CatalogItemResponse"];
export type ImportBody = S["ImportItemsRequest"];
export type ImportResult = S["ImportResponse"];
export type ImportMode = S["ImportMode"];
export type ProposalItemBody = S["ProposalItemIn"];
export type DimensionsBody = S["DimensionsIn"];
export type PackingPlan = S["PackingPlanResponse"];
export type RoomPlan = S["RoomPlanResponse"];
export type PlanBox = S["BoxResponse"];
export type BoxContent = S["BoxContentResponse"];
export type OutsideItem = S["OutsideItemResponse"];
export type EstimatedLine = S["EstimatedLineResponse"];
export type Planner = S["PlannerResponse"];
export type PlannerProfile = S["PlannerProfile"];
export type PlannerUpsertBody = S["PlannerUpsertRequest"];
export type PlannerUpsertResult = S["PlannerUpsertResponse"];
export type PlannerSummary = S["PlannerSummary"];
export type PlannerItem = S["PlannerItemResponse"];
export type PlannerItemPatch = S["PlannerItemUpdateRequest"];
export type PlannerItemCreate = S["PlannerItemCreateRequest"];
export type PlannerProgress = S["PlannerProgressResponse"];
export type PlannerPhase = S["Phase"];
export type PlannerStatus = S["ItemStatus"];

// Presupuesto orientativo (spec 11)
export type BudgetInputs = S["BudgetInputsResponse"];
export type BudgetInputsBody = S["BudgetInputsRequest"];
export type Budget = S["BudgetResponse"];
export type BudgetScenario = S["ScenarioResponse"];
export type BudgetBreakdownLine = S["BreakdownLineResponse"];
export type Municipality = S["MunicipalityResponse"];
export type PlannerUrgency = S["Urgency"];

// Datos compartidos de la mudanza (spec 13)
export type MoveProfile = S["ProfileResponse"];
export type MoveProfilePatch = S["ProfilePatchRequest"];
export type ScenarioId = NonNullable<MoveProfile["chosen_scenario"]>;
export type HealthLive = S["HealthResponse"];
export type HealthReady = S["ReadyResponse"];

export const ROOM_TYPES: readonly RoomType[] = [
  "salon",
  "dormitorio",
  "cocina",
  "bano",
  "comedor",
  "despacho",
  "infantil",
  "trastero",
  "terraza",
  "otro",
];
/** Formatos de las etiquetas de cajas (spec 08 §4). */
export type LabelLayout = "sheet_a4" | "single_a6";
export interface BoxLabelsOptions {
  layout: LabelLayout;
  contentLevel: ContentLevel;
  roomId?: string;
}

export const CONTENT_LEVELS: readonly ContentLevel[] = ["minimalista", "normal", "abundante"];

export const PLANNER_PHASES: readonly PlannerPhase[] = ["2_months", "1_month", "1_week", "d_day", "after"];
