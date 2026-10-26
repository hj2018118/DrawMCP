using System;
using System.Net;
using System.Threading.Tasks;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private async Task<bool> TryHandleEdit(HttpListenerContext ctx, string method, string path)
    {
        if (method == "POST" && string.Equals(path, "/edit/undo", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var steps = 1;
            if (body.ContainsKey("steps") && body["steps"] != null)
            {
                steps = Convert.ToInt32(body["steps"]);
            }
            var data = await WorkQueue.Enqueue(() => CadOps.Undo(steps)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/edit/redo", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var steps = 1;
            if (body.ContainsKey("steps") && body["steps"] != null)
            {
                steps = Convert.ToInt32(body["steps"]);
            }
            var data = await WorkQueue.Enqueue(() => CadOps.Redo(steps)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/hatch", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var boundaryEntityId = body.ContainsKey("boundary_entity_id") ? Convert.ToString(body["boundary_entity_id"]) : null;
            var pattern = body.ContainsKey("pattern") ? Convert.ToString(body["pattern"]) : null;
            var scale = body.ContainsKey("scale") ? Convert.ToDouble(body["scale"]) : 1.0;
            var angleDeg = body.ContainsKey("angle_deg") ? Convert.ToDouble(body["angle_deg"]) : 0.0;
            int? colorAci = null;
            if (body.ContainsKey("color_aci") && body["color_aci"] != null)
            {
                colorAci = Convert.ToInt32(body["color_aci"]);
            }
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.Hatch(boundaryEntityId, pattern, scale, angleDeg, colorAci, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/edit/fillet", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var line1EntityId = body.ContainsKey("line1_entity_id") ? Convert.ToString(body["line1_entity_id"]) : null;
            var line2EntityId = body.ContainsKey("line2_entity_id") ? Convert.ToString(body["line2_entity_id"]) : null;
            var radius = Convert.ToDouble(body["radius"]);
            var trim = body.ContainsKey("trim") ? Convert.ToBoolean(body["trim"]) : true;
            var data = await WorkQueue.Enqueue(() => CadOps.FilletLines(line1EntityId, line2EntityId, radius, trim)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/edit/chamfer", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var line1EntityId = body.ContainsKey("line1_entity_id") ? Convert.ToString(body["line1_entity_id"]) : null;
            var line2EntityId = body.ContainsKey("line2_entity_id") ? Convert.ToString(body["line2_entity_id"]) : null;
            var d1 = Convert.ToDouble(body["d1"]);
            var d2 = Convert.ToDouble(body["d2"]);
            var trim = body.ContainsKey("trim") ? Convert.ToBoolean(body["trim"]) : true;
            var data = await WorkQueue.Enqueue(() => CadOps.ChamferLines(line1EntityId, line2EntityId, d1, d2, trim)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}
