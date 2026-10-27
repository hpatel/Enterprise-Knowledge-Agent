/**
 * Application configuration.
 *
 * Values are read from environment variables at build time. Only variables
 * prefixed with NEXT_PUBLIC_ are available to the browser.
 */

export const config = {
  apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1",
} as const;