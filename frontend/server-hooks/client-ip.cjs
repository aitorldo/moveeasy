// Se precarga con NODE_OPTIONS=--require. Next no expone la IP del socket a los route handlers y
// no añade X-Forwarded-For, así que aquí se copia a una cabecera interna (`x-real-client-ip`),
// descartando la que mande el cliente. Solo usa la API estable de `node:http`.
const http = require("node:http");
const emit = http.Server.prototype.emit;
http.Server.prototype.emit = function (event, req, ...rest) {
  if (event === "request" && req && req.headers) {
    delete req.headers["x-real-client-ip"];
    if (req.socket && req.socket.remoteAddress) {
      req.headers["x-real-client-ip"] = req.socket.remoteAddress.replace(/^::ffff:/, "");
    }
  }
  return emit.call(this, event, req, ...rest);
};
