/**
 * mod plan 社区匿名收藏计数服务（Cloudflare Workers + D1，免费层）
 *
 * - POST /favorite  { remoteId, deviceId, favorited } → 匿名设备 UUID 幂等收藏/取消，返回最新计数
 * - GET  /counts    （需 X-Count-Token）→ 返回 { remoteId: count } 供 Actions 定时聚合写回 index.json
 * - OPTIONS 预检开放 CORS；不收集任何个人信息，仅存储随机设备 UUID 与 remoteId 的关联
 */
export default {
  async fetch(request, env) {
    const cors = {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, X-App-Token, X-Count-Token",
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });

    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/counts") {
      if (!env.COUNT_TOKEN || request.headers.get("X-Count-Token") !== env.COUNT_TOKEN) {
        return new Response("Unauthorized", { status: 401, headers: cors });
      }
      const { results } = await env.DB.prepare(
        "SELECT remote_id, COUNT(*) AS total FROM favorites GROUP BY remote_id"
      ).all();
      const counts = {};
      for (const row of results || []) counts[row.remote_id] = row.total;
      return Response.json(counts, { headers: cors });
    }

    if (request.method === "POST" && url.pathname === "/favorite") {
      if (env.APP_TOKEN && request.headers.get("X-App-Token") !== env.APP_TOKEN) {
        return new Response("Unauthorized", { status: 401, headers: cors });
      }
      let body;
      try { body = await request.json(); } catch { return new Response("Bad JSON", { status: 400, headers: cors }); }
      const remoteId = String(body.remoteId || "");
      const deviceId = String(body.deviceId || "");
      const favorited = Boolean(body.favorited);
      // 严格白名单，防脏数据与注入（D1 仍使用绑定参数）
      if (!/^[a-z0-9][a-z0-9-]{1,63}$/i.test(remoteId) || !/^[0-9a-f-]{16,64}$/i.test(deviceId)) {
        return new Response("Invalid ids", { status: 400, headers: cors });
      }
      if (favorited) {
        await env.DB.prepare(
          "INSERT OR IGNORE INTO favorites (remote_id, device_id) VALUES (?, ?)"
        ).bind(remoteId, deviceId).run();
      } else {
        await env.DB.prepare(
          "DELETE FROM favorites WHERE remote_id = ? AND device_id = ?"
        ).bind(remoteId, deviceId).run();
      }
      const row = await env.DB.prepare(
        "SELECT COUNT(*) AS total FROM favorites WHERE remote_id = ?"
      ).bind(remoteId).first();
      return Response.json({ remoteId, favorited, count: row?.total || 0 }, { headers: cors });
    }

    return new Response("Not Found", { status: 404, headers: cors });
  },
};
