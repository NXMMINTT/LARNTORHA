// One JSON line per HTTP request of the Next.js server, for CloudWatch Logs (the ECS task's
// stdout goes there). Loaded before the standalone server: `node --require ./request-log.cjs server.js`.
// Next.js only logs incoming requests in development, so this is the production request log.
//
// Logged: method, path WITHOUT the query string (no tokens, no LIFF params), status, duration,
// and whether it was a server action. Never headers, cookies, bodies or IP addresses (CLAUDE.md §10).
// The line is in CloudWatch Embedded Metric Format, so it also becomes the metrics
// LarnTorHa/web_request_ms and LarnTorHa/web_5xx without any API call or extra permission.
"use strict";

// eslint-disable-next-line @typescript-eslint/no-require-imports -- CommonJS preload (node --require)
const http = require("node:http");

const SKIP = /^\/(_next\/static|_next\/image|favicon|icon|apple-icon)/;

function routeOf(path) {
  // Group ids so the metric dimension stays small: /dashboard/elders/eld_x -> /dashboard/elders/:id
  return path
    .replace(/\/(eld|gdn|osm|call|demo)_[A-Za-z0-9_-]+/g, "/:id")
    .replace(/\/[0-9a-f]{16,}/g, "/:id");
}

const emit = http.Server.prototype.emit;
http.Server.prototype.emit = function (event, req, res) {
  if (event === "request" && req && res && typeof req.url === "string") {
    const started = process.hrtime.bigint();
    const path = req.url.split("?")[0].slice(0, 200);
    if (!SKIP.test(path)) {
      res.once("finish", () => {
        const ms = Number(process.hrtime.bigint() - started) / 1e6;
        const status = res.statusCode;
        const line = {
          _aws: {
            Timestamp: Date.now(),
            CloudWatchMetrics: [
              {
                Namespace: "LarnTorHa",
                Dimensions: [["service"]],
                Metrics: [
                  { Name: "web_request_ms", Unit: "Milliseconds" },
                  { Name: "web_5xx", Unit: "Count" },
                ],
              },
            ],
          },
          service: "web",
          kind: "request",
          method: req.method,
          route: routeOf(path),
          status,
          action: Boolean(req.headers["next-action"]),
          web_request_ms: Math.round(ms),
          web_5xx: status >= 500 ? 1 : 0,
        };
        process.stdout.write(JSON.stringify(line) + "\n");
      });
    }
  }
  return emit.apply(this, arguments);
};
