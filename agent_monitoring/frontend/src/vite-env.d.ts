/// <reference types="vite/client" />

// Set by the inline preload script in index.html — the in-flight GET /api/me that
// api.ts's fetchMe() adopts. Cleared once consumed.
interface Window {
  __meBoot?: Promise<Response>;
}
