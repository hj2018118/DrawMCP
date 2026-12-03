using System;
using System.Net;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private bool TryHandleTextSearch(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/text/search", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.SearchText(ctx.Request.QueryString));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        return false;
    }
}
}

