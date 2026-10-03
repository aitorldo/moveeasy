import { setupServer } from "msw/node";

export const ORIGIN = "http://localhost:3000";
export const server = setupServer();
