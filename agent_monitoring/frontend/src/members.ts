import type { OrgMember } from "./types";

/**
 * A member as a person should read it: their name, else their email, else — only as a
 * last resort — the raw user id. Screens that skip this render an opaque id where a
 * name belongs ("assigned to a3f8-…"), which no amount of surrounding copy can fix.
 */
export function memberName(member: OrgMember | undefined, fallback: string): string {
  if (!member) return fallback;
  return member.display_name || member.email || member.user_id;
}

/** Index a member list by user id, for the lookup above. */
export function membersById(members: OrgMember[]): Map<string, OrgMember> {
  return new Map(members.map((m) => [m.user_id, m]));
}

/**
 * The same ladder for a stored *email* (`requested_by` and other attribution columns keep the
 * address they were written with — ADR 0181 §5): a member's name when the email matches one,
 * else the email itself.
 */
export function memberNameForEmail(members: Map<string, OrgMember>, email: string): string {
  const lower = email.toLowerCase();
  for (const m of members.values()) {
    if (m.email.toLowerCase() === lower) return memberName(m, email);
  }
  return email;
}
