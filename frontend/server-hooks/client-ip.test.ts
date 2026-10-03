/** El hook copia la IP del socket a `x-real-client-ip` y descarta la que mande el cliente. */
import { createRequire } from "node:module";
import http from "node:http";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

const original = http.Server.prototype.emit;

describe("client-ip.cjs", () => {
  beforeAll(() => {
    createRequire(import.meta.url)("./client-ip.cjs");
  });
  afterAll(() => {
    http.Server.prototype.emit = original;
  });

  function emitRequest(headers: Record<string, string>, remoteAddress?: string) {
    const server = new http.Server();
    let seen: Record<string, string | undefined> = {};
    server.on("request", (req) => {
      seen = req.headers as Record<string, string | undefined>;
    });
    server.emit("request", { headers: { ...headers }, socket: { remoteAddress } }, {});
    return seen;
  }

  it("pone la IP del socket y descarta la cabecera enviada por el cliente", () => {
    const headers = emitRequest({ "x-real-client-ip": "9.9.9.9" }, "172.18.0.1");
    expect(headers["x-real-client-ip"]).toBe("172.18.0.1");
  });

  it("normaliza las direcciones IPv4 mapeadas en IPv6", () => {
    expect(emitRequest({}, "::ffff:10.0.0.5")["x-real-client-ip"]).toBe("10.0.0.5");
  });

  it("sin socket no deja ninguna cabecera (y no se fía de la del cliente)", () => {
    expect(emitRequest({ "x-real-client-ip": "9.9.9.9" }, undefined)["x-real-client-ip"]).toBeUndefined();
  });
});
