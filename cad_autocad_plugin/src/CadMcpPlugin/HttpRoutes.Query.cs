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
    private async Task<bool> TryHandleQuery(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/drawing/info", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.GetDrawingInfo()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "GET" && string.Equals(path, "/entities", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListEntities(ctx.Request.QueryString)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/entities/get", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var ids = body.ContainsKey("entity_ids") ? body["entity_ids"] : null;
            var includeGeometry = true;
            if (body.ContainsKey("include_geometry") && body["include_geometry"] != null)
            {
                includeGeometry = Convert.ToBoolean(body["include_geometry"]);
            }
            var data = await WorkQueue.Enqueue(() => CadOps.GetEntities(ids, includeGeometry)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/selection/window", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var x1 = Convert.ToDouble(body["x1"]);
            var y1 = Convert.ToDouble(body["y1"]);
            var x2 = Convert.ToDouble(body["x2"]);
            var y2 = Convert.ToDouble(body["y2"]);
            var mode = body.ContainsKey("mode") ? Convert.ToString(body["mode"]) : "crossing";
            var data = await WorkQueue.Enqueue(() => CadOps.SelectByWindow(x1, y1, x2, y2, mode)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}
