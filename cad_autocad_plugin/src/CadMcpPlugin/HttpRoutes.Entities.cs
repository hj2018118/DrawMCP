using System;
using System.Net;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private bool TryHandleEntities(HttpListenerContext ctx, string method, string path)
    {
        if (!(method == "POST" && string.Equals(path, "/entities/op", StringComparison.OrdinalIgnoreCase)))
        {
            return false;
        }

        var body = JsonUtil.ReadObject(ctx.Request.InputStream);
        var op = body.ContainsKey("op") ? Convert.ToString(body["op"]) : null;
        if (string.Equals(op, "delete", StringComparison.OrdinalIgnoreCase))
        {
            var entityId = body.ContainsKey("entity_id") ? Convert.ToString(body["entity_id"]) : null;
            var data = WorkQueue.Enqueue(() => CadOps.DeleteEntity(entityId));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (string.Equals(op, "move", StringComparison.OrdinalIgnoreCase))
        {
            var entityId = body.ContainsKey("entity_id") ? Convert.ToString(body["entity_id"]) : null;
            var dx = Convert.ToDouble(body["dx"]);
            var dy = Convert.ToDouble(body["dy"]);
            var data = WorkQueue.Enqueue(() => CadOps.MoveEntity(entityId, dx, dy));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (string.Equals(op, "rotate", StringComparison.OrdinalIgnoreCase))
        {
            var entityId = body.ContainsKey("entity_id") ? Convert.ToString(body["entity_id"]) : null;
            var baseX = Convert.ToDouble(body["base_x"]);
            var baseY = Convert.ToDouble(body["base_y"]);
            var angleDeg = Convert.ToDouble(body["angle_deg"]);
            var data = WorkQueue.Enqueue(() => CadOps.RotateEntity(entityId, baseX, baseY, angleDeg));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (string.Equals(op, "copy", StringComparison.OrdinalIgnoreCase))
        {
            var entityId = body.ContainsKey("entity_id") ? Convert.ToString(body["entity_id"]) : null;
            var dx = Convert.ToDouble(body["dx"]);
            var dy = Convert.ToDouble(body["dy"]);
            var data = WorkQueue.Enqueue(() => CadOps.CopyEntity(entityId, dx, dy));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (string.Equals(op, "set_layer", StringComparison.OrdinalIgnoreCase))
        {
            var entityId = body.ContainsKey("entity_id") ? Convert.ToString(body["entity_id"]) : null;
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = WorkQueue.Enqueue(() => CadOps.SetEntityLayer(entityId, layer));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "unsupported op"));
        return true;
    }
}
}
