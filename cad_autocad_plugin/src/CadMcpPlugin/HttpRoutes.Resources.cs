using System;
using System.Net;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private bool TryHandleResources(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/resources/linetypes", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.ListLinetypes());
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (method == "GET" && string.Equals(path, "/resources/text_styles", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.ListTextStyles());
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        if (method == "GET" && string.Equals(path, "/resources/dim_styles", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.ListDimStyles());
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        return false;
    }
}
}

