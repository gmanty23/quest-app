import type { components } from "./api-types";

type S = components["schemas"];
export type StateView = S["StateView"];
export type Card = S["Card"];
export type Candidate = S["Candidate"];
export type Bubble = S["Bubble"];
export type Trip = S["Trip"];
export type Stamp = S["Stamp"];
export type SubquestProof = S["SubquestProof"];
export type Profile = S["Profile"];
export type FieldNote = S["FieldNote"];
export type Constraint = S["Constraint"];
export type ConstraintEntry = S["ConstraintEntry"];
export type Landmark = S["Landmark"];
export type Anchor = S["Anchor"];
export type BoardView = S["BoardView"];
export type DnaTextResult = S["DnaTextResult"];
export type FeedbackRequest = S["FeedbackRequest"];
export type DeclineReason = NonNullable<FeedbackRequest["reason"]>;
export type NoteType = FieldNote["type"];

/** What the decline / abandon sheets hand back. */
export interface ReasonChoice {
  reason?: DeclineReason;
  custom_text?: string;
}

export type CityMatch = S["CityMatch"];
export type Destination = S["Destination"];
export type ThemeInfo = S["ThemeInfo"];
export type TripSummary = S["TripSummary"];
export type Telemetry = S["Telemetry"];
export type BubbleRow = S["BubbleRow"];
export type EventRow = S["EventRow"];
export type Trophy = S["Trophy"];
export type StepPhrase = S["StepPhrase"];
export type TripStampStyle = S["TripStampStyle"];
