import { createContext } from "react";

/** True for the "admin" login, or when there is no password gate (local development). */
export const IsAdminContext = createContext(false);
