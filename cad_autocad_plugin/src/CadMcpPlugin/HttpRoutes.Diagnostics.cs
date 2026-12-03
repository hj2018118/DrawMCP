using System;
using System.Net;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private bool TryHandleDiagnostics(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/health", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.Health());
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }

        if (method == "GET" && string.Equals(path, "/documents", StringComparison.OrdinalIgnoreCase))
        {
            var data = WorkQueue.Enqueue(() => CadOps.ListDocuments());
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }

        return false;
    }
}
}
