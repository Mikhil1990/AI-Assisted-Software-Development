// The Product page's card anatomy — the same header / body / footer split as the Feature
// page's section cards (Dossier.tsx) and the Inbox card, so the three screens read alike.
export const CARD = "rounded-lg border border-border bg-surface shadow-1";
export const CARD_HEAD = "flex flex-wrap items-center gap-x-3 gap-y-2 px-5 pb-3 pt-4";
export const CARD_BODY = "flex flex-col gap-3 px-5 pb-4";
export const CARD_FOOT = "flex flex-wrap items-center gap-2 rounded-b-lg border-t border-border px-5 py-3";
export const CARD_TITLE = "m-0 text-md font-semibold leading-tight text-fg";
// The one sentence a card is allowed (ADR 0162).
export const LINE = "m-0 text-sm text-muted";
// A warning that needs no card of its own: icon + words on a soft warning band.
export const WARN = "m-0 flex flex-wrap items-center gap-2 rounded-md border border-warning-border bg-warning-soft px-3 py-2 text-sm text-fg";
