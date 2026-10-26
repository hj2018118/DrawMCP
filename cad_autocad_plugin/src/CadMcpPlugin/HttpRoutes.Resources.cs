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
    private async Task<bool> TryHandleResources(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/resources/linetypes", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListLinetypes()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (method == "GET" && string.Equals(path, "/resources/text_styles", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListTextStyles()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (method == "GET" && string.Equals(path, "/resources/dim_styles", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListDimStyles()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        return false;
    }
}
}

