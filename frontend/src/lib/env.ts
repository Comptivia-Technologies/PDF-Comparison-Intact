/** Same-origin proxy in dev (`/api` → backend) avoids CORS. Override with NEXT_PUBLIC_API_BASE_URL if needed. */
export const env = {
  apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api",
};

