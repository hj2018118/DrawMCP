using System;
using System.Net;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private bool TryHandleDocumentData(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/document/summary", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.GetDocumentSummary());
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (method == "GET" && string.Equals(path, "/document/tree", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.GetDocumentTree(ctx.Request.QueryString));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (method == "GET" && string.Equals(path, "/layout/info", StringComparison.OrdinalIgnoreCase))
        {
            var name = ctx.Request.QueryString != null ? ctx.Request.QueryString["name"] : null;
            var data = WorkQueue.Enqueue(() => CadOps.GetLayoutInfo(name));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        return false;
    }
}
}

