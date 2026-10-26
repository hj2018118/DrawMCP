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
    private async Task<bool> TryHandleMeasure(HttpListenerContext ctx, string method, string path)
    {
        if (method == "POST" && string.Equals(path, "/measure/distance", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var x1 = Convert.ToDouble(body["x1"]);
            var y1 = Convert.ToDouble(body["y1"]);
            var x2 = Convert.ToDouble(body["x2"]);
            var y2 = Convert.ToDouble(body["y2"]);
            var data = await WorkQueue.Enqueue(() => CadOps.MeasureDistance(x1, y1, x2, y2)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/measure/entity", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var entityId = body.ContainsKey("entity_id") ? Convert.ToString(body["entity_id"]) : null;
            var kind = body.ContainsKey("kind") ? Convert.ToString(body["kind"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.MeasureEntity(entityId, kind)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}

