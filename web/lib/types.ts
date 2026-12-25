import type { components } from "./api-types";

type Schemas = components["schemas"];

export type Card = Schemas["Card"];
export type ItemDetail = Schemas["ItemDetail"];
export type Edition = Schemas["Edition"];
export type Feed = Schemas["Feed"];
export type ItemsPage = Schemas["ItemsPage"];
export type Weather = Schemas["Weather"];
export type VaultEntry = Schemas["VaultEntry"];
export type VaultPage = Schemas["VaultPage"];
export type VaultDetail = Schemas["VaultDetail"];
export type IngestDraft = Schemas["DraftOut"];
export type UploadedImage = Schemas["UploadedImage"];
export type Taste = Schemas["Taste"];
export type Session = Schemas["SessionOut"];
export type Vote = NonNullable<Card["vote"]>;
export type FeedbackReason = NonNullable<Card["vote_reason"]>;
