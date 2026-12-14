export {};

// The session-token claim `{"metadata": "{{user.public_metadata}}"}` set in the Clerk dashboard.
declare global {
  interface CustomJwtSessionClaims {
    metadata: {
      role?: "admin" | "member";
    };
  }
}
