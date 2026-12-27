/**
 * Resilient Vercel Node.js API proxy for HireWire.
 * Routes /api/* requests on https://hirewire.kareemmas3ud.me cleanly to the
 * PythonAnywhere WSGI backend (https://kareemhirewire.pythonanywhere.com/api/*)
 * using fresh TLS connections (avoiding edge keep-alive resets on PythonAnywhere).
 */

const https = require("https");

const UPSTREAM_HOST = process.env.HIREWIRE_UPSTREAM_HOST || "kareemhirewire.pythonanywhere.com";

function readRawBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on("data", (chunk) => chunks.push(chunk));
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

function forwardOnce({ method, pathWithQuery, headers, bodyBuffer }) {
  return new Promise((resolve, reject) => {
    const req = https.request(
      {
        hostname: UPSTREAM_HOST,
        port: 443,
        path: pathWithQuery,
        method,
        headers,
        agent: false, // Fresh connection per request prevents upstream keep-alive EOF resets
        timeout: 28000,
      },
      (upstreamRes) => {
        const chunks = [];
        upstreamRes.on("data", (chunk) => chunks.push(chunk));
        upstreamRes.on("end", () => {
          resolve({
            statusCode: upstreamRes.statusCode || 502,
            headers: upstreamRes.headers,
            body: Buffer.concat(chunks),
          });
        });
      }
    );

    req.on("timeout", () => {
      req.destroy(new Error("Upstream request timed out"));
    });
    req.on("error", reject);

    if (bodyBuffer && bodyBuffer.length > 0) {
      req.write(bodyBuffer);
    }
    req.end();
  });
}

module.exports = async function handler(req, res) {
  const urlObj = new URL(req.url, "http://localhost");
  const subpath = (urlObj.searchParams.get("path") || "").replace(/^\/+/, "");
  urlObj.searchParams.delete("path");
  const qs = urlObj.searchParams.toString();
  const pathWithQuery = `/api/${subpath}${qs ? `?${qs}` : ""}`;

  const method = (req.method || "GET").toUpperCase();
  const hasBody = !["GET", "HEAD"].includes(method);
  const bodyBuffer = hasBody ? await readRawBody(req) : Buffer.alloc(0);

  const forwardHeaders = {
    host: UPSTREAM_HOST,
    connection: "close",
    accept: req.headers["accept"] || "*/*",
    "user-agent": req.headers["user-agent"] || "HireWire-Vercel-Proxy/1.0",
  };

  for (const key of [
    "authorization",
    "x-hirewire-token",
    "content-type",
    "x-requested-with",
    "origin",
    "cookie",
  ]) {
    if (req.headers[key]) {
      forwardHeaders[key] = req.headers[key];
    }
  }

  if (bodyBuffer.length > 0) {
    forwardHeaders["content-length"] = String(bodyBuffer.length);
  }

  let upstream;
  try {
    upstream = await forwardOnce({ method, pathWithQuery, headers: forwardHeaders, bodyBuffer });
  } catch (firstErr) {
    // One clean retry for idempotent/transient TLS handshake hiccups
    try {
      upstream = await forwardOnce({ method, pathWithQuery, headers: forwardHeaders, bodyBuffer });
    } catch (secondErr) {
      res.statusCode = 502;
      res.setHeader("Content-Type", "application/json; charset=utf-8");
      res.end(
        JSON.stringify({
          error: "Upstream backend temporarily unreachable",
          detail: secondErr.message,
        })
      );
      return;
    }
  }

  res.statusCode = upstream.statusCode;
  for (const [k, v] of Object.entries(upstream.headers)) {
    const lower = k.toLowerCase();
    if (["transfer-encoding", "connection", "content-encoding", "keep-alive"].includes(lower)) {
      continue;
    }
    if (v !== undefined) {
      res.setHeader(k, v);
    }
  }
  res.end(upstream.body);
};

module.exports.config = {
  api: {
    bodyParser: false,
  },
};
