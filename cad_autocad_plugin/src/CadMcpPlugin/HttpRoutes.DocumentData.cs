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
    private async Task<bool> TryHandleDocumentData(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/document/summary", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.GetDocumentSummary()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (method == "GET" && string.Equals(path, "/document/tree", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.GetDocumentTree(ctx.Request.QueryString)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        if (method == "GET" && string.Equals(path, "/layout/info", StringComparison.OrdinalIgnoreCase))
        {
            var name = ctx.Request.QueryString != null ? ctx.Request.QueryString["name"] : null;
            var data = await WorkQueue.Enqueue(() => CadOps.GetLayoutInfo(name)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }
        return false;
    }
}
}

