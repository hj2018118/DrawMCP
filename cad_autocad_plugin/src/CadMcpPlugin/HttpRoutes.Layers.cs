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
    private async Task<bool> TryHandleLayers(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/layers", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListLayers()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/layers", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var op = body.ContainsKey("op") ? Convert.ToString(body["op"]) : null;
            var name = body.ContainsKey("name") ? Convert.ToString(body["name"]) : null;
            int? colorAci = null;
            if (body.ContainsKey("color_aci") && body["color_aci"] != null)
            {
                colorAci = Convert.ToInt32(body["color_aci"]);
            }
            var linetype = body.ContainsKey("linetype") ? Convert.ToString(body["linetype"]) : null;
            if (string.Equals(op, "create", StringComparison.OrdinalIgnoreCase))
            {
                var data = await WorkQueue.Enqueue(() => CadOps.CreateLayer(name, colorAci, linetype)).ConfigureAwait(false);
                await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
                return true;
            }
            if (string.Equals(op, "set_props", StringComparison.OrdinalIgnoreCase))
            {
                var data = await WorkQueue.Enqueue(() => CadOps.SetLayerProps(name, colorAci, linetype)).ConfigureAwait(false);
                await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
                return true;
            }
            await WriteJson(ctx, 400, JsonUtil.Obj("ok", false, "error", "unsupported op")).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/layers/current", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var name = body.ContainsKey("name") ? Convert.ToString(body["name"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.SetCurrentLayer(name)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}
